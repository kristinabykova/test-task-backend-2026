from datetime import datetime
from typing import Any

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)


class AbstractCustomer(db.Model):
    __tablename__ = "abstract_customer"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    send_methods: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())

    customers: Mapped[list["AmoCustomer"]] = relationship(
        back_populates="abstract_customer",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    leads: Mapped[list["AmoLead"]] = relationship(
        back_populates="abstract_customer",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    contacts: Mapped[list["AmoContact"]] = relationship(
        back_populates="abstract_customer",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    companies: Mapped[list["AmoCompany"]] = relationship(
        back_populates="abstract_customer",
        cascade="all, delete-orphan",
        lazy="raise",
    )


class AmoCustomer(db.Model):
    __tablename__ = "amo_customer"

    crm_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )
    abstract_customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("abstract_customer.id", ondelete="CASCADE"),
        index=True,
    )

    login: Mapped[str] = mapped_column(Text, index=True)
    billing_type: Mapped[str | None] = mapped_column(Text)
    is_robot: Mapped[bool] = mapped_column(Boolean, default=False)
    is_nds: Mapped[bool] = mapped_column(Boolean, default=False)
    system: Mapped[str | None] = mapped_column(Text)
    host: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text, index=True)
    api_value: Mapped[dict[str, Any]] = mapped_column(JSONB)

    abstract_customer: Mapped["AbstractCustomer"] = relationship(
        back_populates="customers",
        lazy="raise",
    )


class AmoLead(db.Model):
    __tablename__ = "amo_lead"

    crm_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )
    abstract_customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("abstract_customer.id", ondelete="CASCADE"),
        index=True,
    )

    login: Mapped[str | None] = mapped_column(Text, index=True)
    name: Mapped[str] = mapped_column(Text, index=True)
    api_value: Mapped[dict[str, Any]] = mapped_column(JSONB)

    abstract_customer: Mapped["AbstractCustomer"] = relationship(
        back_populates="leads",
        lazy="raise",
    )


class AmoContact(db.Model):
    __tablename__ = "amo_contact"

    abstract_customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("abstract_customer.id", ondelete="CASCADE"),
        primary_key=True,
    )
    crm_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )

    phone: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    api_value: Mapped[dict[str, Any]] = mapped_column(JSONB)

    abstract_customer: Mapped["AbstractCustomer"] = relationship(
        back_populates="contacts",
        lazy="raise",
    )


class AmoCompany(db.Model):
    __tablename__ = "amo_company"

    abstract_customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("abstract_customer.id", ondelete="CASCADE"),
        primary_key=True,
    )
    crm_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )

    inn: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    api_value: Mapped[dict[str, Any]] = mapped_column(JSONB)

    abstract_customer: Mapped["AbstractCustomer"] = relationship(
        back_populates="companies",
        lazy="raise",
    )
