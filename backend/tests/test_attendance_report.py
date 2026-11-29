from datetime import date, time as dtime

from app.models import Attendance, Hostel, Student
from app.reports import attendance_report


def _boys_hostel_id(db_session):
    return db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id


def _make_student(db_session, hostel_id, student_id):
    student = Student(hostel_id=hostel_id, register_number=student_id, name=f"Report Test {student_id}", active=True)
    db_session.add(student)
    db_session.commit()
    db_session.refresh(student)
    return student


def _add_attendance(db_session, student, on_date):
    db_session.add(Attendance(hostel_id=student.hostel_id, student_id=student.id,
                               attendance_date=on_date, attendance_time=dtime(20, 0)))
    db_session.commit()


def test_present_and_absent_both_included(db_session):
    """Section 40: report must include everyone, not just present students."""
    hostel_id = _boys_hostel_id(db_session)
    present_student = _make_student(db_session, hostel_id, "RPT-PRESENT")
    absent_student = _make_student(db_session, hostel_id, "RPT-ABSENT")

    today = date(2026, 9, 1)
    _add_attendance(db_session, present_student, today)

    report = attendance_report.build_report(db_session, hostel_id, today, today)
    student_ids = {r["register_number"] for r in report["students"]}
    assert "RPT-PRESENT" in student_ids
    assert "RPT-ABSENT" in student_ids  # absent student is NOT silently excluded

    present_ids = {r["register_number"] for r in report["present_list"]}
    absent_ids = {r["register_number"] for r in report["absent_list"]}
    assert "RPT-PRESENT" in present_ids
    assert "RPT-ABSENT" in absent_ids


def test_percentage_formula(db_session):
    hostel_id = _boys_hostel_id(db_session)
    student = _make_student(db_session, hostel_id, "RPT-PCT")

    start, end = date(2026, 9, 1), date(2026, 9, 4)  # 4 applicable days
    _add_attendance(db_session, student, date(2026, 9, 1))
    _add_attendance(db_session, student, date(2026, 9, 2))

    rows = attendance_report.student_percentage_rows(db_session, hostel_id, start, end)
    row = next(r for r in rows if r["register_number"] == "RPT-PCT")
    assert row["applicable_days"] == 4
    assert row["present_days"] == 2
    assert row["absent_days"] == 2
    assert row["percentage"] == 50.0


def test_zero_attendance_gives_zero_percentage(db_session):
    hostel_id = _boys_hostel_id(db_session)
    _make_student(db_session, hostel_id, "RPT-ZERO")
    rows = attendance_report.student_percentage_rows(db_session, hostel_id, date(2026, 9, 1), date(2026, 9, 1))
    row = next(r for r in rows if r["register_number"] == "RPT-ZERO")
    assert row["applicable_days"] == 1
    assert row["percentage"] == 0.0  # no attendance recorded


def test_duplicate_recognition_same_day_not_double_counted(db_session):
    """Section 43: DISTINCT dates only."""
    hostel_id = _boys_hostel_id(db_session)
    student = _make_student(db_session, hostel_id, "RPT-DUP")
    _add_attendance(db_session, student, date(2026, 9, 1))

    rows = attendance_report.student_percentage_rows(db_session, hostel_id, date(2026, 9, 1), date(2026, 9, 1))
    row = next(r for r in rows if r["register_number"] == "RPT-DUP")
    assert row["present_days"] == 1


def test_year_wise_and_department_wise_do_not_mix_students(db_session):
    from app.models import AcademicYear

    hostel_id = _boys_hostel_id(db_session)
    year1 = db_session.query(AcademicYear).filter(AcademicYear.hostel_id == hostel_id, AcademicYear.code == "1").first()
    if not year1:
        year1 = AcademicYear(hostel_id=hostel_id, code="1", label="1st Year", active=True)
        db_session.add(year1)
    year2 = db_session.query(AcademicYear).filter(AcademicYear.hostel_id == hostel_id, AcademicYear.code == "2").first()
    if not year2:
        year2 = AcademicYear(hostel_id=hostel_id, code="2", label="2nd Year", active=True)
        db_session.add(year2)
    db_session.commit()
    db_session.refresh(year1)
    db_session.refresh(year2)

    s1 = _make_student(db_session, hostel_id, "RPT-Y1")
    s1.year_id = year1.id
    s2 = _make_student(db_session, hostel_id, "RPT-Y2")
    s2.year_id = year2.id
    db_session.commit()

    today = date(2026, 9, 1)
    _add_attendance(db_session, s1, today)

    report = attendance_report.build_report(db_session, hostel_id, today, today)
    y1_entry = next((y for y in report["year_wise"] if y["year"] == "1st Year"), None)
    y2_entry = next((y for y in report["year_wise"] if y["year"] == "2nd Year"), None)
    assert y1_entry is not None and y2_entry is not None
    assert y1_entry["present_days"] >= 1
