import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useAuth } from '../../context/AuthContext';
import { listRooms, createRoom } from '../../api/rooms';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';

const POLL_INTERVAL_MS = 8000;

function BellIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
      <path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </svg>
  );
}

export default function AdminRooms() {
  const { hostel } = useParams();
  const { session } = useAuth();
  const hostelLabel = session?.hostelCode === 'GIRLS' || hostel === 'girls' ? 'Girls Hostel' : 'Boys Hostel';
  const navigate = useNavigate();

  const [rooms, setRooms] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [showCreate, setShowCreate] = useState(false);
  const [search, setSearch] = useState('');
  const [filterMode, setFilterMode] = useState('all'); // 'all' | 'pending' | 'urgent'

  const fetchRooms = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const data = await listRooms();
      setRooms(data);
      setError(null);
    } catch (err) {
      if (!silent) {
        setError(err);
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, []);

  // Initial load + automatic background polling + focus/visibility refresh
  useEffect(() => {
    let active = true;

    const loadInitial = async () => {
      try {
        const data = await listRooms();
        if (active) {
          setRooms(data);
          setError(null);
        }
      } catch (err) {
        if (active) setError(err);
      } finally {
        if (active) setLoading(false);
      }
    };

    const refreshIfVisible = () => {
      if (document.visibilityState === 'visible') {
        fetchRooms(true);
      }
    };

    loadInitial();
    const timer = setInterval(refreshIfVisible, POLL_INTERVAL_MS);
    window.addEventListener('focus', refreshIfVisible);
    document.addEventListener('visibilitychange', refreshIfVisible);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener('focus', refreshIfVisible);
      document.removeEventListener('visibilitychange', refreshIfVisible);
    };
  }, [hostel, fetchRooms]);

  const allRooms = rooms || [];
  const totalRooms = allRooms.length;
  const roomsWithPending = allRooms.filter((r) => (r.pending_maintenance_count || 0) > 0).length;
  const roomsWithUrgent = allRooms.filter((r) => (r.urgent_maintenance_count || 0) > 0).length;
  const totalUnresolved = allRooms.reduce((sum, r) => sum + (r.pending_maintenance_count || 0), 0);

  const filtered = allRooms.filter((r) => {
    const matchesSearch = r.room_number.toLowerCase().includes(search.toLowerCase());
    if (!matchesSearch) return false;
    if (filterMode === 'pending') return (r.pending_maintenance_count || 0) > 0;
    if (filterMode === 'urgent') return (r.urgent_maintenance_count || 0) > 0;
    return true;
  });

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <div className="flex gap-8" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
          </div>
          <h1 className="section-title">Room Management</h1>
          <p className="section-sub">
            {rooms ? `${totalRooms} rooms · live maintenance counts` : 'Loading...'}
          </p>
        </div>

        <div className="filter-toolbar">
          <input
            className="input"
            placeholder="Search room number..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ width: 200 }}
          />
          <button type="button" className="btn btn-primary" onClick={() => setShowCreate(true)}>
            + New Room
          </button>
        </div>
      </div>

      {/* Compact Room & Maintenance Summary */}
      {rooms && (
        <>
          <div className="stat-grid mb-16">
            <div className="stat-card">
              <div className="stat-value">{totalRooms}</div>
              <div className="stat-label">Total Rooms</div>
            </div>
            <div className="stat-card">
              <div className="stat-value" style={roomsWithPending > 0 ? { color: '#f87171' } : undefined}>
                {roomsWithPending}
              </div>
              <div className="stat-label">Rooms with Pending Maintenance</div>
            </div>
            <div className="stat-card">
              <div className="stat-value" style={totalUnresolved > 0 ? { color: '#fbbf24' } : undefined}>
                {totalUnresolved}
              </div>
              <div className="stat-label">Total Unresolved Requests</div>
            </div>
          </div>

          <div className="flex flex-wrap gap-8 mb-16">
            <button
              type="button"
              className={`btn btn-sm ${filterMode === 'all' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setFilterMode('all')}
            >
              All Rooms ({totalRooms})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${filterMode === 'pending' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setFilterMode('pending')}
            >
              Pending Maintenance ({roomsWithPending})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${filterMode === 'urgent' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setFilterMode('urgent')}
            >
              Urgent Maintenance ({roomsWithUrgent})
            </button>
          </div>
        </>
      )}

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={() => fetchRooms(false)} />}

      {rooms && (
        filtered.length === 0 ? (
          <div className="card" style={{ textAlign: 'center', padding: 32 }}>
            <p className="text-secondary" style={{ marginBottom: 0 }}>
              No rooms match the selected filter or search.
            </p>
          </div>
        ) : (
          <div className="module-grid">
            {filtered.map((room) => {
              const pendingCount = room.pending_maintenance_count || 0;
              const urgentCount = room.urgent_maintenance_count || 0;
              return (
                <div
                  key={room.room_id}
                  className="module-card"
                  onClick={() => navigate(`/admin/${hostel}/rooms/${room.room_id}`)}
                >
                  <div className="room-card-header">
                    <div className="room-card-title-group">
                      <div className="card-title" style={{ marginBottom: 0 }}>
                        Room {room.room_number}
                      </div>
                      <Badge status={room.room_status} />
                    </div>

                    <button
                      type="button"
                      className={`room-bell-btn${pendingCount > 0 ? ' has-pending' : ''}`}
                      aria-label={
                        pendingCount > 0
                          ? `View ${pendingCount} pending maintenance requests for Room ${room.room_number}`
                          : `No pending maintenance requests for Room ${room.room_number}`
                      }
                      title={
                        pendingCount > 0
                          ? `${pendingCount} unresolved maintenance request${pendingCount === 1 ? '' : 's'} — click to view`
                          : 'View room maintenance section'
                      }
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/admin/${hostel}/rooms/${room.room_id}#maintenance`);
                      }}
                    >
                      <BellIcon />
                      {pendingCount > 0 && (
                        <span className="room-bell-count">{pendingCount}</span>
                      )}
                    </button>
                  </div>

                  {room.staff_room ? (
                    <p className="text-sm text-secondary">
                      Allocation {room.allocation_enabled ? 'enabled' : 'disabled'}
                    </p>
                  ) : (
                    <>
                      <div className="stat-value" style={{ fontSize: 20 }}>
                        {room.occupied_count} / {room.capacity}
                      </div>
                      <p className="text-sm text-secondary">
                        {room.available_count} available &middot; {room.occupancy_percentage}%
                      </p>
                    </>
                  )}

                  {pendingCount > 0 ? (
                    <p className="room-maint-note">
                      {pendingCount} pending maintenance request{pendingCount === 1 ? '' : 's'}
                      {urgentCount > 0 ? ` · ${urgentCount} urgent` : ''}
                    </p>
                  ) : (
                    <p className="room-maint-note clear">No pending maintenance</p>
                  )}

                  {(room.floor || room.block) && (
                    <p className="text-sm text-muted mt-6" style={{ marginBottom: 0 }}>
                      {[room.block, room.floor && `Floor ${room.floor}`].filter(Boolean).join(' \u00b7 ')}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )
      )}

      {showCreate && (
        <CreateRoomModal
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false);
            fetchRooms(true);
          }}
        />
      )}
    </AppLayout>
  );
}

function CreateRoomModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({
    room_number: '', floor: '', block: '', room_type: '', capacity: 6, staff_room: false,
  });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createRoom({ ...form, capacity: Number(form.capacity) });
      toast.success(`Room ${form.room_number} created.`);
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Create Room" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <div className="field">
            <label>Room Number</label>
            <input
              className="input"
              required
              value={form.room_number}
              onChange={(e) => setForm({ ...form, room_number: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Capacity</label>
            <input
              className="input"
              type="number"
              min={1}
              value={form.capacity}
              onChange={(e) => setForm({ ...form, capacity: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Floor</label>
            <input className="input" value={form.floor} onChange={(e) => setForm({ ...form, floor: e.target.value })} />
          </div>
          <div className="field">
            <label>Block</label>
            <input className="input" value={form.block} onChange={(e) => setForm({ ...form, block: e.target.value })} />
          </div>
          <div className="field">
            <label>Room Type</label>
            <input className="input" value={form.room_type} onChange={(e) => setForm({ ...form, room_type: e.target.value })} />
          </div>
          <div className="field">
            <label>Staff Room</label>
            <select
              className="input"
              value={form.staff_room ? 'yes' : 'no'}
              onChange={(e) => setForm({ ...form, staff_room: e.target.value === 'yes' })}
            >
              <option value="no">No</option>
              <option value="yes">Yes</option>
            </select>
          </div>
        </div>
        <button className="btn btn-primary btn-block mt-16" disabled={submitting}>
          {submitting ? 'Creating...' : 'Create Room'}
        </button>
      </form>
    </Modal>
  );
}
