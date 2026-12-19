"""Checks a user name and password against LDAP or Active Directory and reads the user's groups.

Steps: bind with the service account, find the user, read the groups (nested groups of Active
Directory with the in-chain matching rule), then bind as the user with the password. A wrong
password and an unknown user give the same answer, so the login does not reveal who exists.
"""

import logging
import re
import ssl
from dataclasses import dataclass

from ldap3 import NONE, SUBTREE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars
from ldap3.utils.dn import parse_dn

from app.core.config import Settings

logger = logging.getLogger(__name__)

# Active Directory: member of the group directly or through other groups.
IN_CHAIN = "1.2.840.113556.1.4.1941"
_USERNAME = re.compile(r"[A-Za-z0-9._-]{1,64}")


class DirectoryUnavailableError(Exception):
    """The directory could not be reached or refused the service account."""


@dataclass(frozen=True)
class DirectoryUser:
    username: str
    display_name: str | None
    email: str | None
    groups: tuple[str, ...]  # common names


def valid_username(username: str) -> bool:
    return bool(_USERNAME.fullmatch(username))


def common_name(group: str) -> str:
    """CN of a distinguished name, or the value itself when it is a plain name."""
    try:
        parts = parse_dn(group)
    except LDAPException:
        return group
    for attribute, value, _separator in parts:
        if attribute.lower() == "cn":
            return str(value)
    return group


class Directory:
    def __init__(self, settings: Settings) -> None:
        if not settings.ldap_url:
            raise ValueError("OPIP_LDAP_URL is required for LDAP login")
        self.settings = settings
        tls = None
        if settings.ldap_url.lower().startswith("ldaps://") or settings.ldap_start_tls:
            tls = Tls(
                validate=ssl.CERT_REQUIRED if settings.ldap_validate_certs else ssl.CERT_NONE,
                ca_certs_file=str(settings.ldap_ca_file) if settings.ldap_ca_file else None,
                version=ssl.PROTOCOL_TLS_CLIENT,
            )
        self.server = Server(
            settings.ldap_url,
            tls=tls,
            get_info=NONE,
            connect_timeout=settings.ldap_timeout_seconds,
        )

    def _connection(self, user: str | None, password: str | None) -> Connection:
        connection = Connection(
            self.server,
            user=user,
            password=password,
            receive_timeout=self.settings.ldap_timeout_seconds,
            raise_exceptions=False,
            read_only=True,
        )
        connection.open()
        if self.settings.ldap_start_tls:
            connection.start_tls()
        return connection

    def authenticate(self, username: str, password: str) -> DirectoryUser | None:
        """The user when the password is right, otherwise None."""
        # An empty password would be an anonymous bind, which many directories accept.
        if not password or not valid_username(username):
            return None
        settings = self.settings
        bind_password = (
            settings.ldap_bind_password.get_secret_value()
            if (settings.ldap_bind_password)
            else None
        )
        try:
            service = self._connection(settings.ldap_bind_dn, bind_password)
            if not service.bind():
                logger.error("ldap_service_bind_failed", extra={"result": service.result})
                raise DirectoryUnavailableError("The directory refused the service account")
            try:
                user = self._find(service, username)
                if user is None:
                    return None
                dn, found = user
                groups = self._groups(service, dn, found)
            finally:
                service.unbind()
            check = self._connection(dn, password)
            try:
                if not check.bind():
                    return None
            finally:
                check.unbind()
        except LDAPException as error:
            logger.error("ldap_unavailable", extra={"error_type": type(error).__name__})
            raise DirectoryUnavailableError("The directory cannot be reached") from error
        return DirectoryUser(
            username=username.lower(),
            display_name=_first(found.get(settings.ldap_display_name_attribute)),
            email=_first(found.get(settings.ldap_email_attribute)),
            groups=groups,
        )

    def _find(
        self, connection: Connection, username: str
    ) -> tuple[str, dict[str, list[str]]] | None:
        settings = self.settings
        query = settings.ldap_user_filter.replace("{username}", escape_filter_chars(username))
        attributes = [
            settings.ldap_display_name_attribute,
            settings.ldap_email_attribute,
            settings.ldap_group_attribute,
        ]
        connection.search(
            settings.ldap_base_dn, query, SUBTREE, attributes=attributes, size_limit=2
        )
        entries = [
            item for item in connection.response or [] if item.get("type") == "searchResEntry"
        ]
        if len(entries) != 1:
            return None
        values = {key: _strings(value) for key, value in entries[0]["attributes"].items()}
        return str(entries[0]["dn"]), values

    def _groups(
        self, connection: Connection, dn: str, found: dict[str, list[str]]
    ) -> tuple[str, ...]:
        settings = self.settings
        names = {common_name(item) for item in found.get(settings.ldap_group_attribute, [])}
        if settings.ldap_nested_groups:
            connection.search(
                settings.ldap_group_base_dn or settings.ldap_base_dn,
                f"(&(objectClass=group)(member:{IN_CHAIN}:={escape_filter_chars(dn)}))",
                SUBTREE,
                attributes=["cn"],
            )
            for item in connection.response or []:
                if item.get("type") == "searchResEntry":
                    names.update(_strings(item["attributes"].get("cn")))
        return tuple(sorted(names, key=str.lower))


def _strings(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return [str(value)]


def _first(values: list[str] | None) -> str | None:
    return values[0] if values else None
