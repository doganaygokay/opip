"""Login and permissions without a database: route coverage, scopes and the LDAP steps."""

from collections.abc import Iterator
from importlib import import_module

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from ldap3 import MOCK_SYNC, Connection, Server
from pydantic import SecretStr

from app.auth.dependencies import access_of
from app.auth.ldap import Directory, DirectoryUnavailableError, common_name, valid_username
from app.auth.permissions import Permission, with_implied
from app.auth.principal import (
    EVERYTHING,
    Principal,
    Scope,
    current_scope,
    everyone,
    in_scope,
    like_pattern,
    valid_namespace_pattern,
)
from app.core.config import Settings

MODULES = ["auth", "clusters", "data", "events", "forecasts", "health", "metrics", "models",
           "optimization"]  # fmt: skip


def _marks(dependant: Dependant) -> list[str]:
    found = []
    for item in dependant.dependencies:
        mark = access_of(item.call) if item.call else None
        if mark:
            found.append(mark)
        found += _marks(item)
    return found


def test_every_route_declares_who_may_call_it() -> None:
    """A route without a permission would be open to everyone; this keeps it from being added."""
    routes = 0
    for name in MODULES:
        router = import_module(f"app.api.v1.{name}").router
        for route in router.routes:
            assert isinstance(route, APIRoute)
            marks = _marks(route.dependant)
            assert len(set(marks)) == 1, (name, route.path, route.methods, marks)
            routes += 1
    assert routes > 50


def test_public_routes_are_only_health_and_login() -> None:
    public = []
    for name in MODULES:
        for route in import_module(f"app.api.v1.{name}").router.routes:
            assert isinstance(route, APIRoute)
            if "public" in _marks(route.dependant):
                public.append(route.path)
    assert sorted(public) == [
        "/auth/login",
        "/auth/logo",
        "/auth/logout",
        "/auth/state",
        "/health",
        "/ready",
    ]


def test_scopes_combine_and_limit() -> None:
    shop = Scope(frozenset({"a"}), ("shop-*",))
    bank = Scope(frozenset({"b"}), ("bank",))
    assert shop.union(bank) == Scope(frozenset({"a", "b"}), ("bank", "shop-*"))
    assert shop.union(EVERYTHING) == EVERYTHING
    token = current_scope.set(shop)
    try:
        assert in_scope("a") and in_scope("a", "shop-prod")
        assert not in_scope("a", "bank") and not in_scope("b") and not in_scope(None)
    finally:
        current_scope.reset(token)
    assert in_scope("anything", "anywhere")  # outside a request: no limit


def test_patterns() -> None:
    assert like_pattern("shop-*") == "shop-%"
    assert like_pattern("a_b%") == "a\\_b\\%"
    assert valid_namespace_pattern("shop-*") and valid_namespace_pattern("*-prod")
    assert not valid_namespace_pattern("Shop") and not valid_namespace_pattern("a b")
    assert not valid_namespace_pattern("-shop")


def test_principal() -> None:
    admin = everyone("boss")
    assert all(admin.can(item) for item in Permission)
    viewer = Principal(
        "x",
        grants={
            Permission.CAPACITY_VIEW: Scope(frozenset({"a"})),
            Permission.OPTIMIZATION_VIEW: Scope(None, ("shop-*",)),
            Permission.ACCESS_MANAGE: EVERYTHING,
        },
    )
    assert viewer.scope(Permission.CAPACITY_VIEW) == Scope(frozenset({"a"}))
    assert viewer.scope(Permission.FORECASTS_VIEW).clusters == frozenset()
    # Without a permission (for example the list of clusters): what the data permissions cover.
    assert viewer.scope(None) == Scope(None, None)
    assert with_implied({Permission.FORECASTS_RUN}) == {
        Permission.FORECASTS_RUN,
        Permission.FORECASTS_VIEW,
    }


def test_settings_refuse_an_open_api_outside_local_and_test() -> None:
    assert Settings(db_password="x", environment="nonprod").login_problem()
    assert Settings(db_password="x", environment="nonprod", auth_mode="ldap").login_problem()
    ready = Settings(
        db_password="x",
        environment="nonprod",
        auth_mode="ldap",
        ldap_url="ldaps://directory.example.test",
        ldap_base_dn="dc=example,dc=test",
    )
    assert ready.login_problem() is None
    assert Settings(db_password="x").login_problem() is None


def test_names() -> None:
    assert common_name("CN=G_Shop,OU=Groups,DC=example,DC=test") == "G_Shop"
    assert common_name("G_Shop") == "G_Shop"
    assert valid_username("G_DOGANAY1") and valid_username("a.b-c")
    assert not valid_username("a*") and not valid_username("a)(uid=*") and not valid_username("")


# --- LDAP, against the directory simulation of ldap3 --------------------------------------------

BASE = "dc=example,dc=test"
SERVICE = f"cn=opip,ou=service,{BASE}"


class FakeDirectory(Directory):
    """Directory whose connections go to one simulated server."""

    def __init__(self, settings: Settings, server: Server) -> None:
        super().__init__(settings)
        self.fake = server

    def _connection(self, user: str | None, password: str | None) -> Connection:
        return Connection(self.fake, user=user, password=password, client_strategy=MOCK_SYNC)


@pytest.fixture
def directory() -> Iterator[FakeDirectory]:
    server = Server("fake")
    seed = Connection(server, user=SERVICE, password="service-secret", client_strategy=MOCK_SYNC)
    seed.strategy.add_entry(SERVICE, {"userPassword": "service-secret", "objectClass": "person"})
    seed.strategy.add_entry(
        f"cn=Ayse Yilmaz,ou=people,{BASE}",
        {
            "objectClass": "user",
            "sAMAccountName": "ayse",
            "userPassword": "right",
            "displayName": "Ayse Yilmaz",
            "mail": "ayse@example.test",
            "memberOf": [f"CN=G_Shop,OU=Groups,{BASE}", f"CN=G_All,OU=Groups,{BASE}"],
        },
    )
    seed.strategy.add_entry(
        f"cn=No Groups,ou=people,{BASE}",
        {"objectClass": "user", "sAMAccountName": "plain", "userPassword": "pw"},
    )
    settings = Settings(
        db_password="x",
        auth_mode="ldap",
        ldap_url="ldap://directory.example.test",
        ldap_bind_dn=SERVICE,
        ldap_bind_password="service-secret",
        ldap_base_dn=BASE,
        ldap_nested_groups=False,  # the simulation has no in-chain matching rule
    )
    yield FakeDirectory(settings, server)


def test_right_password_gives_the_user_and_groups(directory: FakeDirectory) -> None:
    user = directory.authenticate("AYSE", "right")
    assert user is not None
    assert (user.username, user.display_name, user.email) == (
        "ayse",
        "Ayse Yilmaz",
        "ayse@example.test",
    )
    assert user.groups == ("G_All", "G_Shop")
    plain = directory.authenticate("plain", "pw")
    assert plain is not None and plain.groups == ()


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("ayse", "wrong"),
        ("nobody", "right"),
        ("ayse", ""),
        ("ayse)(objectClass=*", "right"),
        ("*", "x"),
    ],
)
def test_everything_else_is_refused(directory: FakeDirectory, username: str, password: str) -> None:
    assert directory.authenticate(username, password) is None


def test_a_refused_service_account_is_an_outage(directory: FakeDirectory) -> None:
    settings = directory.settings.model_copy(update={"ldap_bind_password": SecretStr("wrong")})
    broken = FakeDirectory(settings, directory.fake)
    with pytest.raises(DirectoryUnavailableError):
        broken.authenticate("ayse", "right")
