from app.models.base import Base  # noqa: F401
from app.models.hostel import Hostel, HostelType  # noqa: F401
from app.models.admin import Admin  # noqa: F401
from app.models.department import Department, AcademicYear  # noqa: F401
from app.models.room import Room  # noqa: F401
from app.models.student import Student, StudentCredential  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.system_settings import SystemSetting  # noqa: F401
from app.models.attendance import FaceProfile, Attendance  # noqa: F401
from app.models.extra_attendance import ExtraAttendanceWindow  # noqa: F401
from app.models.room import RoomTransfer  # noqa: F401  (Room already imported above)
from app.models.room_inventory import RoomRequirement, RoomRequirementItem  # noqa: F401
from app.models.mess import MessMeal, MessTransaction, MessOverrideWindow  # noqa: F401
from app.models.complaint import ComplaintCategory, Complaint, ComplaintStatus  # noqa: F401
from app.models.maintenance import MaintenanceRequest, MaintenanceStatus  # noqa: F401
from app.models.leave_gatepass import LeaveRequest, GatePass, RequestStatus  # noqa: F401
from app.models.visitor_announcement import Visitor, Announcement  # noqa: F401
from app.models.notification import Notification, NotificationStatus  # noqa: F401
from app.models.registration import (  # noqa: F401
    RegistrationLink, PendingRegistration, PendingRegistrationStatus,
)

__all__ = [
    "Base", "Hostel", "HostelType", "Admin", "Department", "AcademicYear",
    "Room", "Student", "StudentCredential", "AuditLog", "SystemSetting",
    "FaceProfile", "Attendance", "ExtraAttendanceWindow",
    "RoomTransfer", "RoomRequirement", "RoomRequirementItem",
    "MessMeal", "MessTransaction", "MessOverrideWindow",
    "ComplaintCategory", "Complaint", "ComplaintStatus",
    "MaintenanceRequest", "MaintenanceStatus",
    "LeaveRequest", "GatePass", "RequestStatus",
    "Visitor", "Announcement",
    "Notification", "NotificationStatus",
    "RegistrationLink", "PendingRegistration", "PendingRegistrationStatus",
]
