import json
import logging
from io import BytesIO
from typing import Any
from uuid import UUID

import httpx
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from sqlalchemy.orm import Session

from app.agents.copilot import (
    _build_chat_completions_url,
    _collect_verified_evidence,
    build_deterministic_copilot_answer,
)
from app.core.config import Settings
from app.schemas.chart_analytics import AiReportMetric, AiReportRequest, AiReportResponse
from app.services.chart_analytics import build_analytics_charts
from app.services.excel_import import sanitize_excel_cell

logger = logging.getLogger(__name__)


def _build_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "get_verified_business_evidence",
                "description": (
                    "Fetch verified PostgreSQL sales, inventory, waste, expense, "
                    "procurement, forecast, and intelligence metrics for the requested period."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"focus": {"type": "string"}},
                    "required": ["focus"],
                },
            },
        }
    ]


async def _run_qwen_tool_analysis(
    question: str,
    evidence: dict[str, Any],
    settings: Settings,
) -> tuple[str | None, bool, str | None]:
    if not settings.is_llm_provider_configured:
        return None, False, None
    assert settings.llm_base_url and settings.llm_model and settings.llm_api_key

    url = _build_chat_completions_url(settings.llm_base_url)
    headers = {"Authorization": f"Bearer {settings.llm_api_key.get_secret_value()}"}
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are BizMind's restaurant business analyst powered by Qwen3. "
                "Use only verified PostgreSQL metrics from the tool output. "
                "Never invent numbers. Explain trends, branch differences, and practical actions."
            ),
        },
        {"role": "user", "content": question},
    ]
    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "temperature": 0,
        "tools": _build_tool_definitions(),
        "messages": messages,
    }
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            msg = data["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []
            if tool_calls:
                messages.append(msg)
                for call in tool_calls:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id", "call_1"),
                            "content": json.dumps(evidence),
                        }
                    )
                followup = await client.post(
                    url,
                    json={"model": settings.llm_model, "temperature": 0, "messages": messages},
                    headers=headers,
                )
                followup.raise_for_status()
                content = followup.json()["choices"][0]["message"]["content"]
            else:
                content = msg.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip(), True, settings.llm_model
    except Exception as exc:
        logger.warning(
            "Qwen3/LLM tool call unavailable (%s); using deterministic report.",
            type(exc).__name__,
        )
    return None, False, None


async def generate_ai_report(
    session: Session,
    settings: Settings,
    restaurant_id: UUID,
    payload: AiReportRequest,
) -> AiReportResponse:
    """Generate an evidence-backed AI report with charts, trends, and recommendations."""
    evidence = _collect_verified_evidence(
        session,
        restaurant_id,
        payload.start_date,
        payload.end_date,
        branch_id=payload.branch_id,
    )
    charts_resp = build_analytics_charts(
        session,
        restaurant_id,
        payload.start_date,
        payload.end_date,
        branch_id=payload.branch_id,
        granularity=payload.granularity,
    )
    det = build_deterministic_copilot_answer(
        session,
        restaurant_id,
        payload.question,
        payload.start_date,
        payload.end_date,
        branch_id=payload.branch_id,
    )

    llm_summary, llm_used, model_name = await _run_qwen_tool_analysis(
        payload.question, evidence, settings
    )
    executive_summary = llm_summary or str(det["answer"])

    fin = evidence["finance"]
    inv = evidence["inventory"]
    currency = evidence["currency"]
    key_metrics = [
        AiReportMetric(label="Revenue", value=f"{currency} {evidence['revenue']}"),
        AiReportMetric(label="Completed orders", value=str(evidence["completed_orders"])),
        AiReportMetric(label="Expenses", value=f"{currency} {fin['total_expenses']}"),
        AiReportMetric(label="Waste cost", value=f"{currency} {fin['waste_cost']}"),
        AiReportMetric(label="Net operating", value=f"{currency} {fin['net_operating_result']}"),
        AiReportMetric(label="Low-stock alerts", value=str(inv["low_stock_count"])),
    ]

    trends = [
        f"{chart.title}: {len(chart.labels)} data point(s) verified."
        for chart in charts_resp.charts
        if chart.labels
    ]
    observations = [
        f"[{sig['severity'].upper()}] {sig['title']}: {sig.get('metric', '')}"
        for sig in evidence["radar_signals"]
    ]
    recommended_actions = [
        f"[{rec['priority'].upper()}] {rec['title']} ({rec['evidence']})"
        for rec in evidence["recommendations"]
    ] or ["All monitored metrics are within healthy thresholds."]

    uncertainty_notes: list[str] = []
    if not llm_used:
        uncertainty_notes.append(
            "Narrative generated deterministically from PostgreSQL metrics "
            "(live Qwen3/Ollama model unavailable)."
        )
    if evidence.get("latest_forecast") is None:
        uncertainty_notes.append(
            "No demand forecast run is available for the selected scope yet."
        )

    return AiReportResponse(
        restaurant_id=restaurant_id,
        branch_id=payload.branch_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        currency=currency,
        question=payload.question,
        executive_summary=executive_summary,
        key_metrics=key_metrics,
        charts=charts_resp.charts,
        identified_trends=trends,
        observations=observations,
        recommended_actions=recommended_actions,
        uncertainty_notes=uncertainty_notes,
        llm_used=llm_used,
        model_name=model_name,
    )


def export_ai_report_xlsx(report: AiReportResponse) -> bytes:
    """Export an AI business report to .xlsx with summary, metrics, charts, and formula safety."""
    wb = Workbook()

    ws_sum = wb.active
    assert ws_sum is not None
    ws_sum.title = "Executive Summary"
    ws_sum.append(["BizMind AI Business Report"])
    ws_sum.append(["Period", f"{report.start_date.isoformat()} to {report.end_date.isoformat()}"])
    ws_sum.append(["Currency", sanitize_excel_cell(report.currency)])
    ws_sum.append(["Question", sanitize_excel_cell(report.question)])
    ws_sum.append(["LLM Model Used", sanitize_excel_cell(report.model_name or "Deterministic")])
    ws_sum.append([])
    ws_sum.append(["Executive Summary"])
    ws_sum.append([sanitize_excel_cell(report.executive_summary)])
    ws_sum.append([])
    ws_sum.append(["Metric", "Value"])
    for m in report.key_metrics:
        ws_sum.append([sanitize_excel_cell(m.label), sanitize_excel_cell(m.value)])

    ws_rec = wb.create_sheet("Insights & Actions")
    ws_rec.append(["Type", "Detail"])
    for obs in report.observations:
        ws_rec.append(["Observation", sanitize_excel_cell(obs)])
    for rec in report.recommended_actions:
        ws_rec.append(["Recommendation", sanitize_excel_cell(rec)])
    for note in report.uncertainty_notes:
        ws_rec.append(["Uncertainty", sanitize_excel_cell(note)])

    ws_charts = wb.create_sheet("Chart Data")
    ws_charts.append(["Chart", "Label", "Series", "Value"])
    for chart in report.charts:
        for ds in chart.datasets:
            for label, val in zip(chart.labels, ds.data, strict=False):
                ws_charts.append(
                    [
                        sanitize_excel_cell(chart.title),
                        sanitize_excel_cell(label),
                        sanitize_excel_cell(ds.label),
                        val,
                    ]
                )

    # Embed a native Excel BarChart on Revenue & Operating Summary if present
    summary_chart = next((c for c in report.charts if c.id == "revenue-profit-summary"), None)
    if summary_chart and summary_chart.labels and summary_chart.datasets:
        ws_viz = wb.create_sheet("Charts")
        ws_viz.append(["Metric", summary_chart.datasets[0].label])
        for lbl, val in zip(summary_chart.labels, summary_chart.datasets[0].data, strict=False):
            ws_viz.append([sanitize_excel_cell(lbl), val])
        bar = BarChart()
        bar.title = summary_chart.title
        data_ref = Reference(ws_viz, min_col=2, min_row=1, max_row=1 + len(summary_chart.labels))
        cats_ref = Reference(ws_viz, min_col=1, min_row=2, max_row=1 + len(summary_chart.labels))
        bar.add_data(data_ref, titles_from_data=True)
        bar.set_categories(cats_ref)
        ws_viz.add_chart(bar, "D2")

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
