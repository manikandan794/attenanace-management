from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.attendance.window import get_now
from app.config import get_settings
from app.database import get_db
from app.models import Admin
from app.reports import attendance_report
from app.reports.export import generate_attendance_csv, generate_attendance_excel, generate_room_report_csv
from app.reports.pdf_export import generate_attendance_pdf
from app.reports.period import resolve_period
from app.security.deps import get_current_admin
from app.services import room_service

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
settings = get_settings()


def _parse_opt_date(val: Optional[str]) -> Optional[date]:
    if not val or not str(val).strip():
        return None
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val).strip())
    except (ValueError, TypeError):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DATE_FORMAT", "message": f"Invalid date format: '{val}'. Expected YYYY-MM-DD."},
        )


def _resolve(period: str, custom_start: Optional[str], custom_end: Optional[str]):
    d_start = _parse_opt_date(custom_start)
    d_end = _parse_opt_date(custom_end)
    return resolve_period(period, d_start, d_end)


@router.get("/attendance")
def attendance_report_json(period: str = "today", custom_start: Optional[str] = None,
                            custom_end: Optional[str] = None, department_id: Optional[int] = None,
                            year_id: Optional[int] = None, search: Optional[str] = None,
                            admin: Admin = Depends(get_current_admin),
                            db: Session = Depends(get_db)):
    start, end = _resolve(period, custom_start, custom_end)
    return attendance_report.build_report(
        db, admin.hostel_id, start, end,
        department_id=department_id, year_id=year_id, search=search,
    )


@router.get("/attendance/pdf")
def attendance_report_pdf(period: str = "today", custom_start: Optional[str] = None,
                           custom_end: Optional[str] = None, department_id: Optional[int] = None,
                           year_id: Optional[int] = None, search: Optional[str] = None,
                           admin: Admin = Depends(get_current_admin),
                           db: Session = Depends(get_db)):
    start, end = _resolve(period, custom_start, custom_end)
    report = attendance_report.build_report(
        db, admin.hostel_id, start, end,
        department_id=department_id, year_id=year_id, search=search,
    )

    import os
    import uuid
    os.makedirs(settings.REPORT_DIR, exist_ok=True)
    output_path = os.path.join(
        settings.REPORT_DIR,
        f"attendance_{admin.hostel.hostel_code}_{start}_{end}_{uuid.uuid4().hex[:8]}.pdf",
    )
    generate_attendance_pdf(
        output_path, admin.hostel.hostel_name, report,
        attendance_window=f"{settings.ATTENDANCE_WINDOW_START} - {settings.ATTENDANCE_WINDOW_END}",
    )
    with open(output_path, "rb") as f:
        pdf_bytes = f.read()
    try:
        os.remove(output_path)
    except OSError:
        pass
    return Response(content=pdf_bytes, media_type="application/pdf",
                     headers={"Content-Disposition": f"attachment; filename=attendance_{start}_{end}.pdf"})


@router.get("/attendance/csv")
def attendance_report_csv(period: str = "today", custom_start: Optional[str] = None,
                           custom_end: Optional[str] = None, department_id: Optional[int] = None,
                           year_id: Optional[int] = None, search: Optional[str] = None,
                           admin: Admin = Depends(get_current_admin),
                           db: Session = Depends(get_db)):
    start, end = _resolve(period, custom_start, custom_end)
    report = attendance_report.build_report(
        db, admin.hostel_id, start, end,
        department_id=department_id, year_id=year_id, search=search,
    )
    csv_bytes = generate_attendance_csv(report)
    return Response(content=csv_bytes, media_type="text/csv",
                     headers={"Content-Disposition": f"attachment; filename=attendance_{start}_{end}.csv"})


@router.get("/attendance/excel")
def attendance_report_excel(period: str = "today", custom_start: Optional[str] = None,
                             custom_end: Optional[str] = None, department_id: Optional[int] = None,
                             year_id: Optional[int] = None, search: Optional[str] = None,
                             admin: Admin = Depends(get_current_admin),
                             db: Session = Depends(get_db)):
    start, end = _resolve(period, custom_start, custom_end)
    report = attendance_report.build_report(
        db, admin.hostel_id, start, end,
        department_id=department_id, year_id=year_id, search=search,
    )
    excel_bytes = generate_attendance_excel(report)
    return Response(content=excel_bytes,
                     media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     headers={"Content-Disposition": f"attachment; filename=attendance_{start}_{end}.xlsx"})


@router.get("/rooms")
def room_report_json(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    rooms = room_service.list_rooms(db, admin.hostel_id)
    total_rooms = len(rooms)
    occupied_rooms = sum(1 for r in rooms if r["room_status"] == "PARTIALLY_FILLED" or r["room_status"] == "FULL")
    partially_filled = sum(1 for r in rooms if r["room_status"] == "PARTIALLY_FILLED")
    full_rooms = sum(1 for r in rooms if r["room_status"] == "FULL")
    available_rooms = sum(1 for r in rooms if r["room_status"] == "AVAILABLE")
    staff_rooms = sum(1 for r in rooms if r["staff_room"])
    total_capacity = sum(r["capacity"] for r in rooms if not r["staff_room"])
    occupied_beds = sum(r["occupied_count"] for r in rooms)
    return {
        "summary": {
            "total_rooms": total_rooms, "occupied_rooms": occupied_rooms, "partially_filled_rooms": partially_filled,
            "full_rooms": full_rooms, "available_rooms": available_rooms, "staff_rooms": staff_rooms,
            "total_capacity": total_capacity, "occupied_beds": occupied_beds,
            "available_beds": max(total_capacity - occupied_beds, 0),
        },
        "rooms": rooms,
    }


@router.get("/rooms/csv")
def room_report_csv(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    rooms = room_service.list_rooms(db, admin.hostel_id)
    csv_bytes = generate_room_report_csv(rooms)
    return Response(content=csv_bytes, media_type="text/csv",
                     headers={"Content-Disposition": "attachment; filename=room_report.csv"})
