"""M2.12.3 Action Item service.

Business action tracking: turn AI recommendations into trackable actions,
manage their execution state, and link actions to verification runs with
*factual* evidence only.

Design constraints:
- Full source chain is preserved: action -> source_run_id ->
  recommendation_id -> evidence snapshot (copied from result_json).
- Status is user-managed: pending / completed / cancelled.
- Verification linkage is mechanical (text matching of the already-parsed
  comparison result) and NEVER flips action status, because AI must not
  judge whether a task was executed; it may only explain metric changes.
"""

import difflib
import json
import re
import asyncio
import uuid
from contextlib import AbstractAsyncContextManager
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import logger
from app.models.action_item import ActionItem
from app.models.action_event_outbox import ActionEventOutbox
from app.models.analysis_run import AnalysisRun
from app.schemas.action_item import (
    ACTION_STATUSES,
    ActionItemUpdate,
)
from app.services import action_execution_service
from app.services import analysis_run_service
from app.services import growth_event_service
from app.services.feature_flags import is_enabled

MATCH_THRESHOLD = 0.85
OUTBOX_RETRY_BASE_SECONDS = 30
OUTBOX_RETRY_MAX_SECONDS = 600
OUTBOX_MAX_ATTEMPTS = 8


def next_retry_at(
    now: datetime,
    attempts: int,
    *,
    base_seconds: int = OUTBOX_RETRY_BASE_SECONDS,
    max_seconds: int = OUTBOX_RETRY_MAX_SECONDS,
) -> datetime:
    """Return capped exponential backoff for the just-recorded attempt."""
    if attempts < 1:
        raise ValueError("attempts must be positive")
    delay = min(base_seconds * (2 ** (attempts - 1)), max_seconds)
    return now + timedelta(seconds=delay)


async def enqueue_action_created_events(
    created: list[ActionItem],
    user_id: int,
    *,
    session: AsyncSession,
) -> None:
    """Queue one durable event per action in the same business transaction."""
    if not is_enabled("growth_events_enabled"):
        return
    for action in created:
        # Action IDs are externally predictable. Use a random delivery key and
        # keep the Action binding in dedicated columns/payload for ownership
        # checks in record_event.
        delivery_key = uuid.uuid4().hex
        session.add(
            ActionEventOutbox(
                event_id=f"action-created-{delivery_key}",
                action_id=action.id,
                project_id=action.project_id,
                user_id=user_id,
                payload={
                    "client_event_id": f"action-created-{delivery_key}",
                    "event_name": "action_created",
                    "source": "backend",
                    "session_id": None,
                    "anonymous_id": None,
                    "user_id": user_id,
                    "project_id": action.project_id,
                    "is_test": False,
                    "properties": {"action_id": action.id},
                },
                status="pending",
                attempts=0,
                next_attempt_at=datetime.now(timezone.utc),
                last_error=None,
            )
        )


async def process_action_event_outbox(
    db: AsyncSession,
    *,
    limit: int = 100,
    max_attempts: int = OUTBOX_MAX_ATTEMPTS,
    now: datetime | None = None,
) -> dict[str, int]:
    """Deliver due action events once each using at-least-once semantics.

    ``record_event`` deduplicates by client_event_id, so a crash between the
    growth-event commit and outbox status commit is safe to retry.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    if max_attempts <= 0:
        raise ValueError("max_attempts must be positive")
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    processed = 0
    failed = 0

    for _ in range(limit):
        result = await db.execute(
            select(ActionEventOutbox)
            .where(
                ActionEventOutbox.status == "pending",
                ActionEventOutbox.next_attempt_at <= current_time,
            )
            .order_by(ActionEventOutbox.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        outbox = result.scalar_one_or_none()
        if outbox is None:
            break

        outbox.attempts += 1
        outbox.last_attempt_at = current_time
        outbox.next_attempt_at = current_time
        try:
            payload = growth_event_service.sanitize_event_payload(outbox.payload)
            await growth_event_service.record_event(db, payload, commit=False)
        except ValueError as exc:
            outbox_id = outbox.id
            attempts = outbox.attempts
            await db.rollback()
            await db.execute(
                update(ActionEventOutbox)
                .where(ActionEventOutbox.id == outbox_id)
                .values(
                    status="failed",
                    attempts=attempts,
                    last_attempt_at=current_time,
                    next_attempt_at=current_time,
                    last_error=f"InvalidOutboxPayload {type(exc).__name__}: {exc}"[:2000],
                )
            )
            await db.commit()
            failed += 1
            continue
        except Exception as exc:
            outbox_id = outbox.id
            attempts = outbox.attempts
            await db.rollback()
            retry_status = "pending" if attempts < max_attempts else "failed"
            await db.execute(
                update(ActionEventOutbox)
                .where(ActionEventOutbox.id == outbox_id)
                .values(
                    status=retry_status,
                    attempts=attempts,
                    last_attempt_at=current_time,
                    next_attempt_at=next_retry_at(current_time, attempts),
                    last_error=f"{type(exc).__name__}: {exc}"[:2000],
                )
            )
            await db.commit()
            failed += 1
            continue

        outbox.status = "completed"
        outbox.processed_at = current_time
        await db.commit()
        processed += 1

    return {"processed": processed, "failed": failed}


async def run_action_event_outbox_worker(
    session_factory: Callable[[], AbstractAsyncContextManager],
    stop_event: asyncio.Event,
    *,
    interval_seconds: int = 30,
    max_cycles: int | None = None,
    worker_state: dict | None = None,
) -> dict[str, int]:
    """Continuously drain due outbox rows in bounded batches.

    The loop owns only worker reliability. Core API requests use their own
    sessions and do not share a transaction with this background loop.
    """
    if interval_seconds < 0:
        raise ValueError("interval_seconds must not be negative")
    cycles = 0
    processed = 0
    failed = 0
    database_errors = 0

    while max_cycles is None or cycles < max_cycles:
        if stop_event.is_set():
            break
        cycles += 1
        if not is_enabled("growth_events_enabled"):
            logger.warning(
                "outbox_worker_paused_feature_disabled",
                extra={"event": "outbox_worker", "cycles": cycles},
            )
            if worker_state is not None:
                worker_state["last_run_at"] = datetime.now(timezone.utc)
                worker_state["last_result"] = {"processed": 0, "failed": 0}
        else:
            try:
                async with session_factory() as db:
                    result = await process_action_event_outbox(db)
                processed += result["processed"]
                failed += result["failed"]
                if worker_state is not None:
                    worker_state["last_run_at"] = datetime.now(timezone.utc)
                    worker_state["last_result"] = result
                if result["processed"] or result["failed"]:
                    logger.info(
                        "outbox_worker_cycle",
                        extra={
                            "event": "outbox_worker",
                            "cycles": cycles,
                            "processed": result["processed"],
                            "failed": result["failed"],
                        },
                    )
            except Exception as exc:
                database_errors += 1
                if worker_state is not None:
                    worker_state["last_run_at"] = datetime.now(timezone.utc)
                    worker_state["last_error"] = type(exc).__name__
                logger.error(
                    "outbox_worker_cycle_failed",
                    extra={
                        "event": "outbox_worker",
                        "cycles": cycles,
                        "error_type": type(exc).__name__,
                    },
                )

        if max_cycles is not None and cycles >= max_cycles:
            break
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            pass

    return {
        "cycles": cycles,
        "processed": processed,
        "failed": failed,
        "database_errors": database_errors,
    }


async def outbox_health(db: AsyncSession) -> dict[str, object]:
    """Return aggregate outbox status without exposing payload contents."""
    status_result = await db.execute(
        select(ActionEventOutbox.status, func.count())
        .group_by(ActionEventOutbox.status)
    )
    counts = {status: int(count) for status, count in status_result.all()}
    pending_count = counts.get("pending", 0)
    failed_count = counts.get("failed", 0)
    completed_count = counts.get("completed", 0)
    attempts_result = await db.execute(
        select(func.max(ActionEventOutbox.attempts)).where(
            ActionEventOutbox.status.in_(["pending", "failed"])
        )
    )
    oldest_result = await db.execute(
        select(func.min(ActionEventOutbox.created_at)).where(
            ActionEventOutbox.status.in_(["pending", "failed"])
        )
    )
    last_processed_result = await db.execute(
        select(func.max(ActionEventOutbox.processed_at)).where(
            ActionEventOutbox.status == "completed"
        )
    )
    last_error_result = await db.execute(
        select(func.max(ActionEventOutbox.updated_at)).where(
            ActionEventOutbox.status == "failed"
        )
    )
    return {
        "pending": pending_count,
        "failed": failed_count,
        "completed": completed_count,
        "max_retry_attempts": attempts_result.scalar_one_or_none() or 0,
        "earliest_pending_or_failed_at": oldest_result.scalar_one_or_none(),
        "last_processed_at": last_processed_result.scalar_one_or_none(),
        "last_failed_at": last_error_result.scalar_one_or_none(),
    }


# ---------------------------------------------------------------------------
# Recommendation extraction from a stored AnalysisRun (no re-parsing via AI)
# ---------------------------------------------------------------------------

def _jstr(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return None


def extract_recommendations(result_json: str | None) -> list[dict]:
    """Return normalized recommendation dicts from an AnalysisRun result_json.

    Structured recommendations look like:
      {"id": "recommendation_x", "title": "...", "description": "...",
       "priority": "high", "evidence": {...}, "expected_impact": {...}}
    Legacy text lists are handled defensively and skipped when untitled.
    """
    if not result_json:
        return []
    try:
        data = json.loads(result_json)
    except (json.JSONDecodeError, TypeError):
        return []
    raw = data.get("recommendations") or []
    if not isinstance(raw, list):
        return []

    out: list[dict] = []
    for item in raw:
        if isinstance(item, str):
            title = item.strip()
            if not title:
                continue
            out.append(
                {
                    "recommendation_id": None,
                    "title": title,
                    "description": "",
                    "priority": None,
                    "evidence": None,
                    "expected_impact": None,
                    "expected_result": None,
                }
            )
            continue
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        rid = item.get("id")
        ei = item.get("expected_impact") if isinstance(item.get("expected_impact"), dict) else None
        out.append(
            {
                "recommendation_id": str(rid) if rid else None,
                "title": title,
                "description": str(item.get("description") or "").strip(),
                "priority": str(item.get("priority") or "").strip() or None,
                "evidence": item.get("evidence"),
                "expected_impact": ei,
                "expected_result": str(ei.get("expected_result") or "").strip() if ei else None,
            }
        )
    return out


# ---------------------------------------------------------------------------
# Text matching (mechanical, deterministic; no LLM involved)
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+")


def _normalize(text: str) -> str:
    tokens = _TOKEN_RE.findall((text or "").lower())
    return " ".join(tokens)


def _similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

async def create_actions_from_run(
    db: AsyncSession,
    project_id: int,
    user_id: int,
    run_id: int,
) -> tuple[list[ActionItem], list[ActionItem]]:
    """Create Action Items from an AnalysisRun's recommendations (idempotent).

    Returns (created, existing). A recommendation is considered existing when
    the same (project, source_run, recommendation_id) is already present, or
    (project, source_run, description) when no stable recommendation id exists.
    """
    run = await analysis_run_service.get_run(db, run_id)
    if run is None or run.project_id != project_id:
        raise ValueError("run_not_found")

    recs = extract_recommendations(run.result_json)
    existing_rows = await _list_existing(db, project_id, run_id)
    existing_by_rid = {
        r.recommendation_id: r for r in existing_rows if r.recommendation_id
    }
    existing_by_desc = {_normalize(r.description): r for r in existing_rows}

    created: list[ActionItem] = []
    existing: list[ActionItem] = []
    for rec in recs:
        match = None
        rid = rec["recommendation_id"]
        if rid and rid in existing_by_rid:
            match = existing_by_rid[rid]
        else:
            match = existing_by_desc.get(_normalize(rec["title"]))
        if match is not None:
            existing.append(match)
            continue
        binding = action_execution_service.auto_bind_target_metric(rec["title"])
        action = ActionItem(
            project_id=project_id,
            source_run_id=run_id,
            user_id=user_id,
            recommendation_id=rid,
            description=rec["title"],
            detail=rec["description"] or None,
            priority_snapshot=rec["priority"],
            action_type="recommendation",
            evidence_snapshot=_jstr(rec["evidence"]),
            expected_impact=_jstr(rec["expected_impact"]),
            expected_result=rec["expected_result"],
            target_metric_name=binding["target_metric_name"],
            target_direction=binding["target_direction"],
            target_metric_source=binding["target_metric_source"],
            status="pending",
        )
        db.add(action)
        created.append(action)

    if created:
        await db.flush()
        await enqueue_action_created_events(created, user_id, session=db)
        await db.commit()
        for action in created:
            await db.refresh(action)
    return created, existing


async def _list_existing(db: AsyncSession, project_id: int, run_id: int) -> list[ActionItem]:
    result = await db.execute(
        select(ActionItem).where(
            ActionItem.project_id == project_id,
            ActionItem.source_run_id == run_id,
        )
    )
    return list(result.scalars().all())


async def get_action(db: AsyncSession, project_id: int, user_id: int, action_id: int) -> ActionItem | None:
    result = await db.execute(
        select(ActionItem).where(
            ActionItem.id == action_id,
            ActionItem.project_id == project_id,
            ActionItem.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def list_actions(
    db: AsyncSession,
    project_id: int,
    user_id: int,
    status: str | None = None,
) -> list[ActionItem]:
    query = (
        select(ActionItem)
        .where(ActionItem.project_id == project_id, ActionItem.user_id == user_id)
        .order_by(ActionItem.created_at.desc())
    )
    if status:
        query = query.where(ActionItem.status == status)
    result = await db.execute(query)
    return list(result.scalars().all())


async def update_action(
    db: AsyncSession,
    project_id: int,
    user_id: int,
    action_id: int,
    data: ActionItemUpdate,
) -> ActionItem | None:
    action = await get_action(db, project_id, user_id, action_id)
    if action is None:
        return None

    if data.description is not None:
        action.description = data.description.strip()
    if data.owner is not None:
        action.owner = data.owner.strip() or None
    if data.deadline is not None:
        action.deadline = data.deadline
    if data.target_metric_name is not None:
        name = data.target_metric_name.strip() or None
        action.target_metric_name = name
        if name:
            action.target_metric_source = (
                data.target_metric_source.strip()
                if data.target_metric_source is not None
                else "user"
            )
        else:
            action.target_metric_name = None
            action.target_direction = None
            action.target_metric_source = "none"
    if data.target_direction is not None:
        direction = data.target_direction.strip() or None
        if direction not in (None, "up", "down"):
            raise ValueError("invalid_target_direction")
        action.target_direction = direction
    if data.target_metric_source is not None:
        source = data.target_metric_source.strip()
        if source not in ("user", "code_keyword", "none"):
            raise ValueError("invalid_target_metric_source")
        action.target_metric_source = source
    if data.status is not None:
        if data.status not in ACTION_STATUSES:
            raise ValueError("invalid_status")
        action.status = data.status

    if action.status == "completed":
        if action.completed_at is None:
            action.completed_at = datetime.now(timezone.utc)
    else:
        action.completed_at = None

    await db.commit()
    await db.refresh(action)
    return action


async def get_action_overview(db: AsyncSession, project_id: int, user_id: int) -> dict:
    rows = await list_actions(db, project_id, user_id)
    overview = {
        "total": len(rows), "pending": 0, "completed": 0, "cancelled": 0,
        "verified": 0, "executed": 0, "observed": 0,
        "aligned": 0, "not_aligned": 0, "unable_to_verify": 0,
    }
    for action in rows:
        overview[action.status] = overview.get(action.status, 0) + 1
        if action.verification_run_id is not None:
            overview["verified"] += 1
    if rows:
        exec_counts, obs_summary = await action_execution_service.get_action_stats(
            db, [a.id for a in rows]
        )
        for action in rows:
            if exec_counts.get(action.id, 0) > 0:
                overview["executed"] += 1
            summary = obs_summary.get(action.id)
            if summary and summary.get("total", 0) > 0:
                overview["observed"] += 1
                overview["aligned"] += summary.get("aligned", 0)
                overview["not_aligned"] += summary.get("not_aligned", 0)
                overview["unable_to_verify"] += summary.get("unable_to_verify", 0)
    return overview


# ---------------------------------------------------------------------------
# Verification linkage (factual only)
# ---------------------------------------------------------------------------

async def link_actions_to_verification(
    db: AsyncSession,
    project_id: int,
    verification_run_id: int,
) -> int:
    """Link actions to a completed verification run.

    - Actions whose source_run_id == verification.parent_run_id are linked
      (records verification_run_id + verified_at).
    - When a mechanical text match against comparison.recommendation_results
      exists, the matched factual evidence is snapshotted into
      verification_evidence.
    - Action status is NEVER changed here.
    Returns the number of actions linked.
    """
    run = await analysis_run_service.get_run(db, verification_run_id)
    if run is None or run.project_id != project_id or run.analysis_type != "verification":
        return 0
    parent_run_id = run.parent_run_id
    if not parent_run_id:
        return 0

    recommendation_results: list[dict] = []
    try:
        comparison = json.loads(run.comparison_result or run.result_json or "{}")
        recommendation_results = comparison.get("recommendation_results") or []
    except (json.JSONDecodeError, TypeError):
        recommendation_results = []

    result = await db.execute(
        select(ActionItem).where(
            ActionItem.project_id == project_id,
            ActionItem.source_run_id == parent_run_id,
        )
    )
    actions = list(result.scalars().all())
    if not actions:
        return 0

    linked = 0
    now = datetime.now(timezone.utc)
    for action in actions:
        evidence = None
        if recommendation_results:
            best = max(
                recommendation_results,
                key=lambda r: _similarity(
                    str(r.get("recommendation") or ""), action.description
                ),
                default=None,
            )
            if best is not None and _similarity(
                str(best.get("recommendation") or ""), action.description
            ) >= MATCH_THRESHOLD:
                evidence = {
                    "recommendation": best.get("recommendation"),
                    "evidence": best.get("evidence"),
                    "reason": best.get("reason"),
                }
        action.verification_run_id = verification_run_id
        action.verification_evidence = _jstr(evidence)
        action.verified_at = now
        linked += 1

    if linked:
        await db.commit()
    return linked
