"""Deterministic, AI-free relevance and context guard for Excel analysis.

This service is intentionally independent of access analytics. It never calls
an AI provider and never trusts file names as the sole decision input.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.services.canonical_schema import normalize_header


class RelevanceGuardDenied(Exception):
    """Raised when a dataset must not proceed to an AI call."""

    def __init__(self, result: "RelevanceGuardResult"):
        self.result = result
        super().__init__(result.reason_codes[0] if result.reason_codes else "RELEVANCE_GUARD")


BUSINESS_KEYWORDS: dict[str, tuple[str, ...]] = {
    "sales_orders": (
        "sales", "order", "revenue", "amount", "qty", "quantity", "price",
        "销售", "订单", "营收", "收入", "金额", "数量", "单价",
    ),
    "crm_customers": (
        "customer", "client", "lead", "contact", "deal", "pipeline", "stage",
        "客户", "线索", "联系人", "商机", "阶段", "成交",
    ),
    "marketing_ads": (
        "campaign", "ad", "impression", "click", "ctr", "cpc", "cpa", "roas",
        "广告", "投放", "曝光", "点击", "活动",
    ),
    "inventory_products": (
        "sku", "inventory", "stock", "warehouse", "product", "item", "inbound",
        "outbound", "库存", "商品", "产品", "仓库", "入库", "出库",
    ),
    "finance_summary": (
        "revenue", "cost", "expense", "budget", "profit", "margin", "finance",
        "收入", "成本", "费用", "预算", "利润", "毛利", "财务", "经营",
    ),
}

NON_BUSINESS_KEYWORDS: tuple[str, ...] = (
    "class schedule", "course", "timetable", "travel itinerary", "itinerary",
    "game score", "contact list", "课程", "课程表", "课表", "行程", "旅行计划",
    "游戏", "成绩表", "通讯录",
)

PERIOD_HINTS = ("period", "month", "quarter", "week", "year", "月份", "季度", "周期", "年度", "周")
GENERIC_CONTEXT_HINTS = (
    "date", "period", "month", "quarter", "week", "year", "time",
    "name", "note", "remark", "id", "number",
    "日期", "时间", "月份", "季度", "年度", "周期", "周", "名称", "备注", "编号",
)
COMPLEMENTARY_CONTEXT_TYPES: set[frozenset[str]] = {
    frozenset(("sales_orders", "marketing_ads")),
    frozenset(("sales_orders", "crm_customers")),
    frozenset(("sales_orders", "inventory_products")),
    frozenset(("finance_summary", "marketing_ads")),
    frozenset(("finance_summary", "inventory_products")),
}


def _as_rows(rows: Any) -> list[list[Any]]:
    if not isinstance(rows, list):
        return []
    return [row if isinstance(row, list) else [] for row in rows]


def _parse_date(value: Any) -> datetime | None:
    if hasattr(value, "year") and hasattr(value, "month"):
        return value
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    for pattern in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y-%m", "%Y年%m月"):
        try:
            return datetime.strptime(cleaned, pattern)
        except ValueError:
            pass
    return None


def _row_count(rows: list[list[Any]], header_count: int) -> int:
    if header_count <= 0:
        return 0
    return sum(
        1
        for row in rows
        if any(i < len(row) and str(row[i]).strip() for i in range(header_count))
    )


def _classify_headers(headers: list[str]) -> set[str]:
    normalized = [normalize_header(str(header)) for header in headers]
    types: set[str] = set()
    for business_type, keywords in BUSINESS_KEYWORDS.items():
        if any(keyword in header for header in normalized for keyword in keywords):
            types.add(business_type)
    return types


def _match_non_business(headers: list[str]) -> bool:
    normalized = [normalize_header(str(header)) for header in headers]
    return any(keyword in header for header in normalized for keyword in NON_BUSINESS_KEYWORDS)


def _has_period_column(headers: list[str]) -> bool:
    normalized = [normalize_header(str(header)) for header in headers]
    return any(hint in header for header in normalized for hint in PERIOD_HINTS)


def _is_generic_context_header(header: str) -> bool:
    normalized = normalize_header(header)
    return any(hint in normalized for hint in GENERIC_CONTEXT_HINTS)


def _specific_context_headers(headers: list[str]) -> set[str]:
    return {
        normalize_header(str(header))
        for header in headers
        if not _is_generic_context_header(str(header))
    }


def build_data_profile(
    dataset: dict[str, Any],
    *,
    file_sha256: str | None = None,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    headers = [str(header) for header in dataset.get("headers") or []]
    rows = _as_rows(dataset.get("rows"))
    column_types = dataset.get("column_types") or {}
    date_values: list[datetime] = []
    date_columns = [header for header, value_type in column_types.items() if value_type == "date"]
    for header in date_columns:
        index = headers.index(header)
        for row in rows:
            if index < len(row):
                parsed = _parse_date(row[index])
                if parsed:
                    date_values.append(parsed)
    profile: dict[str, Any] = {
        "sheet_name": sheet_name or dataset.get("sheet_name"),
        "headers": headers,
        "canonical_fields": sorted(
            normalize_header(header) for header in headers
        ),
        "column_types": dict(column_types),
        "row_count": dataset.get("row_count")
        if isinstance(dataset.get("row_count"), int) and dataset.get("row_count") >= 0
        else _row_count(rows, len(headers)),
    }
    if date_values:
        profile["date_range"] = {
            "min": min(date_values).isoformat(),
            "max": max(date_values).isoformat(),
        }
    if file_sha256:
        profile["file_sha256"] = file_sha256
    return profile


@dataclass
class RelevanceGuardResult:
    status: str
    business_types: list[str] = field(default_factory=list)
    confidence: float = 0.0
    reasons: list[str] = field(default_factory=list)
    reason_codes: list[str] = field(default_factory=list)
    sheet_options: list[dict[str, Any]] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    data_profile: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "business_types": self.business_types,
            "confidence": self.confidence,
            "reasons": self.reasons,
            "reason_codes": self.reason_codes,
            "sheet_options": self.sheet_options,
            "evidence": self.evidence,
            "data_profile": self.data_profile,
        }


def _evaluate_sheet(dataset: dict[str, Any], file_sha256: str | None = None) -> RelevanceGuardResult:
    headers = [str(header) for header in dataset.get("headers") or []]
    rows = _as_rows(dataset.get("rows"))
    column_types = {
        str(header): str(dataset.get("column_types", {}).get(header, "text"))
        for header in headers
    }
    numeric_headers = [header for header in headers if column_types.get(header) == "number"]
    date_headers = [header for header in headers if column_types.get(header) == "date"]
    text_headers = [header for header in headers if column_types.get(header) == "text"]
    business_types = sorted(_classify_headers(headers))
    row_count = dataset.get("row_count")
    if not isinstance(row_count, int) or row_count < 0:
        row_count = _row_count(rows, len(headers))
    profile = build_data_profile(dataset, file_sha256=file_sha256)

    evidence = {
        "numeric_headers": numeric_headers,
        "date_headers": date_headers,
        "text_headers": text_headers[:10],
        "row_count": row_count,
        "non_business_match": _match_non_business(headers),
        "has_period_column": _has_period_column(headers),
    }
    base = RelevanceGuardResult(
        status="REVIEW_REQUIRED",
        business_types=business_types,
        confidence=0.5,
        evidence=evidence,
        data_profile=profile,
    )

    if not headers or (not rows and row_count == 0):
        base.status = "REJECTED"
        base.reason_codes = ["EMPTY_OR_UNPARSEABLE"]
        base.reasons = ["工作簿没有可识别的表头或数据。"]
        return base

    if not numeric_headers and not date_headers and not business_types:
        base.status = "REJECTED"
        base.reason_codes = ["NO_ANALYZABLE_BUSINESS_EVIDENCE"]
        base.reasons = ["未找到可支持业务分析的字段。"]
        return base

    if _match_non_business(headers) and not business_types and not numeric_headers:
        base.status = "REJECTED"
        base.reason_codes = ["EXPLICIT_NON_BUSINESS_CONTENT"]
        base.reasons = ["内容与业务分析明显无关。"]
        return base

    if business_types:
        base.status = "PASSED"
        base.confidence = 0.9
        base.reasons = ["识别到明确的业务字段证据。"]
        return base

    # Generic but analyzable business tables: keep uncertain cases with the
    # user rather than paying for AI to guess.
    if len(numeric_headers) >= 2 and len(text_headers) >= 1:
        base.status = "PASSED"
        base.business_types = ["general_business"]
        base.confidence = 0.75
        base.reasons = ["结构化数据包含至少两个数值列和一个业务维度列。"]
        return base

    if len(numeric_headers) == 1 and len(text_headers) >= 1 and row_count >= 3:
        base.status = "REVIEW_REQUIRED"
        base.reason_codes = ["AMBIGUOUS_BUSINESS_TYPE"]
        base.reasons = ["数据结构可能是业务数据，但业务类型不够明确。"]
        return base

    base.status = "REVIEW_REQUIRED"
    base.reason_codes = ["LOW_STRUCTURE_CONFIDENCE"]
    base.reasons = ["无法确认该工作表适合业务分析。"]
    return base


def evaluate_business_relevance(
    dataset: dict[str, Any],
    *,
    workbook_profile: dict[str, Any] | None = None,
    file_sha256: str | None = None,
) -> RelevanceGuardResult:
    """Evaluate the active sheet, with deterministic multi-sheet escape hatch."""
    result = _evaluate_sheet(dataset, file_sha256=file_sha256)
    if result.status == "PASSED" or not workbook_profile:
        return result

    candidates: list[dict[str, Any]] = []
    for sheet in workbook_profile.get("sheets") or []:
        if not isinstance(sheet, dict) or not sheet.get("headers"):
            continue
        sheet_dataset = {
            "sheet_name": sheet.get("name"),
            "row_count": sheet.get("row_count"),
            "headers": sheet.get("headers") or [],
            "column_types": sheet.get("column_types") or {},
            "rows": sheet.get("rows") or [],
        }
        sheet_result = _evaluate_sheet(sheet_dataset, file_sha256=file_sha256)
        if sheet_result.status == "PASSED":
            candidates.append(
                {
                    "name": sheet.get("name"),
                    "row_count": sheet.get("row_count"),
                    "business_types": sheet_result.business_types,
                }
            )
    if candidates:
        result.status = "REVIEW_REQUIRED"
        result.reason_codes = ["MULTI_SHEET_REVIEW_REQUIRED"]
        result.reasons = ["当前工作表不适合分析，但其他工作表可能包含业务数据。"]
        result.sheet_options = candidates
    return result


@dataclass
class ContextContinuityResult:
    status: str
    reason_codes: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "reason_codes": self.reason_codes,
            "reasons": self.reasons,
            "evidence": self.evidence,
        }


def evaluate_context_continuity(
    dataset: dict[str, Any],
    *,
    prior_profile: dict[str, Any] | None = None,
    file_sha256: str | None = None,
    reanalysis_requested: bool = False,
) -> ContextContinuityResult:
    """Compare a new dataset with the prior project context without AI."""
    profile = build_data_profile(dataset, file_sha256=file_sha256)
    if not prior_profile:
        return ContextContinuityResult(
            status="CONTINUOUS",
            evidence={"reason": "no_prior_context"},
        )

    old_headers = [str(header) for header in prior_profile.get("headers") or []]
    new_headers = [str(header) for header in profile.get("headers") or []]
    overlap = set(old_headers) & set(new_headers)
    old_specific = _specific_context_headers(old_headers)
    new_specific = _specific_context_headers(new_headers)
    specific_overlap = old_specific & new_specific
    generic_overlap = (set(old_headers) - old_specific) & (set(new_headers) - new_specific)
    old_business_types = _classify_headers(old_headers)
    new_business_types = _classify_headers(new_headers)
    evidence = {
        "old_headers": sorted(old_headers),
        "new_headers": sorted(new_headers),
        "header_overlap": sorted(overlap),
        "specific_header_overlap": sorted(specific_overlap),
        "generic_header_overlap": sorted(generic_overlap),
        "old_business_types": sorted(old_business_types),
        "new_business_types": sorted(new_business_types),
    }

    old_hash = prior_profile.get("file_sha256")
    if old_hash and file_sha256 and old_hash == file_sha256 and not reanalysis_requested:
        return ContextContinuityResult(
            status="REVIEW_REQUIRED",
            reason_codes=["DUPLICATE_FILE"],
            reasons=["检测到相同文件。请优先复用已有结果，或在明确需要时选择重新分析。"],
            evidence=evidence,
        )

    if not old_headers or not new_headers:
        return ContextContinuityResult(
            status="REVIEW_REQUIRED",
            reason_codes=["CONTEXT_STRUCTURE_UNKNOWN"],
            reasons=["无法比较新文件与历史分析的结构。"],
            evidence=evidence,
        )

    if specific_overlap:
        if old_business_types & new_business_types:
            return ContextContinuityResult(
                status="CONTINUOUS",
                evidence={**evidence, "decision_basis": "matching_business_headers"},
            )

        if (
            old_business_types
            and new_business_types
            and frozenset(old_business_types | new_business_types)
            in COMPLEMENTARY_CONTEXT_TYPES
        ):
            return ContextContinuityResult(
                status="CONTINUOUS",
                evidence={
                    **evidence,
                    "decision_basis": "matching_complementary_business_types",
                },
            )

        if len(old_specific) and len(new_specific):
            overlap_ratio = len(specific_overlap) / min(len(old_specific), len(new_specific))
            if overlap_ratio >= 0.6:
                return ContextContinuityResult(
                    status="CONTINUOUS",
                    evidence={
                        **evidence,
                        "decision_basis": "high_specific_header_similarity",
                    },
                )

        return ContextContinuityResult(
            status="REVIEW_REQUIRED",
            reason_codes=["CONTEXT_STRUCTURE_DIFFERENT"],
            reasons=["新文件与历史上下文结构不同，请确认是否延续同一分析上下文。"],
            evidence=evidence,
        )

    if generic_overlap:
        return ContextContinuityResult(
            status="REVIEW_REQUIRED",
            reason_codes=["ONLY_GENERIC_CONTEXT_FIELDS"],
            reasons=["新文件只与历史上下文共享通用字段，不足以确认上下文连续。"],
            evidence=evidence,
        )

    return ContextContinuityResult(
        status="NEW_CONTEXT_REQUIRED",
        reason_codes=["UNRELATED_CONTEXT"],
        reasons=["新文件与当前项目的历史分析明显无关，请创建新项目或确认新的分析上下文。"],
        evidence=evidence,
    )


def file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def legacy_context_decision(guard_result: dict[str, Any] | None) -> dict[str, Any]:
    """Never treat a missing legacy guard as an implicit PASS."""
    if isinstance(guard_result, dict) and guard_result.get("status") == "PASSED":
        return {
            "status": "PASSED",
            "reason_codes": [],
            "reasons": [],
        }
    return {
        "status": "REVIEW_REQUIRED",
        "reason_codes": ["LEGACY_CONTEXT_RECONFIRMATION_REQUIRED"],
        "reasons": ["历史分析缺少当前门禁证据，请重新分析或明确确认新的上下文。"],
    }
