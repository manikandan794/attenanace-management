import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { EmptyBox, ErrorBox, LoadingBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { attendanceReportJson, downloadReportFile, roomReport } from '../../api/insights';
import DataTable from '../../components/DataTable';
import { useToast } from '../../context/ToastContext';

const PERIODS = [
  { value: 'today', label: 'Today' },
  { value: 'week', label: 'Last 7 Days' },
  { value: 'month', label: 'This Month' },
  { value: 'previous_month', label: 'Previous Month' },
  { value: '2_months_ago', label: '2 Months Ago' },
  { value: '3_months_ago', label: '3 Months Ago' },
  { value: '4_months_ago', label: '4 Months Ago' },
  { value: 'custom', label: 'Custom Range' },
];

const YEAR_PAGE_SIZE = 25;

function YearAttendanceSection({ yearGroup }) {
  const [page, setPage] = useState(1);
  const students = yearGroup.students || [];
  const totalPages = Math.max(Math.ceil(students.length / YEAR_PAGE_SIZE), 1);
  const safePage = Math.min(page, totalPages);
  const slice = students.slice((safePage - 1) * YEAR_PAGE_SIZE, safePage * YEAR_PAGE_SIZE);
  const ys = yearGroup.summary || {};

  return (
    <div className="rpt-year-section">
      <div className="rpt-year-header">
        <div>
          <strong style={{ fontSize: 14 }}>{yearGroup.year}</strong>
          <span className="text-sm text-secondary" style={{ marginLeft: 10 }}>
            {ys.total_students ?? students.length} students
          </span>
        </div>
        <div className="flex flex-wrap gap-8 text-sm">
          <span className="badge badge-success">Present-Days: {ys.present_days ?? 0}</span>
          <span className="badge badge-danger">Absent-Days: {ys.absent_days ?? 0}</span>
          <span className="badge badge-info">{ys.percentage ?? 0}%</span>
        </div>
      </div>

      <DataTable
        emptyLabel="No students in this academic year."
        rowKey="student_pk"
        rows={slice}
        columns={[
          { key: 'serial_no', label: '#' },
          { key: 'register_number', label: 'Register No' },
          { key: 'name', label: 'Student Name' },
          { key: 'year', label: 'Academic Year' },
          { key: 'department', label: 'Department' },
          { key: 'room', label: 'Room' },
          { key: 'present_days', label: 'Present Days' },
          { key: 'absent_days', label: 'Absent Days' },
          { key: 'applicable_days', label: 'Applicable Days' },
          { key: 'percentage', label: '%', render: (r) => `${r.percentage}%` },
        ]}
      />

      {totalPages > 1 && (
        <div className="rpt-pagination">
          <span>
            Showing {(safePage - 1) * YEAR_PAGE_SIZE + 1}–{Math.min(safePage * YEAR_PAGE_SIZE, students.length)} of {students.length}
          </span>
          <div className="flex gap-8">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Prev
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function AdminReportsInner({ hostel }) {
  const [period, setPeriod] = useState('today');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [departmentId, setDepartmentId] = useState('');
  const [yearId, setYearId] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [collapsedDepts, setCollapsedDepts] = useState({});
  const [downloading, setDownloading] = useState(null);
  const [tab, setTab] = useState('attendance');
  const toast = useToast();

  useEffect(() => {
    const timer = setTimeout(() => setSearchQuery(searchInput.trim()), 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const isCustom = period === 'custom';
  const hasCustomDates = Boolean(customStart && customEnd);
  const customIncomplete = isCustom && (!customStart || !customEnd);
  const customInvalidRange = isCustom && customStart && customEnd && customStart > customEnd;

  const validationMessage = customIncomplete
    ? 'Please select both start date and end date.'
    : customInvalidRange
    ? 'Start date cannot be after end date.'
    : null;

  const shouldFetchAttendance = tab === 'attendance' && (!isCustom || (hasCustomDates && !customInvalidRange));
  const activeFilters = { departmentId, yearId, search: searchQuery };

  const { data, loading, error, reload } = useApi(
    () => {
      if (!shouldFetchAttendance) return null;
      return attendanceReportJson(
        period,
        isCustom ? customStart : undefined,
        isCustom ? customEnd : undefined,
        activeFilters,
      );
    },
    [hostel, period, customStart, customEnd, departmentId, yearId, searchQuery, tab === 'attendance'],
  );
  const rooms = useApi(roomReport, [hostel, tab === 'rooms']);

  const toggleDept = (key) => {
    setCollapsedDepts((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const expandAll = (open) => {
    if (open) {
      setCollapsedDepts({});
      return;
    }
    const next = {};
    (data?.grouped_students || []).forEach((g) => {
      next[String(g.department_id ?? g.department)] = true;
    });
    setCollapsedDepts(next);
  };

  const download = async (format) => {
    if (validationMessage) {
      toast.error(validationMessage);
      return;
    }
    setDownloading(format);
    try {
      const args = isCustom ? [period, customStart, customEnd] : [period, undefined, undefined];
      await downloadReportFile(
        format,
        ...args,
        `attendance_${period}.${format === 'excel' ? 'xlsx' : format}`,
        activeFilters,
      );
    } catch {
      toast.error('Could not generate the report file.');
    } finally {
      setDownloading(null);
    }
  };

  const deptOptions = data?.filter_options?.departments || [];
  const yearOptions = data?.filter_options?.years || [];
  const grouped = data?.grouped_students || [];
  const hasFiltersActive = Boolean(departmentId || yearId || searchQuery);

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-12 mb-16">
        <div>
          <h1 className="section-title">Reports</h1>
          <p className="section-sub" style={{ marginBottom: 0 }}>
            Department-wise &amp; year-wise attendance summaries, hierarchical student breakdowns, and room occupancy.
          </p>
        </div>
        {tab === 'attendance' && data?.period && (
          <div className="rpt-period-pill">
            <span>Date Range:</span>
            <strong style={{ color: 'var(--text-primary)' }}>
              {data.period.start} to {data.period.end}
            </strong>
            <span>({data.period.applicable_days ?? 0} applicable day{(data.period.applicable_days ?? 0) === 1 ? '' : 's'})</span>
          </div>
        )}
      </div>

      <div className="auth-tabs mb-16" style={{ maxWidth: 320 }}>
        <div className={`auth-tab ${tab === 'attendance' ? 'active' : ''}`} onClick={() => setTab('attendance')}>
          Attendance
        </div>
        <div className={`auth-tab ${tab === 'rooms' ? 'active' : ''}`} onClick={() => setTab('rooms')}>
          Rooms
        </div>
      </div>

      {tab === 'attendance' && (
        <>
          <div className="card mb-16">
            <div className="rpt-filter-grid">
              <div className="field" style={{ marginBottom: 0 }}>
                <label>Period</label>
                <select className="input" value={period} onChange={(e) => setPeriod(e.target.value)}>
                  {PERIODS.map((p) => (
                    <option key={p.value} value={p.value}>{p.label}</option>
                  ))}
                </select>
              </div>

              {period === 'custom' && (
                <>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label>Start Date</label>
                    <input className="input" type="date" value={customStart} onChange={(e) => setCustomStart(e.target.value)} />
                  </div>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label>End Date</label>
                    <input className="input" type="date" value={customEnd} onChange={(e) => setCustomEnd(e.target.value)} />
                  </div>
                </>
              )}

              <div className="field" style={{ marginBottom: 0 }}>
                <label>Department</label>
                <select className="input" value={departmentId} onChange={(e) => setDepartmentId(e.target.value)}>
                  <option value="">All Departments</option>
                  {deptOptions.map((d) => (
                    <option key={d.id} value={d.id}>{d.name}</option>
                  ))}
                </select>
              </div>

              <div className="field" style={{ marginBottom: 0 }}>
                <label>Academic Year</label>
                <select className="input" value={yearId} onChange={(e) => setYearId(e.target.value)}>
                  <option value="">All Years</option>
                  {yearOptions.map((y) => (
                    <option key={y.id} value={y.id}>{y.label}</option>
                  ))}
                </select>
              </div>

              <div className="field" style={{ marginBottom: 0 }}>
                <label>Search Student</label>
                <input
                  className="input"
                  placeholder="Name or Register No..."
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-8 mt-16" style={{ alignItems: 'center', justifyContent: 'space-between' }}>
              <div className="flex flex-wrap gap-8">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={Boolean(validationMessage) || Boolean(downloading)}
                  onClick={() => download('pdf')}
                >
                  {downloading === 'pdf' ? 'Generating PDF...' : 'Download PDF'}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={Boolean(validationMessage) || Boolean(downloading)}
                  onClick={() => download('csv')}
                >
                  {downloading === 'csv' ? 'Exporting CSV...' : 'Download CSV'}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={Boolean(validationMessage) || Boolean(downloading)}
                  onClick={() => download('excel')}
                >
                  {downloading === 'excel' ? 'Exporting Excel...' : 'Download Excel'}
                </button>
              </div>

              {hasFiltersActive && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => {
                    setDepartmentId('');
                    setYearId('');
                    setSearchInput('');
                    setSearchQuery('');
                  }}
                >
                  Clear Filters
                </button>
              )}
            </div>

            {validationMessage && (
              <div
                style={{
                  color: 'var(--warning)',
                  fontSize: '13px',
                  fontWeight: 500,
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  marginTop: '12px',
                }}
              >
                <span>⚠</span>
                <span>{validationMessage}</span>
              </div>
            )}
          </div>

          {loading && <LoadingBox />}
          {error && <ErrorBox error={error} onRetry={reload} />}
          {data && (
            <>
              <div className="stat-grid mb-24">
                <div className="stat-card"><div className="stat-value">{data.overall.total_students}</div><div className="stat-label">Students</div></div>
                <div className="stat-card"><div className="stat-value">{data.overall.present_days}</div><div className="stat-label">Present-Days</div></div>
                <div className="stat-card"><div className="stat-value">{data.overall.absent_days}</div><div className="stat-label">Absent-Days</div></div>
                <div className="stat-card"><div className="stat-value">{data.overall.percentage}%</div><div className="stat-label">Percentage</div></div>
              </div>

              {data.year_wise.length > 0 && (
                <div className="card mb-24">
                  <div className="card-title">Year-wise Summary</div>
                  <DataTable
                    columns={[
                      { key: 'year', label: 'Year' },
                      { key: 'total_students', label: 'Students' },
                      { key: 'present_days', label: 'Present' },
                      { key: 'absent_days', label: 'Absent' },
                      { key: 'percentage', label: '%', render: (r) => `${r.percentage}%` },
                    ]}
                    rows={data.year_wise.map((r, i) => ({ ...r, id: i }))}
                  />
                </div>
              )}

              {data.department_wise.length > 0 && (
                <div className="card mb-24">
                  <div className="card-title">Department-wise Summary</div>
                  <DataTable
                    columns={[
                      { key: 'department', label: 'Department' },
                      { key: 'total_students', label: 'Students' },
                      { key: 'present_days', label: 'Present' },
                      { key: 'absent_days', label: 'Absent' },
                      { key: 'percentage', label: '%', render: (r) => `${r.percentage}%` },
                    ]}
                    rows={data.department_wise.map((r, i) => ({ ...r, id: i }))}
                  />
                </div>
              )}

              <div className="flex-between flex-wrap gap-12 mb-12">
                <div>
                  <h2 className="card-title" style={{ fontSize: 16 }}>
                    Department-wise &amp; Year-wise Student Attendance ({data.students.length})
                  </h2>
                  <p className="text-sm text-secondary" style={{ margin: 0 }}>
                    Ordered alphabetically by Department, ascending Academic Year (1st–4th), and Student Name.
                  </p>
                </div>
                {grouped.length > 1 && (
                  <div className="flex gap-8">
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => expandAll(true)}>
                      Expand All
                    </button>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => expandAll(false)}>
                      Collapse All
                    </button>
                  </div>
                )}
              </div>

              {grouped.length === 0 ? (
                <div className="card">
                  <EmptyBox label="No students match the selected period and filters." />
                </div>
              ) : (
                grouped.map((deptGroup) => {
                  const deptKey = String(deptGroup.department_id ?? deptGroup.department);
                  const isOpen = !collapsedDepts[deptKey];
                  const ds = deptGroup.summary || {};

                  return (
                    <section key={deptKey} className="rpt-dept-card">
                      <button
                        type="button"
                        className="rpt-dept-header"
                        aria-expanded={isOpen}
                        onClick={() => toggleDept(deptKey)}
                      >
                        <div>
                          <div style={{ fontSize: 15, fontWeight: 800 }}>
                            {isOpen ? '▾' : '▸'} {deptGroup.department}
                          </div>
                          <div className="text-sm text-secondary">
                            {ds.total_students ?? 0} students &middot; {(deptGroup.years || []).length} academic year(s)
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-8">
                          <span className="badge badge-success">Present: {ds.present_days ?? 0}</span>
                          <span className="badge badge-danger">Absent: {ds.absent_days ?? 0}</span>
                          <span className="badge badge-info">{ds.percentage ?? 0}%</span>
                        </div>
                      </button>

                      {isOpen && (
                        <div className="rpt-dept-body">
                          {(deptGroup.years || []).map((yearGroup) => (
                            <YearAttendanceSection
                              key={`${deptKey}-${yearGroup.year_id ?? yearGroup.year}-${(yearGroup.students || []).length}`}
                              yearGroup={yearGroup}
                            />
                          ))}
                        </div>
                      )}
                    </section>
                  );
                })
              )}
            </>
          )}
        </>
      )}

      {tab === 'rooms' && (
        <>
          {rooms.loading && <LoadingBox />}
          {rooms.error && <ErrorBox error={rooms.error} onRetry={rooms.reload} />}
          {rooms.data && (
            <>
              <div className="stat-grid mb-24">
                {Object.entries(rooms.data.summary).map(([key, value]) => (
                  <div className="stat-card" key={key}>
                    <div className="stat-value">{value}</div>
                    <div className="stat-label">{key.replace(/_/g, ' ')}</div>
                  </div>
                ))}
              </div>
              <div className="card">
                <DataTable
                  columns={[
                    { key: 'room_number', label: 'Room' },
                    { key: 'capacity', label: 'Capacity' },
                    { key: 'occupied_count', label: 'Occupied' },
                    { key: 'available_count', label: 'Available' },
                    { key: 'room_status', label: 'Status' },
                  ]}
                  rows={rooms.data.rooms}
                  rowKey="room_id"
                />
              </div>
            </>
          )}
        </>
      )}
    </AppLayout>
  );
}

export default function AdminReports() {
  const { hostel } = useParams();
  return <AdminReportsInner key={hostel} hostel={hostel} />;
}
