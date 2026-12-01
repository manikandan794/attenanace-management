from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Student, StudentCredential
from app.security.auth import hash_password
from app.security.password_gen import generate_temp_password


def create_student_with_credentials(
    db: Session, hostel_id: int, *, register_number: str, name: str,
    year_id: Optional[int] = None, department_id: Optional[int] = None,
    room_id: Optional[int] = None, student_mobile: Optional[str] = None,
    email: Optional[str] = None, parent_name: Optional[str] = None,
    parent_mobile: Optional[str] = None, photo_path: Optional[str] = None,
    password_hash: Optional[str] = None,
) -> tuple:
    """
    Section 4/7: admin-controlled admission. Creates the Student profile
    AND its login credentials in one step, returning the ONE-TIME-VISIBLE
    temporary password alongside the record - it is never retrievable
    again after this call returns (only its hash is stored).

    Room assignment, if requested, goes through room_service afterward
    (not a direct column set here) so the same capacity/staff-room/
    concurrency checks apply as any other assignment - never a backdoor
    around ROOM_FULL.
    """
    existing = db.query(Student).filter(
        Student.hostel_id == hostel_id, Student.register_number == register_number,
    ).first()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT,
                             {"code": "REGISTER_NUMBER_EXISTS",
                              "message": f"A student with register number {register_number} already exists."})

    student = Student(
        hostel_id=hostel_id, register_number=register_number, name=name,
        year_id=year_id, department_id=department_id,
        student_mobile=student_mobile, email=email, parent_name=parent_name,
        parent_mobile=parent_mobile, photo_path=photo_path, active=True,
    )
    db.add(student)
    db.flush()

    if room_id is not None:
        from app.services.room_service import assign_student_to_room, get_room_or_404
        room = get_room_or_404(db, hostel_id, room_id)
        assign_student_to_room(db, student, room)

    if password_hash:
        temp_password = None
        effective_hash = password_hash
    else:
        temp_password = generate_temp_password()
        effective_hash = hash_password(temp_password)

    creds = StudentCredential(
        student_id=student.id, password_hash=effective_hash, must_change_password=True,
    )
    db.add(creds)
    db.commit()
    db.refresh(student)

    return student, temp_password


def reset_student_password(db: Session, student: Student) -> str:
    """Admin-triggered reset (section 7) - new temp password, must change on next login."""
    if not student.credentials:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "NO_CREDENTIALS", "message": "Student has no login account yet."})
    temp_password = generate_temp_password()
    student.credentials.password_hash = hash_password(temp_password)
    student.credentials.must_change_password = True
    student.credentials.failed_login_attempts = 0
    student.credentials.locked_until = None
    db.commit()
    return temp_password


def delete_or_archive_student(db: Session, student: Student, admin_id: int, admin_label: str = "admin") -> dict:
    """
    Safely delete or archive a student.
    - If student has meaningful historical records (attendance, mess, complaints,
      maintenance, face samples, gate passes, etc.), safe deactivation/archive
      is performed to preserve history.
    - If student was created by mistake and has no historical activity,
      they are permanently removed.
    """
    from app.models import (
        Attendance, Complaint, FaceProfile, GatePass,
        LeaveRequest, MaintenanceRequest, MessTransaction, Notification,
        PendingRegistration, RoomTransfer, Visitor,
    )
    from app.services.audit_service import log_action

    has_attendance = db.query(Attendance).filter(Attendance.student_id == student.id).first() is not None
    face_prof = db.query(FaceProfile).filter(FaceProfile.student_id == student.id).first()
    has_face = (face_prof is not None and face_prof.sample_count > 0) or student.face_registered
    has_mess = db.query(MessTransaction).filter(MessTransaction.student_id == student.id).first() is not None
    has_complaint = db.query(Complaint).filter(Complaint.student_id == student.id).first() is not None
    has_maint = db.query(MaintenanceRequest).filter(MaintenanceRequest.student_id == student.id).first() is not None
    has_leave = db.query(LeaveRequest).filter(LeaveRequest.student_id == student.id).first() is not None
    has_gatepass = db.query(GatePass).filter(GatePass.student_id == student.id).first() is not None
    has_visitor = db.query(Visitor).filter(Visitor.student_id == student.id).first() is not None
    has_transfer = db.query(RoomTransfer).filter(RoomTransfer.student_id == student.id).first() is not None

    has_history = any([
        has_attendance, has_face, has_mess, has_complaint,
        has_maint, has_leave, has_gatepass, has_visitor, has_transfer,
    ])

    student_id = student.id
    reg_no = student.register_number
    student_name = student.name
    hostel_id = student.hostel_id
    hostel_code = student.hostel.hostel_code if student.hostel else None

    if has_history:
        # CASE B: Historical records exist - safely archive/deactivate
        student.active = False
        student.room_id = None
        db.commit()
        if hostel_code:
            from app.face_recognition import engine
            engine.invalidate_index(hostel_code)
        log_action(
            db, hostel_id=hostel_id, actor_type="ADMIN", actor_id=admin_id,
            actor_label=admin_label, action="STUDENT_ARCHIVED", module="students",
            target_type="student", target_id=student_id,
            summary=f"Archived student {student_name} ({reg_no}) to preserve historical records",
        )
        return {
            "action": "deactivated",
            "has_records": True,
            "student_pk": student_id,
            "register_number": reg_no,
            "name": student_name,
            "message": "This student has existing records. The account will be deactivated/archived instead of permanently deleting historical data.",
        }
    else:
        # CASE A: No historical activity - safe permanent delete
        if hostel_code:
            from app.face_recognition import engine
            engine.delete_samples(student_id, hostel_code)
        db.query(FaceProfile).filter(FaceProfile.student_id == student_id).delete()
        db.query(Notification).filter(Notification.student_id == student_id).delete()
        db.query(PendingRegistration).filter(PendingRegistration.created_student_id == student_id).update(
            {PendingRegistration.created_student_id: None}
        )
        student.room_id = None
        db.delete(student)
        db.commit()
        log_action(
            db, hostel_id=hostel_id, actor_type="ADMIN", actor_id=admin_id,
            actor_label=admin_label, action="STUDENT_DELETED", module="students",
            target_type="student", target_id=student_id,
            summary=f"Permanently deleted student {student_name} ({reg_no})",
        )
        return {
            "action": "deleted",
            "has_records": False,
            "student_pk": student_id,
            "register_number": reg_no,
            "name": student_name,
            "message": f"Student {student_name} ({reg_no}) was permanently removed.",
        }
