"""
Attendance report PDF generation using ReportLab Platypus.
Produces a structured, print-ready document with College & Hostel headers,
Overall / Year-wise / Department-wise summaries, and grouped
Department -> Academic Year -> Student tables with repeated column headers
and Page X of Y footers supporting 1,000+ students cleanly.
"""
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.attendance.window import get_now


class _NumberedCanvas(rl_canvas.Canvas):
    """Stores page states cleanly to render 'Page X of Y' without multi-pass builds."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages: int):
        self.saveState()
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(1.2 * cm, 1.15 * cm, self._pagesize[0] - 1.2 * cm, 1.15 * cm)
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#475569"))
        self.drawString(1.2 * cm, 0.75 * cm, "RRASE College of Engineering — Hostel Attendance Management System")
        self.drawRightString(self._pagesize[0] - 1.2 * cm, 0.75 * cm, f"Page {self._pageNumber} of {total_pages}")
        self.restoreState()


def _filter_caption(report: dict) -> str:
    filters = report.get("filters") or {}
    parts = []
    if filters.get("department_name"):
        parts.append(f"Department: {escape(str(filters['department_name']))}")
    if filters.get("year_label"):
        parts.append(f"Year: {escape(str(filters['year_label']))}")
    if filters.get("search"):
        parts.append(f"Search: \"{escape(str(filters['search']))}\"")
    return " | ".join(parts) if parts else "All Departments & Academic Years"


def _summary_table_style() -> TableStyle:
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ])


def _student_table_style(include_percentage: bool) -> TableStyle:
    # Columns: #, Register No, Student Name, Academic Year, Department, Room, Present, Absent, Applicable [, %]
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (6, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]
    if include_percentage:
        cmds.append(("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold"))
    return TableStyle(cmds)


def _student_table(rows: list, include_percentage: bool, cell_style: ParagraphStyle) -> Table:
    if include_percentage:
        header = ["#", "Register No", "Student Name", "Academic Year", "Department", "Room",
                  "Present", "Absent", "Applicable", "%"]
        col_widths = [1.1 * cm, 3.4 * cm, 5.4 * cm, 2.5 * cm, 4.3 * cm, 1.8 * cm, 2.0 * cm, 2.0 * cm, 2.3 * cm, 2.0 * cm]
    else:
        header = ["#", "Register No", "Student Name", "Academic Year", "Department", "Room",
                  "Present", "Absent", "Applicable"]
        col_widths = [1.1 * cm, 3.6 * cm, 6.0 * cm, 2.7 * cm, 4.8 * cm, 2.0 * cm, 2.1 * cm, 2.1 * cm, 2.4 * cm]

    data = [header]
    for idx, r in enumerate(rows, start=1):
        row = [
            r.get("serial_no", idx),
            Paragraph(escape(str(r.get("register_number") or "-")), cell_style),
            Paragraph(escape(str(r.get("name") or "-")), cell_style),
            Paragraph(escape(str(r.get("year") or "-")), cell_style),
            Paragraph(escape(str(r.get("department") or "-")), cell_style),
            Paragraph(escape(str(r.get("room") or "-")), cell_style),
            r.get("present_days", 0),
            r.get("absent_days", 0),
            r.get("applicable_days", 0),
        ]
        if include_percentage:
            row.append(f"{r.get('percentage', 0.0)}%")
        data.append(row)

    table = Table(data, colWidths=col_widths, hAlign="LEFT", repeatRows=1)
    table.setStyle(_student_table_style(include_percentage))
    return table


def generate_attendance_pdf(output_path: str, hostel_name: str, report: dict,
                             attendance_window: str = "19:00 - 21:00"):
    doc = SimpleDocTemplate(
        output_path,
        pagesize=landscape(A4),
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.45 * cm,
    )
    styles = getSampleStyleSheet()
    college_style = ParagraphStyle(
        "CollegeHeader", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=14,
        leading=17, textColor=colors.HexColor("#0F172A"), alignment=0, spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11,
        leading=14, textColor=colors.HexColor("#1E3A5F"), spaceBefore=0, spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "MetaInfo", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5,
        leading=11, textColor=colors.HexColor("#334155"), spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "Section", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10.5,
        leading=13, textColor=colors.HexColor("#0F172A"), spaceBefore=10, spaceAfter=4, keepWithNext=True,
    )
    dept_banner_style = ParagraphStyle(
        "DeptBanner", parent=styles["Heading3"], fontName="Helvetica-Bold", fontSize=10,
        leading=13, textColor=colors.white, backColor=colors.HexColor("#0F172A"),
        borderPadding=(5, 7, 5, 7), spaceBefore=12, spaceAfter=4, keepWithNext=True,
    )
    year_banner_style = ParagraphStyle(
        "YearBanner", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9,
        leading=12, textColor=colors.HexColor("#1E3A5F"), backColor=colors.HexColor("#E2E8F0"),
        borderPadding=(4, 6, 4, 6), spaceBefore=6, spaceAfter=3, keepWithNext=True,
    )
    cell_style = ParagraphStyle(
        "CellText", parent=styles["Normal"], fontName="Helvetica", fontSize=8,
        leading=10, textColor=colors.HexColor("#0F172A"),
    )

    period = report.get("period") or {}
    story = []
    story.append(Paragraph("RRASE COLLEGE OF ENGINEERING", college_style))
    story.append(Paragraph(f"{escape(hostel_name.upper())} — HOSTEL ATTENDANCE REPORT", subtitle_style))
    story.append(Paragraph(
        f"<b>Period:</b> {escape(str(period.get('start', '')))} to {escape(str(period.get('end', '')))} &nbsp;|&nbsp; "
        f"<b>Window:</b> {escape(attendance_window)} &nbsp;|&nbsp; "
        f"<b>Scope:</b> {_filter_caption(report)} &nbsp;|&nbsp; "
        f"<b>Generated:</b> {escape(get_now().strftime('%Y-%m-%d %H:%M %Z'))}",
        meta_style,
    ))
    story.append(Spacer(1, 6))

    # --- 1. Overall summary ---
    story.append(Paragraph("Overall Summary", section_style))
    overall = report["overall"]
    overall_table = Table(
        [["Total Students", "Present-Days", "Absent-Days", "Applicable Days", "Percentage"],
         [overall["total_students"], overall["present_days"], overall["absent_days"],
          overall["applicable_days"], f"{overall['percentage']}%"]],
        colWidths=[4.5 * cm, 4.5 * cm, 4.5 * cm, 4.5 * cm, 4.5 * cm],
        hAlign="LEFT",
    )
    overall_table.setStyle(_summary_table_style())
    story.append(overall_table)

    # --- 2. Year-wise summary ---
    if report.get("year_wise"):
        story.append(Paragraph("Year-wise Summary", section_style))
        rows = [["Academic Year", "Students", "Present-Days", "Absent-Days", "Applicable Days", "Percentage"]]
        for y in report["year_wise"]:
            rows.append([
                Paragraph(escape(str(y["year"])), cell_style),
                y["total_students"], y["present_days"], y["absent_days"],
                y.get("applicable_days", 0), f"{y['percentage']}%",
            ])
        t = Table(rows, colWidths=[6.3 * cm, 3.0 * cm, 3.2 * cm, 3.2 * cm, 3.6 * cm, 3.2 * cm], hAlign="LEFT", repeatRows=1)
        t.setStyle(_summary_table_style())
        story.append(t)

    # --- 3. Department-wise summary ---
    if report.get("department_wise"):
        story.append(Paragraph("Department-wise Summary", section_style))
        rows = [["Department", "Students", "Present-Days", "Absent-Days", "Applicable Days", "Percentage"]]
        for d in report["department_wise"]:
            rows.append([
                Paragraph(escape(str(d["department"])), cell_style),
                d["total_students"], d["present_days"], d["absent_days"],
                d.get("applicable_days", 0), f"{d['percentage']}%",
            ])
        t = Table(rows, colWidths=[7.5 * cm, 3.0 * cm, 3.0 * cm, 3.0 * cm, 3.5 * cm, 3.0 * cm], hAlign="LEFT", repeatRows=1)
        t.setStyle(_summary_table_style())
        story.append(t)

    # --- Optional Present / Absent (single-day reports only) ---
    if "present_list" in report:
        if report["present_list"]:
            story.append(Paragraph(f"Single-Day Present List ({len(report['present_list'])})", section_style))
            story.append(_student_table(report["present_list"], include_percentage=False, cell_style=cell_style))
        if report["absent_list"]:
            story.append(Paragraph(f"Single-Day Absent List ({len(report['absent_list'])})", section_style))
            story.append(_student_table(report["absent_list"], include_percentage=False, cell_style=cell_style))

    # --- 4. Hierarchical Department -> Academic Year -> Student Tables ---
    story.append(Paragraph("Department-wise &amp; Year-wise Student Attendance Percentage", section_style))
    grouped = report.get("grouped_students") or []
    if not grouped:
        story.append(Paragraph("No active students match the selected report period and filters.", meta_style))
    else:
        for dept_group in grouped:
            ds = dept_group["summary"]
            story.append(Paragraph(
                f"Department: {escape(str(dept_group['department']))} &nbsp;|&nbsp; "
                f"Students: {ds['total_students']} &nbsp;|&nbsp; "
                f"Present-Days: {ds['present_days']} &nbsp;|&nbsp; "
                f"Absent-Days: {ds['absent_days']} &nbsp;|&nbsp; "
                f"Attendance: {ds['percentage']}%",
                dept_banner_style,
            ))
            for year_group in dept_group.get("years") or []:
                ys = year_group["summary"]
                story.append(Paragraph(
                    f"{escape(str(year_group['year']))} ({ys['total_students']} students) &mdash; "
                    f"Present-Days: {ys['present_days']} &nbsp;|&nbsp; "
                    f"Absent-Days: {ys['absent_days']} &nbsp;|&nbsp; "
                    f"Attendance: {ys['percentage']}%",
                    year_banner_style,
                ))
                story.append(_student_table(year_group["students"], include_percentage=True, cell_style=cell_style))

    doc.build(story, canvasmaker=_NumberedCanvas)
    return output_path
