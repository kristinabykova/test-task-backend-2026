from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from amocrm import Customer, Lead

BATCH_SIZE = 1000


def customer_to_dict(customer: Customer) -> dict:
    return {
        "crm_id": customer.id,
        "login": customer.get_field("Логин"),
        "billing_type": customer.get_field("Вид оплаты"),
        "is_robot": bool(customer.custom_fields_values.get("Робот")),
        "is_nds": bool(customer.custom_fields_values.get("Оплата с НДС")),
        "system": customer.get_field("Система"),
        "host": customer.get_field("Хост"),
        "name": customer.name,
        "api_value": customer.as_dict(),
    }


def lead_to_dict(lead: Lead) -> dict:
    return {
        "crm_id": lead.id,
        "login": lead.get_field("Логин"),
        "name": lead.name,
        "api_value": lead.as_dict(),
    }


def contact_to_dict(contact: dict) -> dict:
    return {
        "crm_id": contact["id"],
        "phone": contact.get("phone"),
        "name": contact["name"],
        "api_value": contact,
    }


def company_to_dict(company: dict) -> dict:
    return {
        "crm_id": company["id"],
        "inn": company.get("inn"),
        "name": company["name"],
        "api_value": company,
    }


def bulk_upsert(
    session: Session,
    model: type,
    rows: list[dict],
) -> None:
    if not rows:
        return

    table = model.__table__
    pk_columns = list(table.primary_key.columns)
    pk_names = [column.name for column in pk_columns]

    unique_rows = {tuple(row[name] for name in pk_names): row for row in rows}
    rows = list(unique_rows.values())

    for offset in range(0, len(rows), BATCH_SIZE):
        batch = rows[offset : offset + BATCH_SIZE]

        stmt = insert(table).values(batch)

        stmt = stmt.on_conflict_do_update(
            index_elements=pk_columns,
            set_={key: stmt.excluded[key] for key in batch[0] if key not in pk_names},
        )

        session.execute(stmt)
