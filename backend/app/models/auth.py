"""Users, roles and sessions of the login (ADR 013)."""

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Identity, String, Text, false, func, true
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Role(TimestampMixin, Base):
    """Permissions, the data they cover, and the directory groups that receive them."""

    __tablename__ = "auth_roles"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    permissions: Mapped[list[str]] = mapped_column(ARRAY(String(50)), server_default="{}")
    # Empty means every cluster. Otherwise cluster identifiers, e.g. "nonprod-01".
    clusters: Mapped[list[str]] = mapped_column(ARRAY(String(63)), server_default="{}")
    # Empty means every namespace. Otherwise patterns with *, e.g. "shop-*".
    namespaces: Mapped[list[str]] = mapped_column(ARRAY(String(100)), server_default="{}")
    # The administrator role is created by the migration and can be neither changed nor deleted;
    # its groups can.
    built_in: Mapped[bool] = mapped_column(server_default=false())
    groups: Mapped[list["RoleGroup"]] = relationship(
        back_populates="role", cascade="all, delete-orphan", order_by="RoleGroup.group_name"
    )


class RoleGroup(Base):
    """A directory group whose members get a role. Matched by common name, ignoring case."""

    __tablename__ = "auth_role_groups"

    role_id: Mapped[int] = mapped_column(
        ForeignKey("auth_roles.id", ondelete="CASCADE"), primary_key=True
    )
    group_name: Mapped[str] = mapped_column(String(256), primary_key=True)
    role: Mapped[Role] = relationship(back_populates="groups")


class AuthUser(Base):
    """Someone who signed in at least once, with the groups the directory gave at the last login."""

    __tablename__ = "auth_users"

    username: Mapped[str] = mapped_column(String(64), primary_key=True)  # lowercase
    display_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(254))
    groups: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    first_login_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_login_at: Mapped[datetime] = mapped_column(server_default=func.now())
    enabled: Mapped[bool] = mapped_column(server_default=true())


class AuthSession(Base):
    """A signed-in browser. Only a hash of the cookie value is stored."""

    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(
        ForeignKey("auth_users.username", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class AuditEvent(Base):
    """Sign-ins and changes of access, for the administrators."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    username: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
