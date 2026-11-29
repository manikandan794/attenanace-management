import { useNavigate, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { adminDashboard } from '../../api/insights';

const MODULES = [
  { to: 'attendance', icon: '\u{1F4F7}', title: 'Hostel Attendance', desc: 'Face recognition attendance & extra mode' },
  { to: 'rooms', icon: '\u{1F6CF}\uFE0F', title: 'Room Management', desc: 'Occupancy, allocation, transfers' },
  { to: 'inventory', icon: '\u{1F5C4}\uFE0F', title: 'Room Inventory', desc: 'Requirements & per-room stock' },
  { to: 'mess', icon: '\u{1F37D}\uFE0F', title: 'Mess Management', desc: 'Meal periods & face-based mess log' },
  { to: 'complaints', icon: '\u{1F527}', title: 'Complaints & Maintenance', desc: 'Track and resolve issues' },
  { to: 'announcements', icon: '\u{1F4E2}', title: 'Announcements', desc: 'Hostel-wide notices' },
];

export default function AdminDashboard() {
  const { hostel } = useParams();
  const navigate = useNavigate();
  const { data, loading, error, reload } = useApi(adminDashboard, [hostel]);

  return (
    <AppLayout>
      <h1 className="section-title">Admin Dashboard</h1>
      <p className="section-sub">Overview of today's hostel activity.</p>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="stat-grid mb-16" style={{ marginBottom: 28 }}>
          <Stat label="Total Students" value={data.overall.total_students} />
          <Stat label="Present Today" value={data.overall.present} tone="success" />
          <Stat label="Absent Today" value={data.overall.absent} tone="danger" />
          <Stat label="Attendance %" value={`${data.overall.attendance_percentage}%`} />
          <Stat label="Rooms" value={data.overall.room_count} />
          <Stat label="Occupied Beds" value={data.overall.occupied_beds} />
          <Stat label="Available Beds" value={data.overall.available_beds} />
          <Stat label="Open Complaints" value={data.overall.open_complaints} tone="warning" />
          <Stat label="Pending Leave" value={data.overall.pending_leave} tone="warning" />
          <Stat label="Pending Gate Passes" value={data.overall.pending_gate_passes} tone="warning" />
        </div>
      )}

      <h2 className="section-title" style={{ fontSize: 16 }}>Modules</h2>
      <div className="module-grid mt-16">
        {MODULES.map((m) => (
          <div key={m.to} className="module-card" onClick={() => navigate(`/admin/${hostel}/${m.to}`)}>
            <div className="module-card-icon" style={{ fontSize: 20 }}>{m.icon}</div>
            <div className="card-title">{m.title}</div>
            <div className="card-subtitle">{m.desc}</div>
          </div>
        ))}
      </div>

      <p className="text-sm text-secondary mt-24">
        Leave, Gate Passes, Visitors, Room Transfer, Reports and Audit Log are available from the navigation bar above.
      </p>
    </AppLayout>
  );
}

function Stat({ label, value, tone }) {
  return (
    <div className="stat-card">
      <div className="stat-value" style={tone ? { color: `var(--${tone})` } : undefined}>{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}
