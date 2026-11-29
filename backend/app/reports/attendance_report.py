"""
Centralized attendance-calculation service (master prompt section 44).

Every consumer - admin dashboard, attendance reports, PDF, CSV, Excel,
student percentage - calls THIS module and only this module for
present/absent/percentage math, so results can never disagree between
screens/exports.
"""
from collections import defaultdict
from datetime import date
import re
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.attendance.window import get_now
from app.models import AcademicYear, Attendance, Department, Hostel, Student

_YEAR_LEADING_INT_RE = re.compile(r"(\d+)")
_SQL_CHUNK_SIZE = 500


def _year_sort_key(year_code: Optional[str], year_label: Optional[str]) -> tuple:
    """Order Academic Years strictly ascending (1st -> 2nd -> 3rd -> 4th -> others -> Unassigned)."""
    label = (year_label or "").strip()
    code = (year_code or "").strip()
    if not label and not code:
        return (2, 9999, "zzz")
    for raw in (code, label):
        match = _YEAR_LEADING_INT_RE.search(raw)
        if match:
            return (0, int(match.group(1)), label.lower())
    return (1, 9999, (label or code).lower())


def _dept_sort_key(department_name: Optional[str]) -> tuple:
    name = (department_name or "").strip()
    if not name:
        return (1, "zzz")
    return (0, name.lower())


def _student_sort_key(student: Student) -> tuple:
    dept_name = student.department.name if student.department else None
    year_code = student.year.code if student.year else None
    year_label = student.year.label if student.year else None
    return (
        _dept_sort_key(dept_name),
        _year_sort_key(year_code, year_label),
        (student.name or "").strip().lower(),
        (student.register_number or "").strip().lower(),
        student.id,
    )


def applicable_days_count(start_date: date, end_date: date, *, today: Optional[date] = None) -> int:
    """Count inclusive calendar days capped at IST today so future dates are never counted as absent."""
    ref_today = today or get_now().date()
    effective_end = min(end_date, ref_today)
    if effective_end < start_date:
        return 0
    return (effective_end - start_date).days + 1


def get_applicable_students(db: Session, hostel_id: int, *, year_id: Optional[int] = None,
                             department_id: Optional[int] = None, search: Optional[str] = None) -> list:
    query = (
        db.query(Student)
        .options(
            joinedload(Student.year),
            joinedload(Student.department),
            joinedload(Student.room),
        )
        .filter(Student.hostel_id == hostel_id, Student.active == True)  # noqa: E712
    )
    if year_id is not None:
        query = query.filter(Student.year_id == year_id)
    if department_id is not None:
        query = query.filter(Student.department_id == department_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(Student.name.ilike(pattern), Student.register_number.ilike(pattern))
        )
    students = query.all()
    students.sort(key=_student_sort_key)
    return students


def present_days_map(db: Session, hostel_id: int, student_ids: list, start_date: date, end_date: date,
                     *, today: Optional[date] = None) -> dict:
    """{student_pk: DISTINCT present day count} - distinct dates only up to IST today,
    chunked to avoid SQLite bind-parameter limits at 1,000+ student scale."""
    ref_today = today or get_now().date()
    effective_end = min(end_date, ref_today)
    if not student_ids or effective_end < start_date:
        return {}

    counts: dict = {}
    for offset in range(0, len(student_ids), _SQL_CHUNK_SIZE):
        chunk = student_ids[offset:offset + _SQL_CHUNK_SIZE]
        rows = (
            db.query(Attendance.student_id, Attendance.attendance_date)
            .filter(
                Attendance.hostel_id == hostel_id,
                Attendance.student_id.in_(chunk),
                Attendance.attendance_date >= start_date,
                Attendance.attendance_date <= effective_end,
            )
            .distinct()
            .all()
        )
        for student_id, _ in rows:
            counts[student_id] = counts.get(student_id, 0) + 1
    return counts


def present_today_ids(db: Session, hostel_id: int, on_date: date) -> set:
    if on_date > get_now().date():
        return set()
    rows = db.query(Attendance.student_id).filter(
        Attendance.hostel_id == hostel_id, Attendance.attendance_date == on_date,
    ).distinct().all()
    return {r[0] for r in rows}


def _build_student_rows(students: list, present_counts: dict, applicable_days: int) -> list:
    rows = []
    for student in students:
        present_days = min(present_counts.get(student.id, 0), applicable_days) if applicable_days else 0
        absent_days = max(applicable_days - present_days, 0)
        percentage = round((present_days / applicable_days) * 100, 1) if applicable_days else 0.0
        rows.append({
            "student_pk": student.id,
            "register_number": student.register_number,
            "name": student.name,
            "year_id": student.year_id,
            "year": student.year.label if student.year else None,
            "year_code": student.year.code if student.year else None,
            "department_id": student.department_id,
            "department": student.department.name if student.department else None,
            "room": student.room.room_number if student.room_id and student.room else None,
            "present_days": present_days,
            "absent_days": absent_days,
            "applicable_days": applicable_days,
            "percentage": percentage,
        })
    return rows


def student_percentage_rows(db: Session, hostel_id: int, start_date: date, end_date: date, *,
                             year_id: Optional[int] = None, department_id: Optional[int] = None,
                             search: Optional[str] = None) -> list:
    """The single source of student-wise present/absent/percentage rows
    (section 43) - every other aggregate in this module is built from this."""
    ref_today = get_now().date()
    students = get_applicable_students(
        db, hostel_id, year_id=year_id, department_id=department_id, search=search
    )
    applicable_days = applicable_days_count(start_date, end_date, today=ref_today)
    present_counts = present_days_map(
        db, hostel_id, [s.id for s in students], start_date, end_date, today=ref_today
    )
    return _build_student_rows(students, present_counts, applicable_days)


def _aggregate(rows: list) -> dict:
    total_present = sum(r["present_days"] for r in rows)
    total_absent = sum(r["absent_days"] for r in rows)
    total_applicable = sum(r["applicable_days"] for r in rows)
    percentage = round((total_present / total_applicable) * 100, 1) if total_applicable else 0.0
    return {"total_students": len(rows), "present_days": total_present, "absent_days": total_absent,
            "applicable_days": total_applicable, "percentage": percentage}


def _group_students(all_rows: list) -> list:
    """Build deterministic Department (A-Z) -> Academic Year (1st..4th) -> Student (A-Z) hierarchy."""
    dept_buckets: dict = defaultdict(list)
    for row in all_rows:
        dept_key = (row["department_id"], row["department"] or "Unassigned")
        dept_buckets[dept_key].append(row)

    grouped = []
    for (dept_id, dept_label), dept_rows in sorted(
        dept_buckets.items(), key=lambda item: _dept_sort_key(None if item[0][1] == "Unassigned" else item[0][1])
    ):
        year_buckets: dict = defaultdict(list)
        for row in dept_rows:
            y_key = (row["year_id"], row["year"] or "Unassigned", row["year_code"])
            year_buckets[y_key].append(row)

        years_list = []
        for (y_id, y_label, y_code), y_rows in sorted(
            year_buckets.items(),
            key=lambda item: _year_sort_key(item[0][2], None if item[0][1] == "Unassigned" else item[0][1]),
        ):
            numbered_rows = []
            for idx, r in enumerate(y_rows, start=1):
                entry = dict(r)
                entry["serial_no"] = idx
                numbered_rows.append(entry)
            years_list.append({
                "year_id": y_id,
                "year": y_label,
                "year_code": y_code,
                "summary": _aggregate(numbered_rows),
                "students": numbered_rows,
            })

        grouped.append({
            "department_id": dept_id,
            "department": dept_label,
            "summary": _aggregate(dept_rows),
            "years": years_list,
        })
    return grouped


def build_report(db: Session, hostel_id: int, start_date: date, end_date: date,
                 *, department_id: Optional[int] = None, year_id: Optional[int] = None,
                 search: Optional[str] = None) -> dict:
    """Full report: overall + year-wise + department-wise + grouped Dept->Year->Student views,
    all computed once in a single query pass (zero N+1 queries)."""
    ref_today = get_now().date()
    effective_end = min(end_date, ref_today)
    all_rows = student_percentage_rows(
        db, hostel_id, start_date, end_date,
        year_id=year_id, department_id=department_id, search=search,
    )
    overall = _aggregate(all_rows)
    grouped_students = _group_students(all_rows)

    # Compute Year-wise and Department-wise summaries directly from the single-pass dataset
    year_groups: dict = defaultdict(list)
    dept_groups: dict = defaultdict(list)
    for row in all_rows:
        if row["year"]:
            year_groups[(row["year_id"], row["year"], row["year_code"])].append(row)
        if row["department"]:
            dept_groups[(row["department_id"], row["department"])].append(row)

    year_wise = [
        {"year": y_label, **_aggregate(y_rows)}
        for (_, y_label, y_code), y_rows in sorted(
            year_groups.items(), key=lambda item: _year_sort_key(item[0][2], item[0][1])
        )
    ]
    department_wise = [
        {"department": d_label, **_aggregate(d_rows)}
        for (_, d_label), d_rows in sorted(
            dept_groups.items(), key=lambda item: _dept_sort_key(item[0][1])
        )
    ]

    # Full active filter dropdown options (always scoped to this hostel only)
    active_years = (
        db.query(AcademicYear)
        .filter(AcademicYear.hostel_id == hostel_id, AcademicYear.active == True)  # noqa: E712
        .all()
    )
    active_years.sort(key=lambda y: _year_sort_key(y.code, y.label))

    active_depts = (
        db.query(Department)
        .filter(Department.hostel_id == hostel_id, Department.active == True)  # noqa: E712
        .all()
    )
    active_depts.sort(key=lambda d: _dept_sort_key(d.name))

    hostel = db.query(Hostel).filter(Hostel.id == hostel_id).first()

    selected_dept_name = next((d.name for d in active_depts if d.id == department_id), None)
    selected_year_label = next((y.label for y in active_years if y.id == year_id), None)

    result = {
        "hostel_name": hostel.hostel_name if hostel else None,
        "hostel_code": hostel.hostel_code if hostel else None,
        "period": {
            "start": start_date.isoformat(),
            "end": (effective_end if effective_end >= start_date else start_date).isoformat(),
            "requested_end": end_date.isoformat(),
            "applicable_days": applicable_days_count(start_date, end_date, today=ref_today),
        },
        "filters": {
            "department_id": department_id,
            "department_name": selected_dept_name,
            "year_id": year_id,
            "year_label": selected_year_label,
            "search": search.strip() if search and search.strip() else None,
        },
        "filter_options": {
            "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in active_depts],
            "years": [{"id": y.id, "code": y.code, "label": y.label} for y in active_years],
        },
        "overall": overall,
        "year_wise": year_wise,
        "department_wise": department_wise,
        "students": all_rows,
        "grouped_students": grouped_students,
    }

    if start_date == end_date:
        result["present_list"] = [r for r in all_rows if r["present_days"] > 0]
        result["absent_list"] = [r for r in all_rows if r["present_days"] == 0]

    return result
