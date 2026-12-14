import json
import math
import re
import time
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.plugins.sales import SalesPlugin
from app.plugins.sales.prompt_builder import ANALYSIS_DIRECTIONS, analysis_type_for, is_valid_analysis_direction
from app.plugins.sales.recommendations import get_recommendations
from app.providers.deepseek import DeepSeekProvider
from app.services.analysis_engine import engine
from app.core.logging_config import logger
from app.services import audit_service
from app.services import project_service
from app.services.ai_spend import AiSpendDenied, AiSpendGuard
from app.services.relevance_guard import evaluate_business_relevance, file_sha256
from app.services.workbook_service import WorkbookAccessError, extract_canonical_dataset


router = APIRouter(prefix="/api/analysis", tags=["analysis"])

CHAT_REPORT_SUMMARY_MAX_CHARS = 4_000
CHAT_LIST_ITEM_MAX_CHARS = 250
CHAT_LIST_MAX_ITEMS = 10
CHAT_HISTORY_ITEM_MAX_CHARS = 800
CHAT_QUESTION_MAX_CHARS = 1_000
CHAT_TOTAL_INPUT_MAX_CHARS = 16_000
# DeepSeek's current chat model is treated as a 64K-context model. Keep a
# deliberate margin below the provider boundary and reserve the configured
# output allowance from the same context window.
CHAT_MODEL_CONTEXT_TOKENS = 64_000
CHAT_OUTPUT_RESERVED_TOKENS = 2_048
CHAT_INPUT_TOKEN_BUDGET = CHAT_MODEL_CONTEXT_TOKENS - CHAT_OUTPUT_RESERVED_TOKENS


class ChatPromptBudgetExceeded(RuntimeError):
    pass

if not engine.has_provider:
    engine.set_provider(DeepSeekProvider())

sales_plugin = SalesPlugin()


class AnalysisPayload(BaseModel):
    saved_filename: str
    sheet_name: str = "Sheet1"
    headers: list[str]
    column_types: dict[str, str]
    rows: list[list]
    plugin: str = "sales"
    report_language: str = "zh"
    ui_language: str = "zh"
    project_id: int | None = None
    analysis_direction: str | None = None
    relevance_confirmed: bool = False


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=CHAT_HISTORY_ITEM_MAX_CHARS)


class ChatPayload(BaseModel):
    plugin: str = "sales"
    report_language: str = "zh"
    report_summary: str = Field(default="", max_length=CHAT_REPORT_SUMMARY_MAX_CHARS)
    report_highlights: list[Annotated[str, StringConstraints(max_length=CHAT_LIST_ITEM_MAX_CHARS)]] = Field(
        default_factory=list, max_length=CHAT_LIST_MAX_ITEMS
    )
    report_warnings: list[Annotated[str, StringConstraints(max_length=CHAT_LIST_ITEM_MAX_CHARS)]] = Field(
        default_factory=list, max_length=CHAT_LIST_MAX_ITEMS
    )
    headers: list[str] = []
    column_types: dict[str, str] = {}
    rows: list[list] = []
    sheet_name: str = "Sheet1"
    question: str = Field(..., max_length=CHAT_QUESTION_MAX_CHARS)
    history: list[ChatMessage] = Field(default_factory=list, max_length=CHAT_LIST_MAX_ITEMS)
    project_id: int | None = None
    saved_filename: str | None = None
    relevance_confirmed: bool = False

    @model_validator(mode="after")
    def validate_total_input_size(self) -> "ChatPayload":
        total_chars = (
            len(self.report_summary)
            + sum(len(item) for item in self.report_highlights)
            + sum(len(item) for item in self.report_warnings)
            + sum(len(item.content) for item in self.history)
            + len(self.question)
        )
        if total_chars > CHAT_TOTAL_INPUT_MAX_CHARS:
            raise ValueError("total chat input exceeds the configured length limit")
        return self


def _detect_multi_language(headers: list[str]) -> bool:
    cjk = re.compile(r"[\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff\uac00-\ud7af]")
    latin = re.compile(r"[a-zA-Z]")
    has_cjk = False
    has_latin = False
    for h in headers:
        if cjk.search(h):
            has_cjk = True
        if latin.search(h):
            has_latin = True
        if has_cjk and has_latin:
            return True
    return False


LANG_NAMES = {"zh": "Chinese", "en": "English", "ja": "Japanese", "de": "German"}


def _get_provider() -> DeepSeekProvider:
    p = engine._provider
    if p is None:
        raise RuntimeError("No AI provider configured")
    return p


def _provider_model() -> str:
    return _get_provider()._model


def _estimate_text_tokens(text: str) -> int:
    """Conservative estimate without requiring a provider tokenizer.

    ASCII normally tokenizes below one token/character; CJK commonly costs
    about one token/character. Counting (UTF-8 bytes + 3 * characters) / 4
    overestimates ASCII and closely covers CJK, leaving safety margin.
    """
    if not text:
        return 0
    encoded_length = len(text.encode("utf-8"))
    return max(1, math.ceil((encoded_length + 3 * len(text)) / 4))


def _estimate_chat_prompt_tokens(messages: list[dict[str, str]]) -> int:
    return sum(
        _estimate_text_tokens(message.get("role", "")) +
        _estimate_text_tokens(message.get("content", "")) +
        4
        for message in messages
    )


def _assert_chat_prompt_budget(
    messages: list[dict[str, str]],
    *,
    model_context_tokens: int = CHAT_MODEL_CONTEXT_TOKENS,
    output_reserved_tokens: int = CHAT_OUTPUT_RESERVED_TOKENS,
) -> int:
    estimated_input_tokens = _estimate_chat_prompt_tokens(messages)
    if estimated_input_tokens + output_reserved_tokens > model_context_tokens:
        raise ChatPromptBudgetExceeded(
            f"estimated prompt tokens {estimated_input_tokens} plus reserved output "
            f"{output_reserved_tokens} exceed model context {model_context_tokens}"
        )
    return estimated_input_tokens


async def _load_bound_dataset(
    db: AsyncSession,
    *,
    user: User,
    project_id: int | None,
    saved_filename: str | None,
):
    """Load and hash the only dataset that this direct AI call may use."""
    if not project_id:
        raise HTTPException(
            status_code=422,
            detail={"code": "MISSING_PROJECT_BINDING", "message": "缺少项目绑定，无法进行服务端数据分析。"},
        )

    project = await project_service.get_project(db, project_id, user.id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    bound_project_id = int(project.id)
    bound_saved_filename = str(project.saved_filename or "")
    schema_mapping = project.schema_mapping if isinstance(project.schema_mapping, dict) else {}
    schema_mapping = json.loads(json.dumps(schema_mapping, ensure_ascii=False))
    if not bound_saved_filename:
        raise HTTPException(
            status_code=409,
            detail={"code": "MISSING_PROJECT_FILE", "message": "项目尚未绑定 Excel 文件。"},
        )
    if saved_filename and saved_filename != bound_saved_filename:
        raise HTTPException(
            status_code=409,
            detail={"code": "PROJECT_FILE_MISMATCH", "message": "请求文件与项目绑定文件不一致。"},
        )

    schema_mapping = project.schema_mapping if isinstance(project.schema_mapping, dict) else {}
    guard_profile = schema_mapping.get("guard_profile") if isinstance(schema_mapping.get("guard_profile"), dict) else {}
    selected_sheet = guard_profile.get("data_profile", {}).get("sheet_name") if isinstance(guard_profile.get("data_profile"), dict) else None

    try:
        dataset = extract_canonical_dataset(
            user.id,
            bound_saved_filename,
            sheet_name=selected_sheet,
        )
        from app.core.upload_storage import resolve_upload_path

        file_hash = file_sha256(resolve_upload_path(user.id, bound_saved_filename).read_bytes())
    except WorkbookAccessError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_PROJECT_SHEET", "message": "项目绑定的 Sheet 不存在。"},
        ) from exc
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Workbook is temporarily unavailable") from exc

    return {
        "project_id": bound_project_id,
        "saved_filename": bound_saved_filename,
        "schema_mapping": schema_mapping,
    }, dataset, file_hash


async def _evaluate_bound_dataset(
    *,
    bound_project: dict,
    dataset: dict,
    file_hash: str,
    relevance_confirmed: bool,
):
    """Re-run relevance on server data; confirmation only covers a saved review."""
    relevance = evaluate_business_relevance(dataset, file_sha256=file_hash)
    if relevance.status == "PASSED":
        return relevance

    schema_mapping = bound_project.get("schema_mapping") if isinstance(bound_project.get("schema_mapping"), dict) else {}
    guard_profile = schema_mapping.get("guard_profile") if isinstance(schema_mapping.get("guard_profile"), dict) else {}
    data_profile = guard_profile.get("data_profile") if isinstance(guard_profile.get("data_profile"), dict) else {}
    pending_review = (
        guard_profile.get("status") == "REVIEW_REQUIRED"
        and data_profile.get("file_sha256") == file_hash
        and data_profile.get("sheet_name") == dataset.get("sheet_name")
    )
    if relevance.status == "REVIEW_REQUIRED" and relevance_confirmed and pending_review:
        return relevance

    code = "RELEVANCE_REJECTED" if relevance.status == "REJECTED" else "RELEVANCE_REVIEW_REQUIRED"
    raise HTTPException(
        status_code=422,
        detail={
            "code": code,
            "guard_result": relevance.to_dict(),
            "confirmation_accepted": False,
        },
    )


async def _authorize_ai(
    db: AsyncSession,
    *,
    user_id: int,
    request_kind: str,
    reserved_tokens: int,
):
    guard = AiSpendGuard(db)
    try:
        reservation = await guard.authorize(
            user_id=user_id,
            model=_provider_model(),
            request_kind=request_kind,
            reserved_tokens=reserved_tokens,
        )
    except AiSpendDenied as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return guard, reservation


@router.post("/sales")
async def analyze_sales(
    payload: AnalysisPayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not is_valid_analysis_direction(payload.analysis_direction):
        allowed = ", ".join(sorted([*ANALYSIS_DIRECTIONS, "overview"]))
        raise HTTPException(
            status_code=400,
            detail=f"Unknown analysis_direction '{payload.analysis_direction}'. Must be one of: {allowed}, or omitted for a full overview.",
        )
    requested_user_id = user.id

    project, dataset, file_hash = await _load_bound_dataset(
        db,
        user=user,
        project_id=payload.project_id,
        saved_filename=payload.saved_filename,
    )
    relevance = await _evaluate_bound_dataset(
        bound_project=project,
        dataset=dataset,
        file_hash=file_hash,
        relevance_confirmed=payload.relevance_confirmed,
    )

    guard, reservation = await _authorize_ai(
        db,
        user_id=user.id,
        request_kind="sales_analysis",
        reserved_tokens=16384,
    )

    try:
        result = await sales_plugin.analyze(
            engine,
            workbook_name=project["saved_filename"],
            sheet_name=dataset["sheet_name"],
            headers=dataset["headers"],
            column_types=dataset["column_types"],
            rows=dataset["rows"],
            language=payload.report_language,
            analysis_direction=payload.analysis_direction,
        )
    except ValueError as e:
        await guard.fail(reservation)
        raise HTTPException(status_code=400, detail=str(e))
    except AiSpendDenied as exc:
        await guard.fail(reservation)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except Exception as e:
        await guard.fail(reservation)
        raise HTTPException(status_code=500, detail=f"Analysis failed: {e}")

    await guard.complete(reservation, metadata=result.metadata)

    # Audit log + structured logging
    await audit_service.log_event(db, requested_user_id, "analysis", payload.project_id)
    logger.info("analysis_completed", extra={"event": "analysis", "user_id": requested_user_id, "project_id": payload.project_id})

    metadata = result.metadata
    metadata["multi_language"] = _detect_multi_language(dataset["headers"])
    effective_direction = payload.analysis_direction or "overview"
    metadata["analysis_direction"] = effective_direction
    metadata["analysis_type"] = analysis_type_for(payload.analysis_direction)

    response = {
        "plugin": payload.plugin,
        "sheet": dataset["sheet_name"],
        "summary": result.summary,
        "highlights": result.highlights,
        "warnings": result.warnings,
        "recommendations": result.recommendations,
        "metadata": metadata,
        "recommended_questions": get_recommendations(payload.plugin, payload.report_language),
        "is_legacy": result.is_legacy,
    }
    # Include typed result if available (V2)
    if result.result is not None:
        response["result"] = result.result.model_dump()
    return response


@router.post("/chat")
async def chat_followup(
    payload: ChatPayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Follow-up conversation based on current analysis context."""
    project, dataset, file_hash = await _load_bound_dataset(
        db,
        user=user,
        project_id=payload.project_id,
        saved_filename=payload.saved_filename,
    )
    await _evaluate_bound_dataset(
        bound_project=project,
        dataset=dataset,
        file_hash=file_hash,
        relevance_confirmed=payload.relevance_confirmed,
    )

    provider = _get_provider()

    lang_name = LANG_NAMES.get(payload.report_language, "Chinese")

    context_parts = [f"You are a senior data analyst assistant. Respond in {lang_name}."]
    context_parts.append(f"You are analyzing a worksheet named '{dataset['sheet_name']}'.")

    if payload.report_summary:
        context_parts.append(f"\n## Current Analysis Report Summary\n{payload.report_summary}")

    if payload.report_highlights:
        context_parts.append("\n## Key Findings\n" + "\n".join(f"- {h}" for h in payload.report_highlights))

    if payload.report_warnings:
        context_parts.append("\n## Risks\n" + "\n".join(f"- {w}" for w in payload.report_warnings))

    if dataset["headers"]:
        col_info = "\n".join(
            f"  - {h} ({dataset['column_types'].get(h, 'unknown')})"
            for h in dataset["headers"]
        )
        context_parts.append(f"\n## Dataset Columns\n{col_info}")

    if dataset["rows"]:
        sample = dataset["rows"][:30]
        data_text = "\n".join(" | ".join(str(v) for v in row) for row in sample)
        context_parts.append(f"\n## Sample Data ({len(sample)} rows)\n{data_text}")

    context_parts.append(
        "\n## Instructions\n"
        "Answer the user's question based ONLY on the provided data and analysis context. "
        "Be concise and specific. If the question cannot be answered from the data, say so clearly."
    )

    system_prompt = "\n".join(context_parts)

    messages = [{"role": "system", "content": system_prompt}]
    for msg in payload.history:
        messages.append({"role": msg.role, "content": msg.content})
    messages.append({"role": "user", "content": payload.question})

    try:
        _assert_chat_prompt_budget(messages)
    except ChatPromptBudgetExceeded as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "CHAT_PROMPT_BUDGET_EXCEEDED",
                "message": "Chat prompt exceeds the model context budget.",
            },
        ) from exc

    api_key = provider._api_key
    base_url = provider._base_url
    model = provider._model

    payload_body = {
        "model": model,
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 2048,
    }

    estimated_input_tokens = _assert_chat_prompt_budget(messages)

    started_at = time.monotonic()
    guard, reservation = await _authorize_ai(
        db,
        user_id=user.id,
        request_kind="chat_followup",
        reserved_tokens=estimated_input_tokens + CHAT_OUTPUT_RESERVED_TOKENS,
    )

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                json=payload_body,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()
            raw = resp.json()
    except httpx.TimeoutException:
        await guard.fail(reservation)
        raise HTTPException(status_code=504, detail="AI request timed out")
    except httpx.HTTPStatusError as e:
        await guard.fail(reservation)
        raise HTTPException(status_code=502, detail=f"AI service error: {e.response.status_code}")
    except Exception as e:
        await guard.fail(reservation)
        raise HTTPException(status_code=500, detail=f"Chat failed: {e}")

    latency_ms = int((time.monotonic() - started_at) * 1000)

    try:
        answer = raw["choices"][0]["message"]["content"]
        usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else {}

        metadata = {
            "model": raw.get("model", model),
            "latency_ms": latency_ms,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        }
    except Exception as exc:
        await guard.fail(reservation)
        raise HTTPException(status_code=500, detail="Unexpected AI response format") from exc
    await guard.complete(reservation, metadata=metadata)

    return {
        "answer": answer,
        "recommended_questions": get_recommendations(payload.plugin, payload.report_language),
        "metadata": metadata,
    }
