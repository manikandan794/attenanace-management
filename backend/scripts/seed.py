"""
Idempotent seed script (master prompt section 61 + 69).

Safe to run multiple times: every insert is guarded by an existence check,
so re-running never duplicates hostels, admins, departments, or years, and
never touches existing student/attendance/face data.

Usage:
    python scripts/seed.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.database import session_scope
from app.models import (
    Admin, Department, AcademicYear, Hostel, HostelType, MessMeal, ComplaintCategory,
)
from app.security.auth import hash_password

DEFAULT_DEPARTMENTS = [
    ("ECE", "Electronics and Communication Engineering"),
    ("CSE", "Computer Science and Engineering"),
    ("IT", "Information Technology"),
    ("EEE", "Electrical and Electronics Engineering"),
    ("MECH", "Mechanical Engineering"),
    ("CIVIL", "Civil Engineering"),
    ("CYS", "Cyber Security"),
    ("AIDS", "Artificial Intelligence and Data Science"),
]

DEFAULT_MEALS = [
    ("Breakfast", "07:30", "09:00"),
    ("Lunch", "12:30", "14:00"),
    ("Dinner", "19:30", "21:00"),
]

DEFAULT_COMPLAINT_CATEGORIES = [
    "Fan", "Light", "Water Issue", "Electrical Issue", "Room Issue",
    "Mess Issue", "Cleanliness", "Other",
]

DEFAULT_YEARS = [
    ("1", "1st Year"),
    ("2", "2nd Year"),
    ("3", "3rd Year"),
    ("4", "4th Year"),
]

# Exact room numbers as specified - nothing invented (section 11/18/61).
# Note: 111 does NOT fall inside the 101-108 range and must be listed
# explicitly - unlike 211/311, which already fall inside 201-220/301-320.
BOYS_ROOMS = (
    [str(n) for n in range(101, 109)] +   # 101-108
    ["111"] +                              # staff room, standalone
    [str(n) for n in range(201, 221)] +   # 201-220 (includes 211)
    [str(n) for n in range(301, 321)]     # 301-320 (includes 311)
)
BOYS_STAFF_ROOMS = {"111", "211", "311"}

HOSTELS = [
    {
        "hostel_code": "BOYS",
        "hostel_name": "Boys Hostel",
        "hostel_type": HostelType.BOYS,
        "admin_username": "admin",
        "admin_password": "Boys123",
        "preset_rooms": BOYS_ROOMS,
        "staff_rooms": BOYS_STAFF_ROOMS,
    },
    {
        "hostel_code": "GIRLS",
        "hostel_name": "Girls Hostel",
        "hostel_type": HostelType.GIRLS,
        "admin_username": "admin",
        "admin_password": "Girls123",
        # Girls room numbers are not hardcoded to avoid inventing unspecified numbers;
        # rooms can be added dynamically through Admin > Rooms portal or configured here.
        "preset_rooms": None,
        "staff_rooms": None,
    },
]


def seed_hostel(db, spec) -> Hostel:
    hostel = db.query(Hostel).filter(Hostel.hostel_code == spec["hostel_code"]).first()
    if not hostel:
        hostel = Hostel(
            hostel_code=spec["hostel_code"], hostel_name=spec["hostel_name"],
            hostel_type=spec["hostel_type"], active=True,
        )
        db.add(hostel)
        db.flush()
        print(f"  created hostel {hostel.hostel_code}")
    else:
        print(f"  hostel {hostel.hostel_code} already exists, skipping")
    return hostel


def seed_admin(db, hostel: Hostel, username: str, password: str):
    admin = db.query(Admin).filter(Admin.hostel_id == hostel.id, Admin.username == username).first()
    if not admin:
        admin = Admin(
            hostel_id=hostel.id, username=username,
            password_hash=hash_password(password), full_name="Hostel Admin", active=True,
        )
        db.add(admin)
        print(f"  created admin '{username}' for {hostel.hostel_code}")
    else:
        print(f"  admin '{username}' for {hostel.hostel_code} already exists, skipping")


def seed_departments_and_years(db, hostel: Hostel):
    for code, name in DEFAULT_DEPARTMENTS:
        exists = db.query(Department).filter(
            Department.hostel_id == hostel.id, Department.code == code,
        ).first()
        if not exists:
            db.add(Department(hostel_id=hostel.id, code=code, name=name, active=True))
    for code, label in DEFAULT_YEARS:
        exists = db.query(AcademicYear).filter(
            AcademicYear.hostel_id == hostel.id, AcademicYear.code == code,
        ).first()
        if not exists:
            db.add(AcademicYear(hostel_id=hostel.id, code=code, label=label, active=True))
    print(f"  departments/years ensured for {hostel.hostel_code}")


def seed_rooms(db, hostel: Hostel, room_numbers=None, staff_room_numbers=None):
    from app.models import Room
    if not room_numbers:
        print(f"  no preset rooms configured for {hostel.hostel_code} (rooms can be created dynamically via admin portal)")
        return
    staff_rooms = set(staff_room_numbers or [])
    created = 0
    for room_number in room_numbers:
        exists = db.query(Room).filter(
            Room.hostel_id == hostel.id, Room.room_number == room_number,
        ).first()
        is_staff = room_number in staff_rooms
        if not exists:
            db.add(Room(
                hostel_id=hostel.id, room_number=room_number, active=True,
                capacity=6, staff_room=is_staff, allocation_enabled=not is_staff,
            ))
            created += 1
        else:
            # Idempotent re-run also keeps staff-room flags correct if the
            # room already existed from before Phase 2's fields were added.
            if exists.staff_room != is_staff:
                exists.staff_room = is_staff
                exists.allocation_enabled = not is_staff
    print(f"  {created} rooms created for {hostel.hostel_code} ({len(room_numbers)} total incl. "
          f"{len(staff_rooms)} staff rooms: {sorted(staff_rooms)})")


def seed_mess_meals(db, hostel: Hostel):
    from datetime import time as dtime
    created = 0
    for name, start, end in DEFAULT_MEALS:
        exists = db.query(MessMeal).filter(MessMeal.hostel_id == hostel.id, MessMeal.name == name).first()
        if not exists:
            sh, sm = map(int, start.split(":"))
            eh, em = map(int, end.split(":"))
            db.add(MessMeal(hostel_id=hostel.id, name=name, start_time=dtime(sh, sm), end_time=dtime(eh, em),
                             active=True))
            created += 1
    print(f"  {created} default meal periods created for {hostel.hostel_code}")


def seed_complaint_categories(db, hostel: Hostel):
    created = 0
    for name in DEFAULT_COMPLAINT_CATEGORIES:
        exists = db.query(ComplaintCategory).filter(
            ComplaintCategory.hostel_id == hostel.id, ComplaintCategory.name == name,
        ).first()
        if not exists:
            db.add(ComplaintCategory(hostel_id=hostel.id, name=name, active=True))
            created += 1
    print(f"  {created} default complaint categories created for {hostel.hostel_code}")


def main():
    print("Seeding database (idempotent - safe to re-run)...")
    with session_scope() as db:
        for spec in HOSTELS:
            print(f"Hostel: {spec['hostel_code']}")
            hostel = seed_hostel(db, spec)
            seed_admin(db, hostel, spec["admin_username"], spec["admin_password"])
            seed_departments_and_years(db, hostel)
            seed_mess_meals(db, hostel)
            seed_complaint_categories(db, hostel)
            seed_rooms(db, hostel, spec.get("preset_rooms"), spec.get("staff_rooms"))
    print("Seed complete.")


if __name__ == "__main__":
    main()
