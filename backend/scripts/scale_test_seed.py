"""
Generates synthetic students (and optionally attendance history) for
performance testing at scale (section 67). NEVER run against a production
database - this is a separate, explicit script, not part of the normal
seed path, so real deployments can't accidentally get 1000 fake students.

Usage:
    python scripts/scale_test_seed.py --hostel BOYS --count 500
    python scripts/scale_test_seed.py --hostel BOYS --count 1000 --with-attendance-days 30
    python scripts/scale_test_seed.py --hostel BOYS --cleanup   # removes only SCALE-TEST- students
"""
import argparse
import os
import random
import sys
import time
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.database import session_scope
from app.models import Attendance, Hostel, Student
from app.attendance.window import get_now

PREFIX = "SCALE-TEST-"


def generate_students(db, hostel: Hostel, count: int):
    created = 0
    for i in range(count):
        student_id = f"{PREFIX}{i:05d}"
        exists = db.query(Student).filter(Student.hostel_id == hostel.id, Student.register_number == student_id).first()
        if exists:
            continue
        db.add(Student(hostel_id=hostel.id, register_number=student_id, name=f"Scale Test Student {i}", active=True))
        created += 1
        if created % 200 == 0:
            db.flush()
    return created


def generate_attendance(db, hostel: Hostel, days: int, present_ratio: float = 0.85):
    students = db.query(Student).filter(
        Student.hostel_id == hostel.id, Student.register_number.like(f"{PREFIX}%"),
    ).all()
    today = get_now().date()
    date_range = [today - timedelta(days=offset) for offset in range(days)]

    existing = db.query(Attendance.student_id, Attendance.attendance_date).filter(
        Attendance.hostel_id == hostel.id,
        Attendance.attendance_date >= date_range[-1],
        Attendance.attendance_date <= date_range[0],
    ).all()
    existing_pairs = {(sid, d) for sid, d in existing}

    created = 0
    for day in date_range:
        for student in students:
            if (student.id, day) in existing_pairs:
                continue  # idempotent: don't violate the unique constraint on re-runs
            if random.random() > present_ratio:
                continue
            db.add(Attendance(hostel_id=hostel.id, student_id=student.id, attendance_date=day,
                               attendance_time=get_now().time()))
            created += 1
        db.flush()
    return created


def cleanup(db, hostel: Hostel):
    student_ids = [
        s.id for s in db.query(Student.id).filter(
            Student.hostel_id == hostel.id, Student.register_number.like(f"{PREFIX}%"),
        ).all()
    ]
    if not student_ids:
        return 0
    # Delete dependent attendance rows first - Student has no cascading FK,
    # deliberately, so a real deployment can never lose attendance history
    # by accident (section 13/69). This script's cleanup path does it
    # explicitly, on purpose, only for SCALE-TEST- rows.
    db.query(Attendance).filter(Attendance.student_id.in_(student_ids)).delete(synchronize_session=False)
    deleted = db.query(Student).filter(Student.id.in_(student_ids)).delete(synchronize_session=False)
    return deleted


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hostel", default="BOYS", choices=["BOYS", "GIRLS"])
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--with-attendance-days", type=int, default=0)
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()

    with session_scope() as db:
        hostel = db.query(Hostel).filter(Hostel.hostel_code == args.hostel).first()
        if not hostel:
            print(f"Hostel {args.hostel} not found - run scripts/seed.py first.")
            sys.exit(1)

        if args.cleanup:
            removed = cleanup(db, hostel)
            print(f"Removed {removed} scale-test students from {args.hostel}.")
            return

        t0 = time.perf_counter()
        created = generate_students(db, hostel, args.count)
        t1 = time.perf_counter()
        print(f"Created {created} students in {t1 - t0:.2f}s ({args.count - created} already existed).")

        if args.with_attendance_days:
            t2 = time.perf_counter()
            attendance_rows = generate_attendance(db, hostel, args.with_attendance_days)
            t3 = time.perf_counter()
            print(f"Created {attendance_rows} attendance records across "
                  f"{args.with_attendance_days} days in {t3 - t2:.2f}s.")


if __name__ == "__main__":
    main()
