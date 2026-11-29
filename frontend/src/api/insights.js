import { client } from './client';

export const adminDashboard = () => client.get('/api/v1/dashboard/admin').then((r) => r.data);
export const studentDashboard = () => client.get('/api/v1/dashboard/student').then((r) => r.data);

function buildAttendanceParams(period, customStart, customEnd, filters = {}) {
  const params = { period };
  if (period === 'custom' && customStart && customEnd) {
    params.custom_start = customStart;
    params.custom_end = customEnd;
  }
  if (filters.departmentId) params.department_id = filters.departmentId;
  if (filters.yearId) params.year_id = filters.yearId;
  if (filters.search && filters.search.trim()) params.search = filters.search.trim();
  return params;
}

export const attendanceReportJson = (period, customStart, customEnd, filters) =>
  client.get('/api/v1/reports/attendance', {
    params: buildAttendanceParams(period, customStart, customEnd, filters),
  }).then((r) => r.data);

export const roomReport = () => client.get('/api/v1/reports/rooms').then((r) => r.data);

// Report files need the Authorization header, so a plain <a href> won't
// work - fetch as a blob through the authenticated client, then trigger
// a browser download from an object URL.
export const downloadReportFile = async (format, period, customStart, customEnd, filename, filters) => {
  const path = `/api/v1/reports/attendance/${format}`;
  const response = await client.get(path, {
    params: buildAttendanceParams(period, customStart, customEnd, filters),
    responseType: 'blob',
  });
  const url = window.URL.createObjectURL(response.data);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename || `attendance_report.${format === 'excel' ? 'xlsx' : format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
};


export const listNotifications = (statusFilter) =>
  client.get('/api/v1/notifications', { params: statusFilter ? { status_filter: statusFilter } : {} })
    .then((r) => r.data);
export const runAbsenceCheck = (targetDate) =>
  client.post('/api/v1/notifications/absence-check', null, { params: targetDate ? { target_date: targetDate } : {} })
    .then((r) => r.data);
export const retryNotification = (id) => client.post(`/api/v1/notifications/${id}/retry`).then((r) => r.data);

export const listAuditLogs = (moduleFilter) =>
  client.get('/api/v1/audit-logs', { params: moduleFilter ? { module: moduleFilter } : {} }).then((r) => r.data);
