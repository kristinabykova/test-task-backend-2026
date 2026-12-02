import pytest
from sqlalchemy import select, func

import main
from amocrm import Customer, Lead
from models import (
    AbstractCustomer,
    AmoCustomer,
    AmoLead,
    AmoContact,
    AmoCompany,
)


def make_customer(mocker, crm_id, login, name="Customer"):
    customer = mocker.Mock(spec=Customer)
    customer.id = crm_id
    customer.name = name
    customer.status_id = 0
    customer.contacts = []
    customer.companies = []
    customer.custom_fields_values = {"Логин": {"value": login}}
    customer.get_field.side_effect = lambda key: customer.custom_fields_values.get(
        key, {}
    ).get("value")
    customer.as_dict.return_value = {
        "id": crm_id,
        "name": name,
    }
    return customer


def mock_crm(mocker, customers=(), leads=()):
    return mocker.patch(
        "main.amocrm_get",
        side_effect=lambda entity_class, **kwargs: iter(
            customers if entity_class is Customer else leads
        ),
    )


def test_customer_without_login(session, mocker):
    customer = make_customer(mocker, 1, None)
    mock_crm(mocker, customers=[customer])

    main.collect_leads_customers()

    assert session.scalar(select(func.count()).select_from(AmoCustomer)) == 0

    assert session.scalar(select(func.count()).select_from(AbstractCustomer)) == 0


def test_match_by_login(session, mocker):
    customer = make_customer(mocker, 1, "ivan")
    lead = Lead(
        id=100,
        name="Lead",
        custom_fields_values={"Логин": {"value": "ivan"}},
    )

    mock_crm(mocker, customers=[customer], leads=[lead])

    main.collect_leads_customers()

    saved_customer = session.get(AmoCustomer, 1)
    saved_lead = session.get(AmoLead, 100)

    assert saved_customer is not None
    assert saved_lead is not None
    assert saved_customer.abstract_customer_id == saved_lead.abstract_customer_id

    assert session.scalar(select(func.count()).select_from(AbstractCustomer)) == 1


def test_ambiguous_login(session, mocker):
    leads = [
        Lead(id=100, name="Lead 1"),
        Lead(id=101, name="Lead 2"),
    ]

    for lead in leads:
        lead.custom_fields_values = {"Логин": {"value": "ivan"}}

    crm = mock_crm(mocker, leads=leads)
    main.collect_leads_customers()

    customer = make_customer(mocker, 1, "ivan")

    crm.side_effect = lambda cls, **kwargs: iter([customer] if cls is Customer else [])

    main.collect_leads_customers(is_full=False)

    assert session.scalar(select(func.count()).select_from(AbstractCustomer)) == 3


def test_merge_customers(session, mocker):
    customer = make_customer(mocker, 1, "ivan")
    lead = Lead(id=100, name="Lead")

    crm = mock_crm(mocker, [customer], [lead])
    main.collect_leads_customers()

    lead_parent_id = session.get(AmoLead, 100).abstract_customer_id

    session.rollback()

    lead.custom_fields_values = {"Логин": {"value": "ivan"}}

    main.collect_leads_customers()

    assert session.get(AmoCustomer, 1).abstract_customer_id == lead_parent_id

    assert session.get(AmoLead, 100).abstract_customer_id == lead_parent_id

    assert session.scalar(select(func.count()).select_from(AbstractCustomer)) == 1


def test_cleanup_by_name(session, mocker):
    customer = make_customer(mocker, 1, "ivan", "Удалить")
    lead = Lead(id=100, name="УДАЛИТЬ сделку")

    mock_crm(mocker, [customer], [lead])
    main.collect_leads_customers()

    for model in (AmoCustomer, AmoLead, AbstractCustomer):
        assert session.scalar(select(func.count()).select_from(model)) == 0


def test_interrupted_sync(session, mocker):
    customer = make_customer(mocker, 1, "ivan")

    crm = mock_crm(mocker, customers=[customer])
    main.collect_leads_customers()

    def failed_crm(cls, **kwargs):
        if cls is Lead:
            raise RuntimeError("CRM unavailable")
        return iter([])

    crm.side_effect = failed_crm

    with pytest.raises(RuntimeError, match="CRM unavailable"):
        main.collect_leads_customers()

    assert session.get(AmoCustomer, 1) is not None
