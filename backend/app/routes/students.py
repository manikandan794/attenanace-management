from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.attendance.window import get_now
from app.config import get_settings
from app.database import get_db
from app.models import AcademicYear, Admin, Department, MessTransaction, Student
from app.reports.attendance_report import student_percentage_rows
from app.schemas.student import StudentCreateRequest, StudentUpdateRequest
from app.security.deps import get_current_actor, get_current_admin, get_current_student, require_hostel_match
from app.services import student_service
from app.services.audit_service import log_action
from app.utils.photo_upload import validate_and_save_photo, serve_photo_file

router = APIRouter(prefix="/api/v1/students", tags=["students"])
settings = get_settings()


def _student_summary(s: Student) -> dict:
    return {
        "student_pk": s.id, "register_number": s.register_number, "name": s.name,
        "year": s.year.label if s.year else None, "department": s.department.name if s.department else None,
        "room": s.room.room_number if s.room_id and s.room else None,
        "active": s.active, "face_registered": s.face_registered,
        "photo_path": s.photo_path,
    }


@router.get("")
def list_students(
    search: str | None = None, year_id: int | None = None, department_id: int | None = None,
    room_id: int | None = None, active: bool | None = None, face_registered: bool | None = None,
    page: int = 1, page_size: int = 25,
    admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db),
):
    """Section 25 - server-side search/filter/pagination, never load 1000+ rows into the browser at once."""
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)

    query = db.query(Student).filter(Student.hostel_id == admin.hostel_id)
    if search:
        like = f"%{search}%"
        query = query.filter(or_(Student.register_number.ilike(like), Student.name.ilike(like)))
    if year_id is not None:
        query = query.filter(Student.year_id == year_id)
    if department_id is not None:
        query = query.filter(Student.department_id == department_id)
    if room_id is not None:
        query = query.filter(Student.room_id == room_id)
    if active is not None:
        query = query.filter(Student.active == active)
    if face_registered is not None:
        query = query.filter(Student.face_registered == face_registered)

    total = query.count()
    rows = (
        query.order_by(Student.register_number)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total, "page": page, "page_size": page_size,
        "students": [_student_summary(s) for s in rows],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_student(payload: StudentCreateRequest, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Section 4/7 - admin-controlled admission, credentials auto-generated."""
    student, temp_password = student_service.create_student_with_credentials(
        db, admin.hostel_id, **payload.model_dump(),
    )
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="STUDENT_CREATED", module="students",
               target_type="student", target_id=student.id, summary=student.register_number)
    return {
        **_student_summary(student),
        # Shown ONLY in this one response - never retrievable again (section 7).
        "temporary_password": temp_password,
    }


@router.get("/meta/options")
def get_student_options(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Provides academic years and departments for student forms and filters."""
    years = db.query(AcademicYear).filter(AcademicYear.hostel_id == admin.hostel_id, AcademicYear.active == True).all()
    departments = db.query(Department).filter(Department.hostel_id == admin.hostel_id, Department.active == True).all()
    return {
        "years": [{"id": y.id, "code": y.code, "label": y.label} for y in years],
        "academic_years": [{"id": y.id, "code": y.code, "label": y.label} for y in years],
        "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in departments],
    }


@router.get("/{student_pk}")
def get_student_profile(student_pk: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Section 6/26 - the complete profile view."""
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    today = get_now().date()
    month_start = today.replace(day=1)
    percentage_row = next(
        (r for r in student_percentage_rows(db, admin.hostel_id, month_start, today) if r["student_pk"] == student.id),
        None,
    )
    mess_count = db.query(MessTransaction).filter(MessTransaction.student_id == student.id).count()

    return {
        **_student_summary(student),
        "student_mobile": student.student_mobile, "email": student.email,
        "parent_name": student.parent_name, "parent_mobile": student.parent_mobile,
        "admission_date": student.admission_date.isoformat() if student.admission_date else None,
        "face_sample_count": student.face_sample_count,
        "attendance_this_month": percentage_row,
        "mess_transaction_count": mess_count,
        "must_change_password": student.credentials.must_change_password if student.credentials else None,
        "has_credentials": student.credentials is not None,
    }


@router.patch("/{student_pk}")
def update_student(student_pk: int, payload: StudentUpdateRequest, admin: Admin = Depends(get_current_admin),
                    db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    prev_active = student.active
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(student, field, value)
    db.commit()
    db.refresh(student)
    if prev_active != student.active and student.hostel:
        from app.face_recognition import engine
        engine.invalidate_index(student.hostel.hostel_code)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="STUDENT_UPDATED", module="students",
               target_type="student", target_id=student.id)
    return _student_summary(student)


@router.post("/{student_pk}/reset-password")
def reset_student_password(student_pk: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    temp_password = student_service.reset_student_password(db, student)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="STUDENT_PASSWORD_RESET", module="students",
               target_type="student", target_id=student.id)
    return {"temporary_password": temp_password}


@router.post("/{student_pk}/photo")
async def upload_student_photo(student_pk: int, file: UploadFile = File(...),
                                admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    path = await validate_and_save_photo(file, settings.UPLOAD_DIR)
    student.photo_path = path
    db.commit()
    return {"photo_path": path}


@router.get("/{student_pk}/photo")
def get_student_photo(
    student_pk: int,
    actor: tuple = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    actor_role, actor_obj = actor
    if actor_role == "student" and actor_obj.id != student_pk:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized to access another student's photo")

    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student photo not found")
    require_hostel_match(student.hostel_id, actor_obj.hostel_id)

    if not student.photo_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student photo not found")
    return serve_photo_file(student.photo_path, settings.UPLOAD_DIR)


@router.get("/me/photo")
def get_my_photo(student: Student = Depends(get_current_student)):
    if not student.photo_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo uploaded yet")
    return serve_photo_file(student.photo_path, settings.UPLOAD_DIR)


@router.post("/me/photo")
async def upload_my_photo(file: UploadFile = File(...),
                          student: Student = Depends(get_current_student),
                          db: Session = Depends(get_db)):
    path = await validate_and_save_photo(file, settings.UPLOAD_DIR)
    student.photo_path = path
    db.commit()
    return {"photo_path": path}


@router.delete("/{student_pk}")
def delete_student(student_pk: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """
    Safe delete / archive student endpoint.
    Guarded by admin authentication and hostel scoping.
    """
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    result = student_service.delete_or_archive_student(
        db, student, admin_id=admin.id, admin_label=admin.username
    )
    return result


