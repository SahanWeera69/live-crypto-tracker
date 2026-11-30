"""Export helpers for the live market dashboard."""

import csv
import base64
from io import BytesIO, StringIO
from textwrap import fill
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.shared import Inches
from openpyxl.drawing.image import Image as ExcelImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _chart_colors(chart_colors):
    """Accept the compact export color map or the full UI theme."""
    return {
        "buy": chart_colors.get("buy", chart_colors.get("chart_buy_color", "#4DABF7")),
        "sell": chart_colors.get("sell", chart_colors.get("chart_sell_color", "#FF9F43")),
    }


def report_details(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors):
    colors_map = _chart_colors(chart_colors)
    timestamps = [point["Timestamp"] for point in chart_history]
    if timestamps:
        first_timestamp = timestamps[0].strftime("%Y-%m-%d %H:%M:%S")
        last_timestamp = timestamps[-1].strftime("%Y-%m-%d %H:%M:%S")
        recorded_range = f"{first_timestamp} to {last_timestamp} ({time_zone})"
    else:
        recorded_range = "No chart timestamps available"
    return [
        ("Market pair", f"{asset}/{quote_asset}"),
        ("Data source", "Binance live order book"),
        ("Buy series", "Ask price (price to buy the base asset)"),
        ("Sell series", "Bid price (price to sell the base asset)"),
        ("Chart x-axis", f"Recorded timestamp in {time_zone}"),
        ("Chart y-axis", f"Price in {quote_asset}"),
        ("Chart points", str(len(chart_history))),
        ("Rating records", str(len(history))),
        ("Recorded range", recorded_range),
        ("Sampling interval", f"Every {refresh_seconds} second(s)"),
        ("Buy line color", colors_map["buy"]),
        ("Sell line color", colors_map["sell"]),
    ]


def _chart_png(chart_history, asset, quote_asset, chart_colors):
    chart_colors = _chart_colors(chart_colors)
    figure, axis = plt.subplots(figsize=(11, 4.8), dpi=180)
    if chart_history:
        timestamps = [point["Timestamp"] for point in chart_history]
        axis.plot(timestamps, [point["Buy"] for point in chart_history], label="Buy", color=chart_colors["buy"])
        axis.plot(timestamps, [point["Sell"] for point in chart_history], label="Sell", color=chart_colors["sell"])
    else:
        axis.text(0.5, 0.5, "No chart data available", ha="center", va="center", transform=axis.transAxes)
    axis.set_title(f"{asset}/{quote_asset} Live Rates")
    axis.set_ylabel(f"Price ({quote_asset})")
    axis.grid(alpha=0.22)
    axis.legend()
    figure.autofmt_xdate()
    figure.tight_layout()
    output = BytesIO()
    figure.savefig(output, format="png", bbox_inches="tight")
    plt.close(figure)
    return output.getvalue()


def _report_png(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors):
    colors_map = _chart_colors(chart_colors)
    figure = plt.figure(figsize=(12, 9.4), dpi=160)
    grid = figure.add_gridspec(3, 1, height_ratios=[0.9, 3.4, 2.4])
    details_axis = figure.add_subplot(grid[0])
    chart_axis = figure.add_subplot(grid[1])
    table_axis = figure.add_subplot(grid[2])
    details_axis.axis("off")
    table_axis.axis("off")

    details = report_details(
        history, chart_history, asset, quote_asset, time_zone, refresh_seconds, colors_map
    )
    details_text = "   |   ".join(f"{label}: {value}" for label, value in details)
    figure.suptitle(f"{asset}/{quote_asset} Market Report", fontsize=15, fontweight="bold", y=0.99)
    details_axis.text(
        0.01,
        0.95,
        fill(details_text, width=150),
        ha="left",
        va="top",
        fontsize=7,
        transform=details_axis.transAxes,
    )
    if chart_history:
        timestamps = [point["Timestamp"] for point in chart_history]
        chart_axis.plot(timestamps, [point["Buy"] for point in chart_history], label="Buy", color=colors_map["buy"])
        chart_axis.plot(timestamps, [point["Sell"] for point in chart_history], label="Sell", color=colors_map["sell"])
    else:
        chart_axis.text(0.5, 0.5, "No chart data available", ha="center", va="center", transform=chart_axis.transAxes)
    chart_axis.set_title("Live Rates")
    chart_axis.set_ylabel(f"Price ({quote_asset})")
    chart_axis.grid(alpha=0.22)
    chart_axis.legend()
    figure.autofmt_xdate()

    recent_history = list(reversed(history[-20:]))
    table_data = [["Date", "Time", "Buy", "Sell"]]
    table_data.extend([[row["Date"], row["Time"], row["Buy"], row["Sell"]] for row in recent_history])
    table = table_axis.table(cellText=table_data, loc="center", cellLoc="left")
    table.auto_set_font_size(False)
    table.set_fontsize(7)
    table.scale(1, 1.15)
    for (row_index, _), cell in table.get_celld().items():
        if row_index == 0:
            cell.set_facecolor("#17324D")
            cell.get_text().set_color("white")
            cell.get_text().set_weight("bold")
        elif row_index % 2 == 0:
            cell.set_facecolor("#F2F6F9")
    figure.tight_layout(rect=(0, 0, 1, 0.97))
    output = BytesIO()
    figure.savefig(output, format="png", bbox_inches="tight")
    plt.close(figure)
    return output.getvalue()


def _add_docx_table(document, history):
    table = document.add_table(rows=1, cols=4)
    table.style = "Light Shading Accent 1"
    for cell, label in zip(table.rows[0].cells, ["Date", "Time", "Buy", "Sell"]):
        cell.text = label
    for row in reversed(history):
        cells = table.add_row().cells
        for cell, key in zip(cells, ["Date", "Time", "Buy", "Sell"]):
            cell.text = str(row[key])


def _report_text_rows(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary):
    rows = [["Market Report", f"{asset}/{quote_asset}"]]
    rows.extend(report_details(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors))
    if ai_summary:
        rows.append(("AI summary", ai_summary))
    return rows


def csv_bytes(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary=""):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerows(
        _report_text_rows(
            history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary
        )
    )
    chart_data_uri = "data:image/png;base64," + base64.b64encode(
        _chart_png(chart_history, asset, quote_asset, chart_colors)
    ).decode("ascii")
    writer.writerow(["Chart image (PNG data URI)", chart_data_uri])
    writer.writerow([])
    writer.writerow(["Recorded Ratings"])
    writer.writerow(["Date", "Time", "Buy", "Sell"])
    writer.writerows([[row["Date"], row["Time"], row["Buy"], row["Sell"]] for row in reversed(history)])
    return output.getvalue().encode("utf-8")


def xlsx_bytes(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary=""):
    output = BytesIO()
    details = _report_text_rows(
        history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary
    )
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(details, columns=["Report detail", "Value"]).to_excel(
            writer, index=False, sheet_name="Market Report", startrow=0
        )
        table_start_row = max(18, len(details) + 3)
        worksheet = writer.book["Market Report"]
        worksheet.cell(row=table_start_row + 1, column=1, value="Recorded Ratings")
        ratings_start_row = table_start_row + 1
        pd.DataFrame(reversed(history), columns=["Date", "Time", "Buy", "Sell"]).to_excel(
            writer, index=False, sheet_name="Market Report", startrow=ratings_start_row
        )
        header_row = ratings_start_row + 1
        worksheet.freeze_panes = f"A{header_row + 1}"
        worksheet.auto_filter.ref = f"A{header_row}:D{header_row + len(history)}"
        worksheet.column_dimensions["A"].width = 28
        worksheet.column_dimensions["B"].width = 70
        for column in ("C", "D"):
            worksheet.column_dimensions[column].width = 24
        chart_image = ExcelImage(BytesIO(_chart_png(chart_history, asset, quote_asset, chart_colors)))
        chart_image.width = 660
        chart_image.height = 288
        worksheet.add_image(chart_image, "D2")
    return output.getvalue()


def docx_bytes(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary=""):
    document = Document()
    title = document.add_heading(f"{asset}/{quote_asset} Market Report", level=0)
    title.alignment = 1
    document.add_heading("Chart Details", level=1)
    for label, value in report_details(
        history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors
    ):
        document.add_paragraph(f"{label}: {value}")
    document.add_picture(BytesIO(_chart_png(chart_history, asset, quote_asset, chart_colors)), width=Inches(6.5))
    if ai_summary:
        document.add_heading("AI Summary", level=1)
        document.add_paragraph(ai_summary)
    document.add_heading("Recorded Ratings", level=1)
    _add_docx_table(document, history)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def png_bytes(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors):
    return _report_png(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors)


def pdf_bytes(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, ai_summary=""):
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(letter),
        rightMargin=0.45 * inch,
        leftMargin=0.45 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
    )
    styles = getSampleStyleSheet()
    story = [Paragraph(f"{asset}/{quote_asset} Market Report", styles["Title"])]
    story.append(Paragraph("Chart Details", styles["Heading2"]))
    for label, value in report_details(
        history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors
    ):
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(value)}", styles["Normal"]))
    story.append(Spacer(1, 10))
    chart_image = Image(BytesIO(_chart_png(chart_history, asset, quote_asset, chart_colors)))
    chart_image.drawHeight = 2.8 * inch
    chart_image.drawWidth = 9.5 * inch
    story.extend([chart_image, Spacer(1, 10)])
    if ai_summary:
        story.extend(
            [
                Paragraph("AI Summary", styles["Heading2"]),
                Paragraph(escape(ai_summary).replace("\n", "<br/>"), styles["Normal"]),
                Spacer(1, 8),
            ]
        )
    story.append(Paragraph("Recorded Ratings", styles["Heading2"]))
    table_data = [["Date", "Time", f"Buy ({quote_asset})", f"Sell ({quote_asset})"]]
    table_data.extend(
        [row["Date"], row["Time"], row["Buy"], row["Sell"]] for row in reversed(history)
    )
    table = Table(table_data, repeatRows=1, colWidths=[1.7 * inch, 1.5 * inch, 2.1 * inch, 2.1 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D7E0E8")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F9")]),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(table)
    document.build(story)
    return output.getvalue()
