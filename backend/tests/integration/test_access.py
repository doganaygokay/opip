"""Login, roles from directory groups, and what each role sees, through the API (ADR 013)."""

from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text, update
from sqlalchemy.orm import Session

from app.api.v1.auth import Authenticator, get_authenticator
from app.auth.ldap import DirectoryUnavailableError, DirectoryUser
from app.core.config import Settings, get_settings
from app.main import create_app
from app.models import AuthSession, Cluster
from app.workers.main import Worker
from tests.integration.test_optimization import API, run, stored  # noqa: F401 - fixture

pytestmark = pytest.mark.integration

# User name: (password, groups as the directory returns them).
PEOPLE = {
    "boss": ("right", ()),
    "owner": ("right", ("G_Shop_Prod",)),
    "viewer": ("right", ("G_Capacity_02",)),
    "nobody": ("right", ("G_Other",)),
    "admin2": ("right", ("G_OPIP_Admins",)),
}


class FakeDirectory(Authenticator):
    down = False

    def authenticate(
        self, settings: Settings, username: str, password: str
    ) -> DirectoryUser | None:
        if self.down:
            raise DirectoryUnavailableError("down")
        found = PEOPLE.get(username.lower())
        if found is None or found[0] != password:
            return None
        return DirectoryUser(username.lower(), username.title(), None, found[1])


@pytest.fixture
def ldap(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    monkeypatch.setenv("OPIP_AUTH_MODE", "ldap")
    monkeypatch.setenv("OPIP_LDAP_URL", "ldaps://directory.example.test")
    monkeypatch.setenv("OPIP_LDAP_BASE_DN", "dc=example,dc=test")
    monkeypatch.setenv("OPIP_AUTH_ADMIN_USERS", '["BOSS"]')
    monkeypatch.setenv("OPIP_COOKIE_SECURE", "false")  # the test client speaks http
    monkeypatch.setenv("OPIP_LOGIN_MAX_FAILURES", "3")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


Login = Callable[[str], TestClient]


@pytest.fixture
def login(engine: Engine, ldap: Settings) -> Iterator[Login]:
    app = create_app()
    app.dependency_overrides[get_authenticator] = FakeDirectory
    clients: list[TestClient] = []

    def signed_in(username: str) -> TestClient:
        client = TestClient(app, base_url="http://localhost")
        client.__enter__()
        clients.append(client)
        if username:
            response = client.post(
                "/api/v1/auth/login", json={"username": username, "password": "right"}
            )
            assert response.status_code == 200, response.text
        return client

    yield signed_in
    for client in clients:
        client.__exit__(None, None, None)


def test_nothing_without_a_login(login: Login) -> None:
    anonymous = login("")
    assert anonymous.get("/api/v1/clusters").status_code == 401
    assert anonymous.post("/api/v1/clusters", json={}).status_code == 401
    assert anonymous.get("/api/v1/health").status_code == 200
    assert anonymous.get("/api/v1/auth/state").json() == {
        "login": "ldap",
        "brand_name": None,
        "brand_logo": False,
    }
    assert anonymous.get("/api/v1/auth/logo").status_code == 404


def test_the_login_page_shows_the_organisation_of_the_deployment(
    engine: Engine, ldap: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logo = tmp_path / "logo.svg"
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    monkeypatch.setenv("OPIP_BRAND_NAME", "Example Air")
    monkeypatch.setenv("OPIP_BRAND_LOGO_FILE", str(logo))
    get_settings.cache_clear()
    with TestClient(create_app(), base_url="http://localhost") as client:
        state = client.get("/api/v1/auth/state").json()
        assert (state["brand_name"], state["brand_logo"]) == ("Example Air", True)
        served = client.get("/api/v1/auth/logo")
        assert served.status_code == 200
        assert served.headers["content-type"].startswith("image/svg+xml")
        assert "default-src 'none'" in served.headers["content-security-policy"]

        # Another type, or a file too large, is not served.
        other = tmp_path / "logo.html"
        other.write_text("<script></script>")
        monkeypatch.setenv("OPIP_BRAND_LOGO_FILE", str(other))
        get_settings.cache_clear()
        assert client.get("/api/v1/auth/state").json()["brand_logo"] is False
        assert client.get("/api/v1/auth/logo").status_code == 404
        logo.write_bytes(b"0" * (512 * 1024 + 1))
        monkeypatch.setenv("OPIP_BRAND_LOGO_FILE", str(logo))
        get_settings.cache_clear()
        assert client.get("/api/v1/auth/logo").status_code == 404


def test_login_logout_and_wrong_passwords(login: Login, session: Session) -> None:
    client = login("")
    wrong = client.post("/api/v1/auth/login", json={"username": "owner", "password": "no"})
    assert wrong.status_code == 401
    assert "opip_session" not in client.cookies
    right = client.post("/api/v1/auth/login", json={"username": "Owner", "password": "right"})
    assert right.status_code == 200
    me = client.get("/api/v1/auth/me").json()
    assert me["username"] == "owner" and me["groups"] == ["G_Shop_Prod"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    actions = session.scalars(text("SELECT action FROM audit_events ORDER BY id")).all()
    assert actions == ["login_failed", "login", "logout"]


def test_too_many_failures_lock_the_user(login: Login) -> None:
    client = login("")
    for _ in range(3):
        assert (
            client.post(
                "/api/v1/auth/login", json={"username": "viewer", "password": "no"}
            ).status_code
            == 401
        )
    locked = client.post("/api/v1/auth/login", json={"username": "viewer", "password": "right"})
    assert locked.status_code == 429
    # Others are not affected.
    assert (
        client.post(
            "/api/v1/auth/login", json={"username": "owner", "password": "right"}
        ).status_code
        == 200
    )


def test_directory_outage_is_not_a_wrong_password(login: Login) -> None:
    FakeDirectory.down = True
    try:
        response = login("").post(
            "/api/v1/auth/login", json={"username": "owner", "password": "right"}
        )
    finally:
        FakeDirectory.down = False
    assert response.status_code == 503


def test_idle_and_expired_sessions_end(login: Login, session: Session) -> None:
    client = login("owner")
    assert client.get("/api/v1/auth/me").status_code == 200
    session.execute(
        update(AuthSession).values(last_seen_at=AuthSession.last_seen_at - timedelta(hours=3))
    )
    session.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


def role(client: TestClient, **values: object) -> dict[str, object]:
    response = client.post("/api/v1/auth/roles", json=values)
    assert response.status_code == 201, response.text
    result: dict[str, object] = response.json()
    return result


def test_roles_are_checked(login: Login, session: Session) -> None:
    boss = login("boss")
    assert boss.get("/api/v1/auth/me").json()["roles"] == ["Administrator"]
    bad = [
        # Limited to namespaces, but would show cluster totals.
        {"name": "x", "permissions": ["capacity.view"], "namespaces": ["shop-*"]},
        {"name": "x", "permissions": ["optimization.view"], "namespaces": ["shop prod"]},
        {"name": "x", "permissions": ["capacity.view"], "clusters": ["does-not-exist"]},
        {"name": "x", "permissions": ["no.such"]},
    ]
    for values in bad:
        assert boss.post("/api/v1/auth/roles", json=values).status_code == 422, values
    role(boss, name="Readers", permissions=["capacity.view"])
    assert boss.post("/api/v1/auth/roles", json={"name": "Readers"}).status_code == 409

    roles = boss.get("/api/v1/auth/roles").json()
    admin = next(item for item in roles if item["built_in"])
    changed = boss.put(
        f"/api/v1/auth/roles/{admin['id']}",
        json={"name": "Renamed", "permissions": [], "groups": ["CN=G_OPIP_Admins,OU=Groups"]},
    ).json()
    # Only who gets it can change.
    assert (changed["name"], len(changed["permissions"])) == ("Administrator", 0)
    assert changed["groups"] == ["CN=G_OPIP_Admins,OU=Groups"]
    assert boss.delete(f"/api/v1/auth/roles/{admin['id']}").status_code == 409
    # Matched by common name, ignoring case.
    assert login("admin2").get("/api/v1/auth/me").json()["roles"] == ["Administrator"]
    actions = session.scalars(text("SELECT action FROM audit_events WHERE action LIKE 'role%'"))
    assert sorted(actions) == ["role_created", "role_saved"]


def test_without_a_role_nothing_is_visible(login: Login, session: Session) -> None:
    session.add(Cluster(cluster_id="a-01", display_name="A", environment="TEST"))
    session.commit()
    nobody = login("nobody")
    me = nobody.get("/api/v1/auth/me").json()
    assert (me["roles"], me["permissions"]) == ([], {})
    assert nobody.get("/api/v1/clusters").json()["items"] == []
    assert nobody.get("/api/v1/metrics/summary").status_code == 403
    assert nobody.get("/api/v1/auth/roles").status_code == 403


@pytest.mark.usefixtures("stored")
def test_roles_limit_clusters_and_namespaces(
    login: Login, session: Session, worker: Worker
) -> None:
    session.add(Cluster(cluster_id="real-02", display_name="Second", environment="TEST"))
    session.commit()
    boss = login("boss")
    run(boss, worker)
    role(
        boss,
        name="Shop owners",
        permissions=["optimization.view"],
        namespaces=["shop-prod"],
        groups=["G_Shop_Prod"],
    )
    role(
        boss,
        name="Capacity of the second cluster",
        permissions=["capacity.view", "forecasts.view"],
        clusters=["real-02"],
        groups=["G_Capacity_02"],
    )

    owner = login("owner")
    items = owner.get(f"{API}/recommendations", params={"cluster_id": "real-01"}).json()["items"]
    assert {item["namespace"] for item in items} == {"shop-prod"}
    everything = boss.get(f"{API}/recommendations", params={"cluster_id": "real-01"}).json()
    hidden = [item for item in everything["items"] if item["namespace"] != "shop-prod"]
    assert hidden
    assert owner.get(f"{API}/recommendations/{hidden[0]['id']}").status_code == 404
    shown = owner.get(f"{API}/recommendations/{items[0]['id']}")
    assert shown.status_code == 200
    summary = owner.get(f"{API}/summary", params={"cluster_id": "real-01"}).json()
    assert summary["containers"] == len(items)
    assert summary["cluster_cpu_request"] is None  # would show the other namespaces
    assert {item["namespace"] for item in summary["namespaces"]} == {"shop-prod"}
    assert owner.get("/api/v1/metrics/summary").status_code == 403
    csv = owner.get(f"{API}/export.csv", params={"cluster_id": "real-01"}).text
    assert "shop-test" not in csv and "shop-prod" in csv

    viewer = login("viewer")
    listed = [item["cluster_id"] for item in viewer.get("/api/v1/clusters").json()["items"]]
    assert listed == ["real-02"]
    assert viewer.get("/api/v1/clusters/real-01").status_code == 404
    assert viewer.get("/api/v1/clusters/real-02").status_code == 200
    summaries = viewer.get("/api/v1/metrics/summary").json()
    assert [item["cluster_id"] for item in summaries] == ["real-02"]
    history = viewer.get(
        "/api/v1/metrics/history", params={"cluster_id": "real-01", "metric": "cluster_cpu_usage"}
    )
    assert history.status_code == 404
    assert viewer.get(f"{API}/summary", params={"kind": "real"}).status_code == 403
    assert viewer.post("/api/v1/forecasts", json={"cluster_id": "real-02"}).status_code == 403


def test_users_and_audit_for_administrators(login: Login) -> None:
    login("owner")
    boss = login("boss")
    users = {item["username"]: item for item in boss.get("/api/v1/auth/users").json()}
    assert set(users) == {"owner", "boss"}
    assert users["owner"]["open_sessions"] == 1 and users["owner"]["roles"] == []
    assert boss.post("/api/v1/auth/users/owner/end-sessions").status_code == 204
    users = {item["username"]: item for item in boss.get("/api/v1/auth/users").json()}
    assert users["owner"]["open_sessions"] == 0
    audit = boss.get("/api/v1/auth/audit").json()
    assert audit["items"][0]["action"] == "sessions_ended"
    permissions = boss.get("/api/v1/auth/permissions").json()
    assert permissions[0] == {"area": "capacity", "permissions": ["capacity.view"]}


@pytest.mark.usefixtures("stored")
def test_a_namespace_role_sees_only_its_own_application_groups(
    login: Login, session: Session, worker: Worker
) -> None:
    boss = login("boss")
    run(boss, worker)
    role(
        boss,
        name="Shop owners",
        permissions=["growth.view"],
        namespaces=["shop-prod"],
        groups=["G_Shop_Prod"],
    )
    owner = login("owner")
    view = owner.get("/api/v1/growth/clusters/real-01/groups").json()
    assert view["partial"] is True
    assert "shop-test" not in str(view)
    assert view["unmatched"] == ["shop-prod"]
    everything = boss.get("/api/v1/growth/clusters/real-01/groups").json()
    assert everything["partial"] is False
    # shop-test follows the suffix rule; prod is no environment of the rule.
    assert everything["unmatched"] == ["shop-prod"]
    assert [group["name"] for group in everything["groups"]] == ["shop"]
    assert view["groups"] == []
    assert "shop-test" not in owner.get("/api/v1/growth/clusters/real-01/groups.csv").text
    # Cluster totals and pools would show what the other namespaces use.
    scenario = {"per_group": {}, "cases": [{"name": "base", "new_groups_per_month": 1}]}
    assert owner.post("/api/v1/growth/clusters/real-01/scenario", json=scenario).status_code == 403
    assert owner.get("/api/v1/network/pools").status_code == 403
    assert (
        owner.put(
            "/api/v1/growth/clusters/real-01/mappings",
            json={"namespace": "shop-prod", "group_name": "shop", "environment": "dev"},
        ).status_code
        == 403
    )
    refused = boss.post(
        "/api/v1/auth/roles",
        json={
            "name": "Too wide",
            "permissions": ["growth.view", "network.manage"],
            "namespaces": ["shop-prod"],
            "groups": [],
        },
    )
    assert refused.status_code == 422
    assert "network.manage" in refused.json()["detail"]
