"""
CSV and formatted multi-sheet Excel export for attendance reports.
Consumes the single backend `build_report()` payload so Web, PDF, Excel,
and CSV outputs are guaranteed 100% mathematically identical.
"""
import csv
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

from app.attendance.window import get_now

_INVALID_SHEET_CHARS_RE = re.compile(r"[:\\/?*\[\]]+")

_NAVY_FILL = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
_SECTION_FILL = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
_YEAR_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
_ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="0F172A")
_SUBTITLE_FONT = Font(name="Calibri", size=10, italic=False, color="334155")
_SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="0F172A")
_HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_BODY_FONT = Font(name="Calibri", size=10, color="0F172A")
_BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
_THIN_SIDE = Side(style="thin", color="CBD5E1")
_CELL_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)


def _unique_sheet_name(raw_name: str, used_names: set) -> str:
    cleaned = _INVALID_SHEET_CHARS_RE.sub(" ", (raw_name or "Unassigned").strip()).strip()
    if not cleaned:
        cleaned = "Unassigned"
    candidate = cleaned[:31]
    idx = 2
    while candidate.lower() in used_names:
        suffix = f" ({idx})"
        candidate = f"{cleaned[: 31 - len(suffix)]}{suffix}"
        idx += 1
    used_names.add(candidate.lower())
    return candidate


def _style_header_row(ws, row_idx: int, col_count: int):
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = _NAVY_FILL
        cell.font = _HEADER_FONT
        cell.border = _CELL_BORDER
        cell.alignment = Alignment(horizontal="center" if c in (1, 7, 8, 9, 10) else "left", vertical="center")
    ws.row_dimensions[row_idx].height = 22


def _write_student_row(ws, row_idx: int, serial_no: int, r: dict, include_percentage: bool = True, zebra: bool = False):
    values = [
        serial_no,
        str(r.get("register_number") or ""),
        r.get("name") or "",
        r.get("year") or "-",
        r.get("department") or "-",
        r.get("room") or "-",
        int(r.get("present_days", 0)),
        int(r.get("absent_days", 0)),
        int(r.get("applicable_days", 0)),
    ]
    if include_percentage:
        values.append(float(r.get("percentage", 0.0)))

    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=val)
        cell.font = _BODY_FONT
        cell.border = _CELL_BORDER
        if zebra:
            cell.fill = _ZEBRA_FILL
        if col_idx == 2:
            # Explicit text format prevents Excel scientific notation on numeric register numbers.
            cell.number_format = "@"
            cell.alignment = Alignment(horizontal="left", vertical="center")
        elif col_idx in (1, 7, 8, 9):
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif include_percentage and col_idx == 10:
            cell.number_format = '0.0"%"'
            cell.alignment = Alignment(horizontal="right", vertical="center")
        else:
            cell.alignment = Alignment(horizontal="left", vertical="center")


def _autosize_columns(ws, min_widths: dict = None, max_width: int = 38):
    min_widths = min_widths or {}
    col_widths: dict = {}
    for row in ws.iter_rows():
        # Skip full-width title/banner merged cells when sizing columns.
        if len(row) > 1 and any(cell.coordinate in ws.merged_cells for cell in row[:2]):
            continue
        for cell in row:
            val_str = str(cell.value) if cell.value is not None else ""
            if cell.number_format == '0.0"%"':
                val_str = f"{val_str}%"
            width = min(max(len(val_str) + 3, min_widths.get(cell.column, 10)), max_width)
            if width > col_widths.get(cell.column, 0):
                col_widths[cell.column] = width

    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width


def _filter_caption(report: dict) -> str:
    filters = report.get("filters") or {}
    parts = []
    if filters.get("department_name"):
        parts.append(f"Department: {filters['department_name']}")
    if filters.get("year_label"):
        parts.append(f"Academic Year: {filters['year_label']}")
    if filters.get("search"):
        parts.append(f"Search: \"{filters['search']}\"")
    return " | ".join(parts) if parts else "Filters: All Departments, All Academic Years"


def generate_attendance_csv(report: dict) -> bytes:
    """Clean machine-readable CSV ordered Department (A-Z) -> Year (1st..4th) -> Name (A-Z)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    headers = [
        "serial_no",
        "register_number",
        "name",
        "year",
        "department",
        "room",
        "present_days",
        "absent_days",
        "applicable_days",
        "percentage",
    ]
    writer.writerow(headers)
    for idx, r in enumerate(report.get("students") or [], start=1):
        writer.writerow([
            idx,
            r.get("register_number") or "",
            r.get("name") or "",
            r.get("year") or "",
            r.get("department") or "",
            r.get("room") or "",
            r.get("present_days", 0),
            r.get("absent_days", 0),
            r.get("applicable_days", 0),
            r.get("percentage", 0.0),
        ])
    return buf.getvalue().encode("utf-8")


def generate_attendance_excel(report: dict) -> bytes:
    wb = Workbook()
    used_names: set = set()
    period = report.get("period") or {}
    hostel_name = report.get("hostel_name") or "Hostel"
    generated_str = get_now().strftime("%Y-%m-%d %H:%M %Z")
    filter_text = _filter_caption(report)

    # --- 1. Summary Sheet (required by existing tests + high-level overview) ---
    ws_sum = wb.active
    ws_sum.title = _unique_sheet_name("Summary", used_names)
    ws_sum.cell(row=1, column=1, value=f"RRASE COLLEGE OF ENGINEERING — {hostel_name.upper()}").font = _TITLE_FONT
    ws_sum.cell(
        row=2,
        column=1,
        value=f"Attendance Report | Period: {period.get('start', '')} to {period.get('end', '')} | Generated: {generated_str}",
    ).font = _SUBTITLE_FONT
    ws_sum.cell(row=3, column=1, value=filter_text).font = _SUBTITLE_FONT

    overall = report.get("overall") or {}
    sum_headers = ["total_students", "present_days", "absent_days", "applicable_days", "percentage"]
    for col_idx, h in enumerate(sum_headers, start=1):
        ws_sum.cell(row=5, column=col_idx, value=h)
    _style_header_row(ws_sum, 5, len(sum_headers))

    overall_vals = [
        int(overall.get("total_students", 0)),
        int(overall.get("present_days", 0)),
        int(overall.get("absent_days", 0)),
        int(overall.get("applicable_days", 0)),
        float(overall.get("percentage", 0.0)),
    ]
    for col_idx, val in enumerate(overall_vals, start=1):
        c = ws_sum.cell(row=6, column=col_idx, value=val)
        c.font = _BOLD_FONT
        c.border = _CELL_BORDER
        if col_idx == 5:
            c.number_format = '0.0"%"'
    _autosize_columns(ws_sum, {1: 16, 2: 14, 3: 14, 4: 16, 5: 14})

    # --- 2. Optional Present / Absent single-day sheets ---
    if "present_list" in report:
        for label, key in (("Present", "present_list"), ("Absent", "absent_list")):
            ws_day = wb.create_sheet(title=_unique_sheet_name(label, used_names))
            cols = ["#", "Register Number", "Name", "Year", "Department", "Room", "Present Days", "Absent Days", "Applicable Days"]
            for c_idx, h in enumerate(cols, start=1):
                ws_day.cell(row=1, column=c_idx, value=h)
            _style_header_row(ws_day, 1, len(cols))
            for r_i, row_data in enumerate(report.get(key) or [], start=1):
                _write_student_row(ws_day, r_i + 1, r_i, row_data, include_percentage=False, zebra=(r_i % 2 == 0))
            ws_day.freeze_panes = "A2"
            _autosize_columns(ws_day, {1: 6, 2: 18, 3: 24, 4: 13, 5: 20, 6: 11})

    # --- 3. Year-wise Summary Sheet ---
    if report.get("year_wise"):
        ws_y = wb.create_sheet(title=_unique_sheet_name("Year-wise", used_names))
        headers = ["Year", "Total Students", "Present Days", "Absent Days", "Applicable Days", "Percentage"]
        for c_idx, h in enumerate(headers, start=1):
            ws_y.cell(row=1, column=c_idx, value=h)
        _style_header_row(ws_y, 1, len(headers))
        for idx, y in enumerate(report["year_wise"], start=2):
            vals = [y["year"], y["total_students"], y["present_days"], y["absent_days"], y["applicable_days"], float(y["percentage"])]
            for c_idx, val in enumerate(vals, start=1):
                cell = ws_y.cell(row=idx, column=c_idx, value=val)
                cell.font = _BODY_FONT
                cell.border = _CELL_BORDER
                if idx % 2 == 1:
                    cell.fill = _ZEBRA_FILL
                if c_idx == 6:
                    cell.number_format = '0.0"%"'
        ws_y.freeze_panes = "A2"
        _autosize_columns(ws_y, {1: 18, 2: 15, 3: 14, 4: 14, 5: 16, 6: 13})

    # --- 4. Department-wise Summary Sheet ---
    if report.get("department_wise"):
        ws_d = wb.create_sheet(title=_unique_sheet_name("Department-wise", used_names))
        headers = ["Department", "Total Students", "Present Days", "Absent Days", "Applicable Days", "Percentage"]
        for c_idx, h in enumerate(headers, start=1):
            ws_d.cell(row=1, column=c_idx, value=h)
        _style_header_row(ws_d, 1, len(headers))
        for idx, d in enumerate(report["department_wise"], start=2):
            vals = [d["department"], d["total_students"], d["present_days"], d["absent_days"], d["applicable_days"], float(d["percentage"])]
            for c_idx, val in enumerate(vals, start=1):
                cell = ws_d.cell(row=idx, column=c_idx, value=val)
                cell.font = _BODY_FONT
                cell.border = _CELL_BORDER
                if idx % 2 == 1:
                    cell.fill = _ZEBRA_FILL
                if c_idx == 6:
                    cell.number_format = '0.0"%"'
        ws_d.freeze_panes = "A2"
        _autosize_columns(ws_d, {1: 24, 2: 15, 3: 14, 4: 14, 5: 16, 6: 13})

    # --- 5. Student-wise Percentage (All filtered students in Dept -> Year -> Name order) ---
    ws_all = wb.create_sheet(title=_unique_sheet_name("Student-wise Percentage", used_names))
    stu_headers = [
        "#", "Register Number", "Student Name", "Academic Year", "Department",
        "Room", "Present Days", "Absent Days", "Applicable Days", "Percentage",
    ]
    for c_idx, h in enumerate(stu_headers, start=1):
        ws_all.cell(row=1, column=c_idx, value=h)
    _style_header_row(ws_all, 1, len(stu_headers))
    for idx, r in enumerate(report.get("students") or [], start=1):
        _write_student_row(ws_all, idx + 1, idx, r, include_percentage=True, zebra=(idx % 2 == 0))
    ws_all.freeze_panes = "A2"
    _autosize_columns(ws_all, {1: 6, 2: 18, 3: 24, 4: 14, 5: 20, 6: 10, 7: 13, 8: 13, 9: 15, 10: 12})

    # --- 6. One Dedicated Formatted Worksheet Per Department (Year-wise inside) ---
    for dept_group in report.get("grouped_students") or []:
        ws_dept = wb.create_sheet(title=_unique_sheet_name(dept_group["department"], used_names))
        ds = dept_group["summary"]
        ws_dept.merge_cells(start_row=1, start_column=1, end_row=1, end_column=10)
        ws_dept.cell(
            row=1, column=1,
            value=f"RRASE COLLEGE OF ENGINEERING — {hostel_name.upper()} | Department: {dept_group['department']}",
        ).font = _TITLE_FONT
        ws_dept.merge_cells(start_row=2, start_column=1, end_row=2, end_column=10)
        ws_dept.cell(
            row=2, column=1,
            value=(
                f"Period: {period.get('start', '')} to {period.get('end', '')} | "
                f"Students: {ds['total_students']} | Present-Days: {ds['present_days']} | "
                f"Absent-Days: {ds['absent_days']} | Overall: {ds['percentage']}% | {filter_text}"
            ),
        ).font = _SUBTITLE_FONT

        row_cursor = 4
        first_table_header_row = None
        for year_group in dept_group.get("years") or []:
            ys = year_group["summary"]
            ws_dept.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=10)
            y_cell = ws_dept.cell(
                row=row_cursor, column=1,
                value=(
                    f"{year_group['year']}  —  Students: {ys['total_students']}  |  "
                    f"Present-Days: {ys['present_days']}  |  Absent-Days: {ys['absent_days']}  |  "
                    f"Attendance: {ys['percentage']}%"
                ),
            )
            y_cell.font = _SECTION_FONT
            for c_idx in range(1, 11):
                c_fill = ws_dept.cell(row=row_cursor, column=c_idx)
                c_fill.fill = _YEAR_FILL
                c_fill.border = _CELL_BORDER
            ws_dept.row_dimensions[row_cursor].height = 22
            row_cursor += 1

            for c_idx, h in enumerate(stu_headers, start=1):
                ws_dept.cell(row=row_cursor, column=c_idx, value=h)
            _style_header_row(ws_dept, row_cursor, len(stu_headers))
            if first_table_header_row is None:
                first_table_header_row = row_cursor + 1
            row_cursor += 1

            for idx, r in enumerate(year_group.get("students") or [], start=1):
                _write_student_row(
                    ws_dept, row_cursor, r.get("serial_no", idx), r,
                    include_percentage=True, zebra=(idx % 2 == 0),
                )
                row_cursor += 1
            row_cursor += 1

        if first_table_header_row and len(dept_group.get("years") or []) == 1:
            ws_dept.freeze_panes = f"A{first_table_header_row}"
        else:
            ws_dept.freeze_panes = "A4"
        _autosize_columns(ws_dept, {1: 6, 2: 18, 3: 24, 4: 14, 5: 20, 6: 10, 7: 13, 8: 13, 9: 15, 10: 12})

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_room_report_csv(rooms: list) -> bytes:
    cols = ["room_number", "floor", "block", "capacity", "occupied_count", "available_count",
            "room_status", "staff_room", "allocation_enabled"]
    df = pd.DataFrame(rooms)[cols] if rooms else pd.DataFrame(columns=cols)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")
