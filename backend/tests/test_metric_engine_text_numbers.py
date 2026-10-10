"""Regression tests for text-formatted numeric cells in the metric engine."""

import asyncio
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.metric_engine import _parse_number, compute_metrics
from app.services.schema_intelligence import detect_schema_intelligent


HEADERS = ["订单日期", "客户名称", "商品名称", "销售金额", "购买数量"]
ROWS = [
    ["2026-06-01", "客户A", "商品A", "1,000", "1"],
    ["2026-07-01", "客户B", "商品A", "3,200.55", "3"],
    ["2026-07-02", "客户B", "商品B", "约2,300", "2"],
]
COLUMN_TYPES = {
    "订单日期": "date",
    "客户名称": "text",
    "商品名称": "text",
    "销售金额": "text",
    "购买数量": "text",
}


def _metrics():
    detection = asyncio.run(
        detect_schema_intelligent(
            HEADERS,
            COLUMN_TYPES,
            rows_sample=ROWS,
            industry_hint="零售",
            use_agent=False,
        )
    )
    dataset = {
        "headers": HEADERS,
        "column_types": COLUMN_TYPES,
        "rows": ROWS,
    }
    return {
        metric["metric_name"]: metric
        for metric in compute_metrics(dataset, detection.to_dict())
    }


def test_schema_detects_text_numbers_before_metrics_are_computed():
    detection = asyncio.run(
        detect_schema_intelligent(
            HEADERS,
            COLUMN_TYPES,
            rows_sample=ROWS,
            industry_hint="零售",
            use_agent=False,
        )
    )
    mappings = {m["source_column"]: m for m in detection.to_dict()["mappings"]}
    assert mappings["销售金额"]["canonical_key"] == "sales_amount"
    assert mappings["销售金额"]["confidence_tier"] == "high"


def test_text_amounts_compute_core_sales_metrics():
    metrics = _metrics()
    assert metrics["total_sales"]["availability"] == "available"
    assert metrics["total_sales"]["value"] == 6500.55
    assert metrics["sales_growth"]["availability"] == "available"
    assert metrics["sales_growth"]["value"] == 4.5006


def test_text_amounts_compute_customer_and_product_metrics():
    metrics = _metrics()
    assert metrics["customer_count"]["value"] == 2
    assert metrics["customer_concentration"]["availability"] == "available"
    assert abs(metrics["customer_concentration"]["value"] - 0.8462) < 0.0001
    assert metrics["product_sales_rank"]["value"] == "商品A"
    assert metrics["product_sales_rank"]["evidence_rows"][0]["sales"] == 4200.55


def test_text_amounts_compute_average_order_value():
    metrics = _metrics()
    assert metrics["average_order_value"]["availability"] == "available"
    assert metrics["average_order_value"]["value"] == 2166.85


def test_parse_number_keeps_finite_values_and_rejects_nonfinite_values():
    assert _parse_number(0) == 0.0
    assert _parse_number(-12.5) == -12.5
    assert _parse_number("1,000") == 1000.0
    assert _parse_number("-3,200.55") == -3200.55

    for value in ("nan", "NaN", "inf", "Infinity", "-inf", "-Infinity"):
        assert _parse_number(value) is None, value

    for value in (float("nan"), float("inf"), float("-inf")):
        assert _parse_number(value) is None, value


def test_parse_number_rejects_empty_and_invalid_values():
    for value in (None, "", "   ", "abc", "(1,000)"):
        assert _parse_number(value) is None, value


def test_nonfinite_amounts_do_not_enter_metric_aggregations():
    headers = ["订单日期", "客户名称", "商品名称", "销售金额"]
    rows = [
        ["2026-06-01", "客户A", "商品A", 100],
        ["2026-07-01", "客户B", "商品B", 200],
        ["2026-07-02", "客户B", "商品B", "nan"],
        ["2026-07-03", "客户B", "商品B", float("inf")],
    ]
    mapping = {
        "mappings": [
            {"availability": "available", "source_column": "订单日期", "canonical_key": "order_date"},
            {"availability": "available", "source_column": "客户名称", "canonical_key": "customer_name"},
            {"availability": "available", "source_column": "商品名称", "canonical_key": "product_name"},
            {"availability": "available", "source_column": "销售金额", "canonical_key": "sales_amount"},
        ]
    }
    metrics = {
        metric["metric_name"]: metric
        for metric in compute_metrics(
            {"headers": headers, "column_types": {}, "rows": rows}, mapping
        )
    }

    assert metrics["total_sales"]["availability"] == "available"
    assert metrics["total_sales"]["value"] == 300.0
    assert metrics["sales_growth"]["availability"] == "available"
    assert metrics["sales_growth"]["value"] == 1.0
    assert metrics["customer_concentration"]["availability"] == "available"
    assert abs(metrics["customer_concentration"]["value"] - (200 / 300)) < 0.0001
    assert metrics["product_sales_rank"]["value"] == "商品B"
    assert metrics["product_sales_rank"]["evidence_rows"][0]["sales"] == 200.0
