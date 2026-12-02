from sqlalchemy import delete, insert, select, text, tuple_

from abstract_customer import (
    BATCH_SIZE,
    bulk_upsert,
    customer_to_dict,
    lead_to_dict,
    contact_to_dict,
    company_to_dict,
)
from amocrm import Customer, Lead, COMPANIES, CONTACTS, amocrm_get
from models import (
    db,
    AbstractCustomer,
    AmoCustomer,
    AmoLead,
    AmoContact,
    AmoCompany,
)
from sync_index import SyncIndex


def load_rows(session, model):
    table = model.__table__
    pk = list(table.primary_key.columns)

    return {
        tuple(row[column.name] for column in pk): dict(row)
        for row in session.execute(select(table)).mappings()
    }


def delete_rows(session, model, keys):
    table = model.__table__
    pk = list(table.primary_key.columns)
    keys = list(keys)

    for offset in range(0, len(keys), BATCH_SIZE):
        batch = keys[offset : offset + BATCH_SIZE]

        session.execute(delete(table).where(tuple_(*pk).in_(batch)))


def save_changes(session, model, old_rows, new_rows):
    changed = [row for key, row in new_rows.items() if old_rows.get(key) != row]

    bulk_upsert(session, model, changed)

    deleted_keys = old_rows.keys() - new_rows.keys()
    delete_rows(session, model, deleted_keys)


def should_keep(row):
    return "удалить" not in (row["name"] or "").casefold()


def collect_leads_customers(is_full=True):
    # Получаем данные до открытия транзакции.
    customers = list(amocrm_get(Customer, _with=f"{COMPANIES},{CONTACTS}"))
    leads = list(amocrm_get(Lead, _with=CONTACTS))

    session = db.session

    with session.begin():
        parent_ids = set(session.scalars(select(AbstractCustomer.id)))

        old_customers = load_rows(session, AmoCustomer)
        old_leads = load_rows(session, AmoLead)
        old_contacts = load_rows(session, AmoContact)
        old_companies = load_rows(session, AmoCompany)

        customer_rows = old_customers.copy()
        lead_rows = old_leads.copy()

        merged = {}
        new_parent_ids = set()
        reserved_ids = iter(())

        seen_customers = set()
        seen_leads = set()

        incoming_contacts = []
        incoming_companies = []

        def resolve(parent_id):
            if parent_id is None:
                return None

            path = []

            while parent_id in merged:
                path.append(parent_id)
                parent_id = merged[parent_id]

            for item in path:
                merged[item] = parent_id

            return parent_id

        def create_parent():
            nonlocal reserved_ids

            parent_id = next(reserved_ids, None)

            if parent_id is None:
                reserved_ids = iter(
                    session.scalars(
                        text("""
                            SELECT nextval(
                                pg_get_serial_sequence(
                                    'abstract_customer', 'id'
                                )
                            )
                            FROM generate_series(1, :size)
                        """),
                        {"size": BATCH_SIZE},
                    ).all()
                )
                parent_id = next(reserved_ids)

            new_parent_ids.add(parent_id)
            return parent_id

        customer_index = SyncIndex(resolve)
        lead_index = SyncIndex(resolve)

        for row in customer_rows.values():
            customer_index.add(
                row["crm_id"],
                row["login"],
                row["abstract_customer_id"],
            )

        for row in lead_rows.values():
            lead_index.add(
                row["crm_id"],
                row["login"],
                row["abstract_customer_id"],
            )

        # Обрабатываем покупателей.
        for customer in customers:
            if not is_full and customer.status_id == 111349:
                continue

            login = customer.get_field("Логин")

            if not login:
                continue

            parent_id = customer_index.find_by_id(customer.id)

            if parent_id is None:
                parent_id = lead_index.find_by_login(login)

            if parent_id is None:
                parent_id = create_parent()

            row = customer_to_dict(customer)
            row["abstract_customer_id"] = parent_id

            customer_rows[(customer.id,)] = row
            customer_index.add(customer.id, login, parent_id)
            seen_customers.add(customer.id)

            incoming_contacts.extend(
                (parent_id, contact) for contact in customer.contacts
            )
            incoming_companies.extend(
                (parent_id, company) for company in customer.companies
            )

        # Обрабатываем сделки.
        for lead in leads:
            if not is_full and lead.status_id == 143:
                continue

            login = lead.get_field("Логин")

            by_id = lead_index.find_by_id(lead.id)
            by_login = customer_index.find_by_login(login)

            if by_id is not None and by_login is not None and by_id != by_login:
                merged[by_login] = by_id

            parent_id = by_id if by_id is not None else by_login

            if parent_id is None:
                parent_id = create_parent()

            row = lead_to_dict(lead)
            row["abstract_customer_id"] = parent_id

            lead_rows[(lead.id,)] = row
            lead_index.add(lead.id, login, parent_id)
            seen_leads.add(lead.id)

            incoming_contacts.extend((parent_id, contact) for contact in lead.contacts)
            incoming_companies.extend(
                (parent_id, company) for company in lead.companies
            )

        # Актуализируем связи после объединений.
        for rows in (customer_rows, lead_rows):
            for key, row in rows.items():
                rows[key] = {
                    **row,
                    "abstract_customer_id": resolve(row["abstract_customer_id"]),
                }

        contact_rows = prepare_nested(
            old_contacts,
            incoming_contacts,
            contact_to_dict,
            resolve,
            is_full,
        )
        company_rows = prepare_nested(
            old_companies,
            incoming_companies,
            company_to_dict,
            resolve,
            is_full,
        )

        # Очистка только после успешной полной выгрузки.
        if is_full:
            customer_rows = {
                key: row
                for key, row in customer_rows.items()
                if row["crm_id"] in seen_customers and should_keep(row)
            }

            lead_rows = {
                key: row
                for key, row in lead_rows.items()
                if row["crm_id"] in seen_leads and should_keep(row)
            }

            active_parents = {
                row["abstract_customer_id"]
                for rows in (customer_rows, lead_rows)
                for row in rows.values()
            }
        else:
            active_parents = {
                resolve(parent_id) for parent_id in parent_ids | new_parent_ids
            }

        contact_rows = {
            key: row
            for key, row in contact_rows.items()
            if row["abstract_customer_id"] in active_parents
        }

        company_rows = {
            key: row
            for key, row in company_rows.items()
            if row["abstract_customer_id"] in active_parents
        }

        # Сначала создаём родительские записи.
        new_parents = [
            {"id": parent_id} for parent_id in new_parent_ids & active_parents
        ]

        for offset in range(0, len(new_parents), BATCH_SIZE):
            session.execute(
                insert(AbstractCustomer.__table__).values(
                    new_parents[offset : offset + BATCH_SIZE]
                )
            )

        # Сохраняем только изменённые сущности.
        save_changes(session, AmoCustomer, old_customers, customer_rows)
        save_changes(session, AmoLead, old_leads, lead_rows)
        save_changes(session, AmoContact, old_contacts, contact_rows)
        save_changes(session, AmoCompany, old_companies, company_rows)

        # Удаляем устаревшие и объединённые родительские записи.
        delete_rows(
            session,
            AbstractCustomer,
            [(parent_id,) for parent_id in parent_ids - active_parents],
        )


def prepare_nested(old_rows, incoming, converter, resolve, is_full):
    result = {}
    seen = set()

    # Переносим существующие сущности при объединении.
    for row in old_rows.values():
        parent_id = resolve(row["abstract_customer_id"])
        key = (parent_id, row["crm_id"])

        if key not in result or row["abstract_customer_id"] == parent_id:
            result[key] = {
                **row,
                "abstract_customer_id": parent_id,
            }

    for parent_id, entity in incoming:
        parent_id = resolve(parent_id)
        key = (parent_id, entity["id"])

        previous = result.get(key, {})
        payload = {
            **(previous.get("api_value") or {}),
            **entity,
        }

        # CRM может вернуть только ID связанной сущности.
        prepared = {
            **payload,
            "name": payload.get("name") or previous.get("name") or "",
        }

        for field in ("phone", "inn"):
            if field not in prepared and field in previous:
                prepared[field] = previous[field]

        row = converter(prepared)
        row["api_value"] = payload
        row["abstract_customer_id"] = parent_id

        result[key] = row
        seen.add(key)

    if is_full:
        result = {
            key: row for key, row in result.items() if key in seen and should_keep(row)
        }

    return result
