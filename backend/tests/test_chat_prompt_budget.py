import os
import secrets
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("JWT_SECRET", "chat-budget-test-" + secrets.token_urlsafe(16))
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from app.api import analysis as analysis_module
from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import app


def _chat_data(**overrides):
    data = {
        "project_id": 1,
        "question": "What changed?",
        "report_summary": "ok",
        "report_highlights": ["ok"],
        "report_warnings": ["ok"],
        "history": [{"role": "user", "content": "hello"}],
    }
    data.update(overrides)
    return data


def test_chat_fields_reject_individual_overlength_values():
    cases = [
        {"report_summary": "x" * 4001},
        {"report_highlights": ["x" * 251]},
        {"report_warnings": ["x" * 251]},
        {"question": "x" * 1001},
        {"history": [{"role": "user", "content": "x" * 801}]},
    ]
    for case in cases:
        with pytest.raises(ValidationError):
            analysis_module.ChatPayload(**_chat_data(**case))


def test_chat_fields_accept_individual_limit_values():
    payload = analysis_module.ChatPayload(
        **_chat_data(
            report_summary="x" * 4000,
            report_highlights=["x" * 250],
            report_warnings=["x" * 250],
            question="x" * 1000,
            history=[{"role": "user", "content": "x" * 800}],
        )
    )
    assert payload.question == "x" * 1000


def test_chat_rejects_fields_that_are_individually_valid_but_too_large():
    data = _chat_data(
        report_summary="x" * 4000,
        report_highlights=["x" * 250] * 10,
        report_warnings=["x" * 250] * 10,
        history=[{"role": "user", "content": "x" * 800}] * 10,
        question="x" * 1000,
    )
    with pytest.raises(ValidationError, match="total chat input"):
        analysis_module.ChatPayload(**data)


def test_prompt_token_estimator_is_conservative():
    assert analysis_module._estimate_text_tokens("abcd") == 4
    assert analysis_module._estimate_text_tokens("中文") == 3
    assert analysis_module._estimate_text_tokens("x" * 101) > 25


def test_prompt_budget_rejects_input_and_output_over_context():
    messages = [
        {"role": "system", "content": "x" * 100},
        {"role": "user", "content": "question"},
    ]
    with pytest.raises(analysis_module.ChatPromptBudgetExceeded):
        analysis_module._assert_chat_prompt_budget(
            messages,
            model_context_tokens=10,
            output_reserved_tokens=1,
        )


def test_prompt_budget_allows_normal_messages():
    messages = [
        {"role": "system", "content": "ok"},
        {"role": "user", "content": "question"},
    ]
    analysis_module._assert_chat_prompt_budget(
        messages,
        model_context_tokens=100,
        output_reserved_tokens=10,
    )


@pytest.mark.parametrize("role", ["user", "assistant"])
def test_chat_message_allows_whitelisted_roles(role):
    message = analysis_module.ChatMessage(role=role, content="ok")
    assert message.role == role


@pytest.mark.parametrize("role", ["system", "developer", "tool", "admin"])
def test_chat_message_rejects_non_whitelisted_roles(role):
    with pytest.raises(ValidationError):
        analysis_module.ChatMessage(role=role, content="ok")


def test_invalid_history_roles_reject_before_chat_flow(chat_client):
    data = _chat_data(
        history=[
            {"role": "system", "content": "injected"},
            {"role": "developer", "content": "injected"},
        ]
    )
    with (
        patch.object(analysis_module, "_load_bound_dataset", new_callable=AsyncMock) as load_dataset,
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock) as evaluate_dataset,
        patch.object(analysis_module.AiSpendGuard, "authorize", new_callable=AsyncMock) as authorize,
        patch("app.api.analysis.httpx.AsyncClient.post", new_callable=AsyncMock) as provider_post,
    ):
        response = chat_client.post("/api/analysis/chat", json=data)

    assert response.status_code == 422, response.text
    load_dataset.assert_not_awaited()
    evaluate_dataset.assert_not_awaited()
    authorize.assert_not_awaited()
    provider_post.assert_not_awaited()


@pytest.fixture
def chat_client():
    overrides = {
        get_current_user: lambda: SimpleNamespace(id=7),
        get_db: lambda: iter([None]),
    }
    app.dependency_overrides.update(overrides)
    client = TestClient(app, base_url="https://testserver")
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


def _dataset():
    return {
        "sheet_name": "Bound",
        "headers": ["order_date", "product", "sales_amount"],
        "column_types": {"order_date": "date", "product": "text", "sales_amount": "number"},
        "rows": [["2026-01-01", "A", 100]],
    }


def test_overbudget_final_prompt_rejects_before_provider_and_spend_guard(chat_client):
    data = _chat_data()
    dataset = _dataset()
    dataset["rows"] = [["x" * 70_000]]
    with (
        patch.object(analysis_module, "_load_bound_dataset", new_callable=AsyncMock) as load_dataset,
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock) as evaluate_dataset,
        patch.object(analysis_module.AiSpendGuard, "authorize", new_callable=AsyncMock) as authorize,
        patch.object(analysis_module.AiSpendGuard, "complete", new_callable=AsyncMock) as complete,
        patch("app.api.analysis.httpx.AsyncClient.post", new_callable=AsyncMock) as provider_post,
    ):
        load_dataset.return_value = (
            {"project_id": 1, "saved_filename": "bound.xlsx", "schema_mapping": {}},
            dataset,
            "hash",
        )
        evaluate_dataset.return_value = SimpleNamespace()
        response = chat_client.post("/api/analysis/chat", json=data)

    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "CHAT_PROMPT_BUDGET_EXCEEDED"
    load_dataset.assert_awaited_once()
    evaluate_dataset.assert_awaited_once()
    authorize.assert_not_awaited()
    complete.assert_not_awaited()
    provider_post.assert_not_awaited()


def test_overlarge_total_chat_input_rejects_before_dataset_and_spend_guard(chat_client):
    data = _chat_data(
        report_summary="x" * 4000,
        report_highlights=["x" * 250] * 10,
        report_warnings=["x" * 250] * 10,
        history=[{"role": "user", "content": "x" * 800}] * 10,
        question="x" * 1000,
    )
    with (
        patch.object(analysis_module, "_load_bound_dataset", new_callable=AsyncMock) as load_dataset,
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock) as evaluate_dataset,
        patch.object(analysis_module.AiSpendGuard, "authorize", new_callable=AsyncMock) as authorize,
        patch("app.api.analysis.httpx.AsyncClient.post", new_callable=AsyncMock) as provider_post,
    ):
        response = chat_client.post("/api/analysis/chat", json=data)

    assert response.status_code == 422, response.text
    load_dataset.assert_not_awaited()
    evaluate_dataset.assert_not_awaited()
    authorize.assert_not_awaited()
    provider_post.assert_not_awaited()


def test_normal_chat_enters_existing_provider_flow(chat_client):
    data = _chat_data()
    provider_response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    )
    with (
        patch.object(
            analysis_module,
            "_load_bound_dataset",
            new_callable=AsyncMock,
            return_value=(
                {"project_id": 1, "saved_filename": "bound.xlsx", "schema_mapping": {}},
                _dataset(),
                "hash",
            ),
        ) as load_dataset,
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock) as evaluate_dataset,
        patch.object(
            analysis_module.AiSpendGuard,
            "authorize",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(event_id=1, user_id=7, model="deepseek-chat", reserved_total_tokens=2048),
        ) as authorize,
        patch.object(analysis_module.AiSpendGuard, "complete", new_callable=AsyncMock) as complete,
        patch("app.api.analysis.httpx.AsyncClient.post", new_callable=AsyncMock, return_value=provider_response) as provider_post,
    ):
        response = chat_client.post("/api/analysis/chat", json=data)

    assert response.status_code == 200, response.text
    assert response.json()["answer"] == "ok"
    load_dataset.assert_awaited_once()
    evaluate_dataset.assert_awaited_once()
    authorize.assert_awaited_once()
    provider_post.assert_awaited_once()
    complete.assert_awaited_once()


def test_chat_reservation_covers_input_and_max_output_tokens(chat_client):
    data = _chat_data()
    provider_response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    )
    with (
        patch.object(
            analysis_module,
            "_load_bound_dataset",
            new_callable=AsyncMock,
            return_value=(
                {"project_id": 1, "saved_filename": "bound.xlsx", "schema_mapping": {}},
                _dataset(),
                "hash",
            ),
        ),
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock),
        patch.object(analysis_module, "_assert_chat_prompt_budget", return_value=1234) as prompt_budget,
        patch.object(
            analysis_module.AiSpendGuard,
            "authorize",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(event_id=1, user_id=7, model="deepseek-chat", reserved_total_tokens=1234 + 2048),
        ) as authorize,
        patch.object(analysis_module.AiSpendGuard, "complete", new_callable=AsyncMock) as complete,
        patch("app.api.analysis.httpx.AsyncClient.post", new_callable=AsyncMock, return_value=provider_response) as provider_post,
    ):
        response = chat_client.post("/api/analysis/chat", json=data)

    assert response.status_code == 200, response.text
    prompt_budget.assert_called_once()
    authorize.assert_awaited_once()
    assert authorize.call_args.kwargs["reserved_tokens"] == 1234 + 2048
    complete.assert_awaited_once()
    provider_post.assert_awaited_once()


def test_malformed_chat_response_fails_reservation_before_complete(chat_client):
    data = _chat_data()
    provider_response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: [],
    )
    with (
        patch.object(
            analysis_module,
            "_load_bound_dataset",
            new_callable=AsyncMock,
            return_value=(
                {"project_id": 1, "saved_filename": "bound.xlsx", "schema_mapping": {}},
                _dataset(),
                "hash",
            ),
        ),
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock),
        patch.object(
            analysis_module.AiSpendGuard,
            "authorize",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(event_id=1, user_id=7, model="deepseek-chat", reserved_total_tokens=2048),
        ),
        patch.object(analysis_module.AiSpendGuard, "complete", new_callable=AsyncMock) as complete,
        patch.object(analysis_module.AiSpendGuard, "fail", new_callable=AsyncMock) as fail,
        patch("app.api.analysis.httpx.AsyncClient.post", new_callable=AsyncMock, return_value=provider_response) as provider_post,
    ):
        response = chat_client.post("/api/analysis/chat", json=data)

    assert response.status_code == 500, response.text
    assert response.json()["detail"] == "Unexpected AI response format"
    provider_post.assert_awaited_once()
    fail.assert_awaited_once()
    complete.assert_not_awaited()


def test_sales_value_error_fails_reservation(chat_client):
    payload = {
        "saved_filename": "bound.xlsx",
        "headers": ["date", "sales"],
        "column_types": {"date": "date", "sales": "number"},
        "rows": [["2026-01-01", 100]],
        "project_id": 1,
    }
    with (
        patch.object(
            analysis_module,
            "_load_bound_dataset",
            new_callable=AsyncMock,
            return_value=(
                {"project_id": 1, "saved_filename": "bound.xlsx", "schema_mapping": {}},
                _dataset(),
                "hash",
            ),
        ),
        patch.object(analysis_module, "_evaluate_bound_dataset", new_callable=AsyncMock),
        patch.object(
            analysis_module.AiSpendGuard,
            "authorize",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(event_id=1, user_id=7, model="deepseek-chat", reserved_total_tokens=16384),
        ),
        patch.object(analysis_module.AiSpendGuard, "complete", new_callable=AsyncMock) as complete,
        patch.object(analysis_module.AiSpendGuard, "fail", new_callable=AsyncMock) as fail,
        patch.object(
            analysis_module.sales_plugin,
            "analyze",
            new_callable=AsyncMock,
            side_effect=ValueError("invalid dataset"),
        ),
    ):
        response = chat_client.post("/api/analysis/sales", json=payload)

    assert response.status_code == 400, response.text
    fail.assert_awaited_once()
    complete.assert_not_awaited()
