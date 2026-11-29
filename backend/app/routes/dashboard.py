from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Admin, Complaint, ComplaintStatus, GatePass, LeaveRequest, RequestStatus, Room, Student,
)
from app.attendance.window import get_now
from app.reports import attendance_report
from app.security.deps import get_current_admin, get_current_student
from app.services import room_service

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/admin")
def admin_dashboard(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    today = get_now().date()

    total_students = db.query(Student).filter(Student.hostel_id == admin.hostel_id, Student.active == True).count()  # noqa: E712
    present_ids = attendance_report.present_today_ids(db, admin.hostel_id, today)
    present_count = len(present_ids & {
        s.id for s in attendance_report.get_applicable_students(db, admin.hostel_id)
    })
    absent_count = max(total_students - present_count, 0)
    attendance_percentage = round((present_count / total_students) * 100, 1) if total_students else 0.0

    rooms = room_service.list_rooms(db, admin.hostel_id)
    total_rooms = len(rooms)
    occupied_beds = sum(r["occupied_count"] for r in rooms)
    total_beds = sum(r["capacity"] for r in rooms if not r["staff_room"])
    available_beds = max(total_beds - occupied_beds, 0)

    open_complaints = db.query(Complaint).filter(
        Complaint.hostel_id == admin.hostel_id,
        Complaint.status.in_([ComplaintStatus.OPEN, ComplaintStatus.IN_PROGRESS, ComplaintStatus.REOPENED]),
    ).count()
    pending_leave = db.query(LeaveRequest).filter(
        LeaveRequest.hostel_id == admin.hostel_id, LeaveRequest.status == RequestStatus.PENDING,
    ).count()
    pending_gate_passes = db.query(GatePass).filter(
        GatePass.hostel_id == admin.hostel_id, GatePass.status == RequestStatus.PENDING,
    ).count()

    report = attendance_report.build_report(db, admin.hostel_id, today, today)

    return {
        "overall": {
            "total_students": total_students, "present": present_count, "absent": absent_count,
            "attendance_percentage": attendance_percentage,
            "room_count": total_rooms, "occupied_beds": occupied_beds, "available_beds": available_beds,
            "open_complaints": open_complaints, "pending_leave": pending_leave,
            "pending_gate_passes": pending_gate_passes,
        },
        "year_wise": report["year_wise"],
        "department_wise": report["department_wise"],
        "room_wise": rooms,
    }


@router.get("/student")
def student_dashboard(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Section 37 - everything a student dashboard needs in one call, own data only."""
    room = None
    if student.room_id:
        room_obj = db.query(Room).filter(Room.id == student.room_id).first()
        if room_obj:
            room = room_service.room_to_dict(db, room_obj)

    today = get_now().date()
    percentage_row = next(
        (r for r in attendance_report.student_percentage_rows(db, student.hostel_id, today.replace(day=1), today)
         if r["student_pk"] == student.id),
        None,
    )

    return {
        "profile": {
            "id": student.id,
            "register_number": student.register_number,
            "name": student.name,
            "face_registered": student.face_registered,
            "photo_path": student.photo_path,
            "email": student.email,
            "student_mobile": student.student_mobile,
            "department": student.department.name if student.department else None,
            "year": student.year.label if student.year else None,
            "hostel_name": student.hostel.hostel_name if student.hostel else None,
        },
        "room": room,
        "attendance_this_month": percentage_row,
    }
