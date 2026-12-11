from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_documents import HEADERS
from test_documents import document_app as document_app

from app.base_datos.session import get_session
from app.configuracion.settings import Settings, get_settings
from app.modulos.contenidos.router import get_generation_service
from app.modulos.contenidos.schemas import Explanation
from app.modulos.contenidos.servicios.generate_preparation_service import (
    GeneratePreparationService,
    generation_enabled,
)
from app.modulos.proveedores_ia.schemas import GenerationRequest, GenerationResult, TokenUsage
from app.modulos.proveedores_ia.servicios.llm_pool import (
    parse_provider_keys,
    resolve_llm_slots,
)


def _settings(**overrides):
    defaults = dict(
        app_env="development",
        llm_enabled=True,
        llm_free_tier_confirmed=True,
        llm_paid_usage_confirmed=False,
        llm_default_provider="gemini",
        llm_model="gemini-2.5-flash",
        llm_daily_request_limit=5,
        gemini_api_key="AIzaPrimaryKey001",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_parse_provider_keys_deduplicates_and_parses_aliases():
    from pydantic import SecretStr

    entries = parse_provider_keys(
        SecretStr("AIzaPrimary"),
        SecretStr("cuenta_b:AIzaSecond, AIzaPrimary, AIzaThird"),
    )
    assert entries == [
        (None, "AIzaPrimary"),
        ("cuenta_b", "AIzaSecond"),
        (None, "AIzaThird"),
    ]


def test_resolve_llm_slots_unlocks_openai_when_paid_confirmed():
    settings = _settings(
        gemini_api_keys="respaldo:AIzaBackupKey002",
        openai_api_key="sk-openai-key-001",
        llm_paid_usage_confirmed=True,
    )
    slots = resolve_llm_slots(settings)
    assert [slot.alias for slot in slots] == ["gemini:1", "gemini:respaldo", "openai:1"]
    assert all(slot.enabled for slot in slots)
    assert generation_enabled(settings) is True

    unconfirmed = _settings(
        gemini_api_key="",
        llm_free_tier_confirmed=False,
        llm_paid_usage_confirmed=False,
        llm_default_provider="openai",
        llm_model="gpt-4o-mini",
        openai_api_key="sk-openai-key-001",
    )
    unconfirmed_slots = resolve_llm_slots(unconfirmed)
    assert len(unconfirmed_slots) == 1
    assert unconfirmed_slots[0].enabled is False
    assert generation_enabled(unconfirmed) is False


def test_auto_rotation_picks_least_used_available_slot(monkeypatch):
    settings = _settings(
        gemini_api_keys="cuenta2:AIzaSecondKey002",
        openai_api_key="sk-openai-001",
        llm_paid_usage_confirmed=True,
        llm_daily_request_limit=5,
    )
    claim = Mock()
    claim.slot_usage.return_value = {
        "now": datetime.now(UTC),
        "resets_at": datetime.now(UTC) + timedelta(days=1),
        "slots": {
            "gemini:1": {"used": 5, "remaining": 0, "recent": False, "busy": False},
            "gemini:cuenta2": {"used": 2, "remaining": 3, "recent": True, "busy": False},
            "openai:1": {"used": 1, "remaining": 4, "recent": False, "busy": False},
        },
    }
    claim.claim.return_value = GenerationRequest(instructions="inst", prompt="prompt")
    trace = Mock()
    explanation = Explanation(
        resource_type="EXPLANATION",
        title="Derivadas",
        summary={"text": "Resumen.", "citations": ["S1"]},
        steps=[{"text": "Paso 1.", "citations": ["S1"]}],
        worked_example={"text": "Ejemplo.", "citations": ["S1"]},
    )
    trace.finish.return_value = explanation

    captured_targets = []

    def fake_create_provider(scoped_settings, slot, *, model_override=None, transport=None):
        captured_targets.append((slot.alias, slot.provider, model_override))
        provider = Mock()
        provider.generate.return_value = GenerationResult(
            provider=slot.provider,
            requested_model=model_override or slot.model,
            text="{}",
            usage=TokenUsage(input_tokens=10, output_tokens=20, total_tokens=30),
            latency_ms=100,
        )
        return provider

    monkeypatch.setattr(
        "app.modulos.proveedores_ia.servicios.llm_factory.create_provider_for_slot",
        fake_create_provider,
    )

    service = GeneratePreparationService(claim, trace, settings)
    response = service.generate(uuid4(), uuid4())
    assert response.status == "succeeded"
    assert captured_targets == [("openai:1", "openai", "gpt-4o-mini")]
    assert claim.claim.call_args.kwargs["key_alias"] == "openai:1"
    assert claim.claim.call_args.kwargs["slot_only"] is True


def test_auto_rotation_cooldown_and_daily_limit_errors():
    settings = _settings(gemini_api_keys="AIzaSecondKey002", llm_daily_request_limit=5)
    claim = Mock()
    claim.slot_usage.return_value = {
        "now": datetime.now(UTC),
        "resets_at": datetime.now(UTC) + timedelta(days=1),
        "slots": {
            "gemini:1": {"used": 5, "remaining": 0, "recent": False, "busy": False},
            "gemini:2": {"used": 2, "remaining": 3, "recent": True, "busy": False},
        },
    }
    service = GeneratePreparationService(claim, Mock(), settings)
    with pytest.raises(HTTPException) as cooldown_err:
        service.generate(uuid4(), uuid4())
    assert cooldown_err.value.status_code == 429
    assert cooldown_err.value.headers["Retry-After"] == "60"

    claim.slot_usage.return_value["slots"]["gemini:2"] = {
        "used": 5,
        "remaining": 0,
        "recent": False,
        "busy": False,
    }
    with pytest.raises(HTTPException) as exhausted_err:
        service.generate(uuid4(), uuid4())
    assert exhausted_err.value.status_code == 429
    assert "límite diario" in exhausted_err.value.detail


def test_explicit_slot_and_model_validation(monkeypatch):
    settings = _settings(
        openai_api_key="sk-openai-001",
        llm_paid_usage_confirmed=True,
    )
    claim = Mock()
    claim.claim.return_value = GenerationRequest(instructions="inst", prompt="prompt")
    trace = Mock()
    trace.finish.return_value = Explanation(
        resource_type="EXPLANATION",
        title="Derivadas",
        summary={"text": "Resumen.", "citations": ["S1"]},
        steps=[{"text": "Paso 1.", "citations": ["S1"]}],
        worked_example={"text": "Ejemplo.", "citations": ["S1"]},
    )

    def fake_create(scoped_settings, slot, *, model_override=None, transport=None):
        provider = Mock()
        provider.generate.return_value = GenerationResult(
            provider=slot.provider,
            requested_model=model_override or slot.model,
            text="{}",
            usage=TokenUsage(),
            latency_ms=50,
        )
        return provider

    monkeypatch.setattr(
        "app.modulos.proveedores_ia.servicios.llm_factory.create_provider_for_slot",
        fake_create,
    )
    service = GeneratePreparationService(claim, trace, settings)
    res = service.generate(uuid4(), uuid4(), provider_slot="openai:1", preferred_model="gpt-4o")
    assert res.status == "succeeded"
    assert claim.claim.call_args.args[2].requested_model == "gpt-4o"

    with pytest.raises(HTTPException) as bad_model:
        service.generate(
            uuid4(), uuid4(), provider_slot="openai:1", preferred_model="gemini-2.5-flash"
        )
    assert bad_model.value.status_code == 422


def test_providers_endpoint_and_generate_command_forwarding(document_app):
    client, _, app, owner, _, _ = document_app
    now = datetime.now(UTC)
    fake_db = Mock()
    fake_db.scalar.return_value = now
    fake_db.execute.return_value.all.return_value = []

    custom_settings = _settings(
        gemini_api_keys="extra:AIzaSecret002",
        openai_api_key="sk-secret-openai",
        llm_paid_usage_confirmed=False,
    )
    app.dependency_overrides[get_settings] = lambda: custom_settings
    app.dependency_overrides[get_session] = lambda: fake_db

    owner.rol = "teacher"
    resp = client.get("/api/v1/content/providers")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_daily_limit"] == 10
    assert [slot["alias"] for slot in body["slots"]] == ["gemini:1", "gemini:extra", "openai:1"]
    assert "AIza" not in resp.text and "sk-secret" not in resp.text

    quota_resp = client.get("/api/v1/content/quota")
    assert quota_resp.status_code == 200
    assert quota_resp.json()["daily_limit"] == 10

    # Una cuenta por encima de su límite no consume el cupo de las demás.
    fake_db.execute.return_value.all.side_effect = [
        [("gemini:1", "gemini", now, "succeeded")] * 7, [],
        [("gemini:1", "gemini", now, "succeeded")] * 7, [],
    ]
    assert client.get("/api/v1/content/providers").json()["total_remaining"] == 5
    assert client.get("/api/v1/content/quota").json()["remaining"] == 5

    service = Mock()
    gen_id = uuid4()
    service.generate.return_value = SimpleNamespace(id=gen_id, status="failed", message="error")
    app.dependency_overrides[get_generation_service] = lambda: service
    client.post(
        f"/api/v1/content/{gen_id}/generate",
        json={"provider_slot": "gemini:extra", "preferred_model": "gemini-2.5-pro"},
        headers=HEADERS,
    )
    service.generate.assert_called_with(
        gen_id,
        owner.id,
        provider_slot="gemini:extra",
        preferred_model="gemini-2.5-pro",
    )

    owner.rol = "student"
    assert client.get("/api/v1/content/providers").status_code == 403
    app.dependency_overrides.clear()
    assert client.get("/api/v1/content/providers").status_code == 401
