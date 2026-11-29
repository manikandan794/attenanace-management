import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { getRoomDetails, updateRoom, deleteRoom, assignRoom, transferRoom } from '../../api/rooms';
import Badge from '../../components/Badge';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import StudentPicker from '../../components/StudentPicker';
import { useToast } from '../../context/ToastContext';
import { formatDate, formatDateTime } from '../../utils/dateTime';

export default function RoomDetail() {
  const { hostel, roomId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { data: room, loading, error, reload } = useApi(getRoomDetails.bind(null, roomId), [roomId]);
  const maintenanceSectionRef = useRef(null);
  const [maintenanceFocused, setMaintenanceFocused] = useState(false);
  const [showAssign, setShowAssign] = useState(false);
  const [showEdit, setShowEdit] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const toast = useToast();

  const wantsMaintenanceFocus =
    location.hash === '#maintenance' || new URLSearchParams(location.search).get('focus') === 'maintenance';

  useEffect(() => {
    if (!room || !wantsMaintenanceFocus || !maintenanceSectionRef.current) return undefined;
    maintenanceSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setMaintenanceFocused(true);
    const t = setTimeout(() => setMaintenanceFocused(false), 3500);
    return () => clearTimeout(t);
  }, [room, wantsMaintenanceFocus]);

  const toggleActive = async () => {
    try {
      await updateRoom(roomId, { active: !room.active });
      toast.success(room.active ? 'Room deactivated.' : 'Room activated.');
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleDelete = async () => {
    if (room.occupied_count > 0) {
      toast.error(`Cannot delete room ${room.room_number}: It currently has ${room.occupied_count} occupant(s). Please transfer them first.`);
      return;
    }
    if (!window.confirm(`Are you sure you want to delete Room ${room.room_number}? If historical records exist, it will be safely deactivated.`)) {
      return;
    }
    setDeleting(true);
    try {
      const res = await deleteRoom(roomId);
      toast.success(res.message || 'Room processed.');
      navigate(`/admin/${hostel}/rooms`);
    } catch (err) {
      toast.error(err.message || 'Failed to delete room.');
      setDeleting(false);
    }
  };

  if (loading) return <AppLayout><LoadingBox /></AppLayout>;
  if (error) return <AppLayout><ErrorBox error={error} onRetry={reload} /></AppLayout>;

  return (
    <AppLayout>
      <Link to={`/admin/${hostel}/rooms`} className="text-sm text-secondary">&larr; All rooms</Link>
      <div className="flex-between flex-wrap gap-16 mt-8 mb-16">
        <div>
          <h1 className="section-title">Room {room.room_number} <Badge status={room.room_status} /></h1>
          <p className="section-sub">
            {[room.block, room.floor && `Floor ${room.floor}`, room.room_type].filter(Boolean).join(' \u00b7 ') || 'No additional details set'}
          </p>
        </div>
        <div className="flex flex-wrap gap-8">
          {!room.staff_room && <button className="btn btn-primary btn-sm" onClick={() => setShowAssign(true)}>Assign / Transfer</button>}
          <button className="btn btn-secondary btn-sm" onClick={() => setShowEdit(true)}>Edit Room</button>
          <button className="btn btn-secondary btn-sm" onClick={toggleActive}>{room.active ? 'Deactivate' : 'Activate'}</button>
          <button
            className="btn btn-secondary btn-sm"
            style={{ color: '#ef4444' }}
            disabled={deleting}
            onClick={handleDelete}
          >
            {deleting ? 'Deleting...' : 'Delete Room'}
          </button>
        </div>
      </div>


      <div className="stat-grid mb-24">
        <div className="stat-card"><div className="stat-value">{room.occupied_count}</div><div className="stat-label">Occupied</div></div>
        <div className="stat-card"><div className="stat-value">{room.capacity}</div><div className="stat-label">Capacity</div></div>
        <div className="stat-card"><div className="stat-value">{room.available_count}</div><div className="stat-label">Available</div></div>
        <div className="stat-card"><div className="stat-value">{room.allocation_enabled ? 'Enabled' : 'Disabled'}</div><div className="stat-label">Allocation</div></div>
      </div>

      <div className="card mb-24">
        <div className="card-title">Current Occupants</div>
        <DataTable
          emptyLabel="No students currently assigned."
          columns={[{ key: 'register_number', label: 'Register Number' }, { key: 'name', label: 'Name' }]}
          rows={room.occupants}
          rowKey="student_pk"
        />
      </div>

      <div className="card mb-24">
        <div className="card-title">Inventory</div>
        <DataTable
          emptyLabel="No inventory items recorded for this room."
          columns={[
            { key: 'requirement', label: 'Item' }, { key: 'quantity', label: 'Qty' },
            { key: 'condition', label: 'Condition', render: (r) => <Badge status={r.condition === 'Working' ? 'APPROVED' : 'REJECTED'}>{r.condition}</Badge> },
            { key: 'remarks', label: 'Remarks' },
          ]}
          rows={room.inventory.map((it, i) => ({ ...it, id: i }))}
        />
      </div>

      <div
        id="maintenance"
        ref={maintenanceSectionRef}
        className={`card mb-24${maintenanceFocused ? ' room-maint-section-focused' : ''}`}
      >
        <div className="flex-between flex-wrap gap-8 mb-12">
          <div className="card-title" style={{ marginBottom: 0 }}>
            Maintenance &amp; Repairs
          </div>
          {(room.open_maintenance_count || 0) > 0 && (
            <span className="badge badge-danger">
              {room.open_maintenance_count} unresolved
              {room.urgent_maintenance_count > 0 ? ` (${room.urgent_maintenance_count} urgent)` : ''}
            </span>
          )}
        </div>
        <DataTable
          emptyLabel="No maintenance requests recorded for this room."
          columns={[
            {
              key: 'issue',
              label: 'Issue',
              render: (r) => {
                const isUnresolved = r.status === 'OPEN' || r.status === 'IN_PROGRESS';
                return (
                  <span className={isUnresolved ? 'room-maint-issue-unresolved' : undefined}>
                    {r.issue}
                  </span>
                );
              },
            },
            {
              key: 'priority',
              label: 'Priority',
              render: (r) => (
                <Badge
                  status={
                    r.priority === 'Urgent'
                      ? 'REJECTED'
                      : r.priority === 'High'
                      ? 'PENDING'
                      : 'NEUTRAL'
                  }
                >
                  {r.priority}
                </Badge>
              ),
            },
            { key: 'status', label: 'Status', render: (r) => <Badge status={r.status} /> },
            { key: 'assigned_to', label: 'Assigned To', render: (r) => r.assigned_to || '-' },
            { key: 'cost', label: 'Cost', render: (r) => (r.cost ? `\u20B9${r.cost}` : '-') },
            { key: 'created_at', label: 'Reported', render: (r) => formatDate(r.created_at) },
          ]}
          rows={room.maintenance_requests || []}
          rowKey="id"
        />
      </div>

      <div className="card">
        <div className="card-title">Transfer History</div>
        <DataTable
          emptyLabel="No transfers recorded for this room."
          columns={[
            { key: 'register_number', label: 'Register Number' },
            { key: 'from_room_id', label: 'From Room' },
            { key: 'to_room_id', label: 'To Room' },
            { key: 'reason', label: 'Reason' },
            { key: 'at', label: 'Date', render: (r) => formatDateTime(r.at) },
          ]}
          rows={room.transfer_history.map((t, i) => ({ ...t, id: i }))}
        />
      </div>

      {showAssign && (
        <AssignModal room={room} onClose={() => setShowAssign(false)} onDone={() => { setShowAssign(false); reload(); }} />
      )}

      {showEdit && (
        <EditRoomModal
          room={room}
          onClose={() => setShowEdit(false)}
          onUpdated={() => {
            setShowEdit(false);
            reload();
          }}
        />
      )}
    </AppLayout>
  );
}


function AssignModal({ room, onClose, onDone }) {
  const toast = useToast();
  const [student, setStudent] = useState(null);
  const [reason, setReason] = useState('');
  const [mode, setMode] = useState('assign');
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (!student) {
      toast.error('Search and select a student first.');
      return;
    }
    setSubmitting(true);
    try {
      if (mode === 'assign') {
        await assignRoom(student.student_pk, Number(room.room_id));
        toast.success(`${student.register_number} assigned to this room.`);
      } else {
        await transferRoom(student.student_pk, Number(room.room_id), reason);
        toast.success(`${student.register_number} transferred to this room.`);
      }
      onDone();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Assign to Room ${room.room_number}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Action</label>
          <select className="input" value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="assign">New assignment (student has no room yet)</option>
            <option value="transfer">Transfer (student already has a room)</option>
          </select>
        </div>
        <div className="field">
          <label>Student</label>
          <StudentPicker onSelect={setStudent} />
        </div>
        {mode === 'transfer' && (
          <div className="field">
            <label>Reason</label>
            <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
        )}
        <button className="btn btn-primary btn-block" disabled={submitting || !student}>
          {submitting ? 'Saving...' : 'Confirm'}
        </button>
      </form>
    </Modal>
  );
}

function EditRoomModal({ room, onClose, onUpdated }) {
  const toast = useToast();
  const [form, setForm] = useState({
    room_number: room.room_number || '',
    floor: room.floor || '',
    block: room.block || '',
    room_type: room.room_type || '',
    capacity: room.capacity || 6,
    staff_room: room.staff_room || false,
    allocation_enabled: room.allocation_enabled !== false,
  });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await updateRoom(room.room_id, {
        room_number: form.room_number,
        floor: form.floor || null,
        block: form.block || null,
        room_type: form.room_type || null,
        capacity: Number(form.capacity),
        staff_room: form.staff_room,
        allocation_enabled: form.allocation_enabled,
      });
      toast.success(`Room ${form.room_number} updated.`);
      onUpdated();
    } catch (err) {
      toast.error(err.message || 'Failed to update room.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Edit Room ${room.room_number}`} onClose={onClose}>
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
              min="1"
              max="20"
              required
              value={form.capacity}
              onChange={(e) => setForm({ ...form, capacity: e.target.value })}
            />
          </div>
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Block</label>
            <input
              className="input"
              value={form.block}
              onChange={(e) => setForm({ ...form, block: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Floor</label>
            <input
              className="input"
              value={form.floor}
              onChange={(e) => setForm({ ...form, floor: e.target.value })}
            />
          </div>
        </div>
        <div className="field">
          <label>Room Type</label>
          <input
            className="input"
            placeholder="e.g. AC / Non-AC / Deluxe"
            value={form.room_type}
            onChange={(e) => setForm({ ...form, room_type: e.target.value })}
          />
        </div>
        <div className="form-grid mb-16">
          <div className="field">
            <label className="flex gap-8" style={{ alignItems: 'center', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={form.staff_room}
                onChange={(e) => setForm({ ...form, staff_room: e.target.checked })}
              />
              <span>Staff Room</span>
            </label>
          </div>
          <div className="field">
            <label className="flex gap-8" style={{ alignItems: 'center', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={form.allocation_enabled}
                onChange={(e) => setForm({ ...form, allocation_enabled: e.target.checked })}
              />
              <span>Allocation Enabled</span>
            </label>
          </div>
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : 'Save Changes'}
        </button>
      </form>
    </Modal>
  );
}

