from fastapi.testclient import TestClient

from app.configuracion.settings import get_settings
from app.main import create_app


def test_public_auth_configuration_exposes_login_options(monkeypatch, tmp_path):
    account_file = tmp_path / "accounts.json"
    account_file.write_text("{}")
    monkeypatch.setattr("app.modulos.autenticacion.router.ACCOUNT_FILE", account_file)
    client = TestClient(create_app())
    for mode in ("mock", "cas"):
        monkeypatch.setenv("AUTH_MODE", mode)
        get_settings.cache_clear()
        response = client.get("/api/v1/auth/config")
        assert response.status_code == 200
        assert response.json() == {"auth_mode": mode, "accounts": mode == "mock"}
        assert response.headers["Cache-Control"] == "no-store"
        assert "set-cookie" not in response.headers
