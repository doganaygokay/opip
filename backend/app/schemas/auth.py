from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.auth.permissions import Permission

GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class ScopeRead(BaseModel):
    """None: all clusters or all namespaces."""

    clusters: list[str] | None
    namespaces: list[str] | None


class Me(BaseModel):
    username: str
    display_name: str | None
    groups: list[str]
    roles: list[str]
    permissions: dict[Permission, ScopeRead]
    login: Literal["none", "ldap"]


class LoginState(BaseModel):
    """Public: whether the interface must ask for a login."""

    login: Literal["none", "ldap"]
    # The organisation on the login page, from the deployment; None shows OPIP alone.
    brand_name: str | None = None
    brand_logo: bool = False


class PermissionGroup(BaseModel):
    area: str
    permissions: list[Permission]


class RoleWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    description: Annotated[str, StringConstraints(max_length=2000)] | None = None
    permissions: list[Permission] = Field(default_factory=list, max_length=50)
    clusters: list[Annotated[str, StringConstraints(max_length=63)]] = Field(
        default_factory=list, max_length=200
    )
    namespaces: list[Annotated[str, StringConstraints(max_length=100)]] = Field(
        default_factory=list, max_length=200
    )
    groups: list[GroupName] = Field(default_factory=list, max_length=200)


class RoleRead(BaseModel):
    id: int
    name: str
    description: str | None
    permissions: list[Permission]
    clusters: list[str]
    namespaces: list[str]
    groups: list[str]
    built_in: bool
    updated_at: datetime


class UserRead(BaseModel):
    username: str
    display_name: str | None
    email: str | None
    groups: list[str]
    roles: list[str]
    permissions: list[Permission]
    first_login_at: datetime
    last_login_at: datetime
    open_sessions: int


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    at: datetime
    username: str | None
    action: str
    detail: dict[str, Any]
