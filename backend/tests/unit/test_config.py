import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_password_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPIP_DB_PASSWORD", raising=False)
    with pytest.raises(ValidationError, match="db_password"):
        Settings()


def test_password_with_special_characters_survives_the_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPIP_DB_PASSWORD", "p@ss/w:rd%")
    assert Settings().database_url.password == "p@ss/w:rd%"


def test_password_is_not_exposed_by_repr_or_str(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPIP_DB_PASSWORD", "top-secret")
    settings = Settings()
    assert "top-secret" not in repr(settings)
    assert "top-secret" not in str(settings.database_url)
