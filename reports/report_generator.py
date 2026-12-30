"""
Report Generation Module:
- Exports comparison DataFrames to CSV (Pandas).
- Generates clean, academic & business-style PDF reports (ReportLab)
  including a vector bar chart, requirements summary, comparison table,
  recommendation, pricing sources, and assumptions/exclusions.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Dict, List, Optional

import pandas as pd
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

NAVY = colors.HexColor("#0F172A")
BLUE = colors.HexColor("#2563EB")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")
PROVIDER_HEX = {
    "AWS": colors.HexColor("#EA580C"),
    "Azure": colors.HexColor("#0284C7"),
    "GCP": colors.HexColor("#16A34A"),
}


def generate_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a Pandas DataFrame to UTF-8 CSV bytes for download."""
    if df is None or df.empty:
        return b""
    return df.to_csv(index=False).encode("utf-8")


def _build_bar_chart_drawing(
    labels: List[str],
    values: List[float],
    providers: List[str],
    currency_symbol: str,
) -> Drawing:
    """Draw a clean vector bar chart natively inside the PDF using ReportLab."""
    drawing = Drawing(16.5 * cm, 6.2 * cm)
    if not values:
        return drawing

    chart = VerticalBarChart()
    chart.x = 1.6 * cm
    chart.y = 1.2 * cm
    chart.width = 13.8 * cm
    chart.height = 4.0 * cm
    chart.data = [values]
    chart.strokeColor = BORDER
    chart.valueAxis.valueMin = 0
    max_val = max(values) if max(values) > 0 else 10
    chart.valueAxis.valueMax = round(max_val * 1.22, 2)
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labels.fillColor = SLATE
    chart.valueAxis.strokeColor = BORDER
    chart.valueAxis.gridStrokeColor = LIGHT_BG
    chart.valueAxis.visibleGrid = True

    short_labels = [lbl[:18] + ("…" if len(lbl) > 18 else "") for lbl in labels]
    chart.categoryAxis.categoryNames = short_labels
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.fillColor = NAVY
    chart.categoryAxis.labels.angle = 15
    chart.categoryAxis.labels.dy = -6

    chart.bars[0].fillColor = BLUE
    for idx, prov in enumerate(providers):
        chart.bars[(0, idx)].fillColor = PROVIDER_HEX.get(prov, BLUE)

    drawing.add(
        String(
            1.6 * cm,
            5.55 * cm,
            f"Estimated Monthly Cost Comparison ({currency_symbol})",
            fontName="Helvetica-Bold",
            fontSize=9,
            fillColor=NAVY,
        )
    )
    drawing.add(chart)
    return drawing


def generate_pdf_report(
    *,
    title: str,
    category: str,
    requirements: Dict[str, str],
    comparison_df: pd.DataFrame,
    recommendation_text: str,
    sources: List[str],
    assumptions: List[str],
    currency: str = "USD",
    usd_to_inr: float = 1.0,
) -> bytes:
    """Build a polished PDF report and return raw bytes ready for st.download_button."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.8 * cm,
        leftMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=title,
    )

    styles = getSampleStyleSheet()
    h1_style = ParagraphStyle(
        "DocTitle", parent=styles["Heading1"], fontSize=18, textColor=NAVY, spaceAfter=4
    )
    subtitle_style = ParagraphStyle(
        "Sub", parent=styles["Normal"], fontSize=9.5, textColor=SLATE, spaceAfter=10
    )
    h2_style = ParagraphStyle(
        "SecHeading", parent=styles["Heading2"], fontSize=12, textColor=BLUE, spaceBefore=12, spaceAfter=5
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=9, textColor=NAVY, leading=13, spaceAfter=4
    )
    small_style = ParagraphStyle(
        "Small", parent=styles["Normal"], fontSize=7.5, textColor=SLATE, leading=10
    )

    sym = "₹" if currency == "INR" else "$"
    rate = usd_to_inr if currency == "INR" else 1.0
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    story = []

    # Header
    story.append(Paragraph("MULTI-CLOUD SERVICE COMPARISON PLATFORM", h1_style))
    story.append(
        Paragraph(
            f"<b>Category:</b> {category} &nbsp;|&nbsp; <b>Generated:</b> {generated_at} "
            f"&nbsp;|&nbsp; <b>Currency:</b> {currency}",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=BLUE, spaceAfter=10))

    # Requirements summary table
    story.append(Paragraph("1. Selected User Requirements", h2_style))
    req_rows = [[Paragraph(f"<b>{k}</b>", body_style), Paragraph(str(v), body_style)] for k, v in requirements.items()]
    if req_rows:
        req_table = Table(req_rows, colWidths=[5.5 * cm, 11.7 * cm])
        req_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(req_table)

    # Recommendation highlight
    story.append(Paragraph("2. Recommendation Summary", h2_style))
    clean_rec = recommendation_text.replace("**", "")
    rec_box = Table([[Paragraph(clean_rec, body_style)]], colWidths=[17.2 * cm])
    rec_box.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EFF6FF")),
            ("LINEBEFORE", (0, 0), (0, -1), 3, BLUE),
            ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFDBFE")),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(rec_box)

    # Comparison Table
    story.append(Paragraph("3. Cloud Service Comparison Table", h2_style))
    if comparison_df is not None and not comparison_df.empty:
        top_df = comparison_df.head(12).copy()
        header = ["Provider", "Service / SKU", "Region", "Config", f"Est. Monthly ({currency})", "Data Status"]
        table_data = [header]
        chart_labels, chart_vals, chart_provs = [], [], []

        for _, row in top_df.iterrows():
            prov = str(row.get("provider", ""))
            sku = str(row.get("sku_or_instance", ""))
            svc = str(row.get("service_name", ""))
            region = str(row.get("region_code", ""))
            if category in ("Compute", "Database"):
                cfg = f"{int(row.get('vcpu', 0))} vCPU / {row.get('ram_gb', 0):g} GB\n{row.get('os_or_engine', '')}"
            else:
                cfg = f"{row.get('storage_class', '')}\n{row.get('availability_mode', '')}"

            est_usd = float(row.get("monthly_total_usd", row.get("monthly_total_cost", 0)) or 0)
            est_disp = est_usd * rate
            status = str(row.get("data_status", "Sample Reference"))

            table_data.append([
                prov,
                Paragraph(f"<b>{svc}</b><br/>{sku}", small_style),
                region,
                cfg,
                f"{sym}{est_disp:,.2f}",
                status,
            ])

            if len(chart_vals) < 8:
                chart_labels.append(f"{prov} {sku}")
                chart_vals.append(round(est_disp, 2))
                chart_provs.append(prov)

        comp_table = Table(
            table_data,
            colWidths=[1.8 * cm, 4.6 * cm, 2.7 * cm, 3.0 * cm, 2.6 * cm, 2.5 * cm],
            repeatRows=1,
        )
        comp_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.5),
                ("FONTSIZE", (0, 1), (-1, -1), 7.5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (4, 1), (4, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(comp_table)
        story.append(Spacer(1, 10))

        # Vector Chart
        story.append(Paragraph("4. Cost Comparison Chart", h2_style))
        story.append(_build_bar_chart_drawing(chart_labels, chart_vals, chart_provs, sym))
    else:
        story.append(Paragraph("No comparison records matched the selected filters.", body_style))

    # Sources & Assumptions
    story.append(Paragraph("5. Pricing Sources", h2_style))
    for src in (sources or ["See Pricing Information page in application"]):
        story.append(Paragraph(f"• {src}", small_style))

    story.append(Paragraph("6. Pricing Assumptions & Exclusions", h2_style))
    for a in assumptions:
        story.append(Paragraph(f"• {a}", small_style))

    story.append(Spacer(1, 14))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=6))
    story.append(
        Paragraph(
            "Generated by Multi-Cloud Service Comparison Platform (B.Tech Cloud Technologies Project). "
            "Estimates are for educational and planning purposes; always confirm final billing with the official cloud provider calculator.",
            small_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()
