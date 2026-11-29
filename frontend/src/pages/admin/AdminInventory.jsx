import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { useAuth } from '../../context/AuthContext';
import {
  getInventoryDashboard,
  getInventoryHistory,
  listRequirements,
  createRequirement,
  updateRequirement,
  deleteRequirement,
  createRoom,
  bulkApplyInventory,
} from '../../api/rooms';
import { InventoryItemIcon } from '../../components/inventory/InventoryIcons';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

const STANDARD_TEMPLATE_ITEMS = [
  { item_name: 'Fan', quantity: 3, condition: 'Working', remarks: '' },
  { item_name: 'Light', quantity: 4, condition: 'Working', remarks: '' },
  { item_name: 'Cot', quantity: 6, condition: 'Working', remarks: '' },
  { item_name: 'Bench', quantity: 2, condition: 'Working', remarks: '' },
];

const SUGGESTED_EQUIPMENT = [
  'Fan',
  'Light',
  'Cot',
  'Bench',
  'Chair',
  'Table',
  'Water Heater',
  'Cupboard',
  'Switchboard',
  'Cleaning Tools',
];

const CONDITION_OPTIONS = ['Working', 'Damaged', 'Under Repair', 'Not Working'];

export default function AdminInventory() {
  const { hostel } = useParams();
  const { session } = useAuth();
  const hostelLabel = session?.hostelCode === 'GIRLS' || hostel === 'girls' ? 'Girls Hostel' : 'Boys Hostel';
  const navigate = useNavigate();
  const toast = useToast();

  const [tab, setTab] = useState('rooms'); // 'rooms' | 'history' | 'types'
  const [search, setSearch] = useState('');
  const [showAddRoom, setShowAddRoom] = useState(false);
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [showNewType, setShowNewType] = useState(false);
  const [editTypeTarget, setEditTypeTarget] = useState(null);

  const dashboard = useApi(getInventoryDashboard, [hostel]);
  const requirements = useApi(listRequirements, [hostel]);
  const history = useApi(() => getInventoryHistory(), [hostel, tab]);

  const reloadAll = () => {
    dashboard.reload();
    requirements.reload();
    if (tab === 'history') history.reload();
  };

  const rooms = dashboard.data?.rooms || [];
  const summary = dashboard.data?.summary || {
    total_rooms: 0,
    total_quantity: 0,
    working_quantity: 0,
    damaged_quantity: 0,
    under_repair_quantity: 0,
  };

  const filteredRooms = rooms.filter((r) =>
    r.room_number.toLowerCase().includes(search.trim().toLowerCase())
  );

  const handleDeleteType = async (req) => {
    if (!window.confirm(`Are you sure you want to archive equipment type "${req.name}"?`)) return;
    try {
      await deleteRequirement(req.id);
      toast.success(`Equipment type "${req.name}" archived.`);
      requirements.reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <div className="flex gap-8" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
            <span className="badge badge-neutral">Room-Based Stock</span>
          </div>
          <h1 className="section-title">Room Inventory Management</h1>
          <p className="section-sub">
            Track room-wise equipment, custom items, mixed conditions, bulk templates, and audit history.
          </p>
        </div>

        <div className="filter-toolbar">
          {tab === 'rooms' && (
            <input
              className="input"
              placeholder="Search room number..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: 190 }}
            />
          )}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setShowBulkModal(true)}
            disabled={rooms.length === 0}
          >
            + Bulk Entry / Template
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setShowAddRoom(true)}>
            + Add Room
          </button>
        </div>
      </div>

      {/* Dashboard Summary Cards */}
      <div className="inv-stat-grid mb-16">
        <div className="stat-card">
          <div className="stat-value">{summary.total_rooms}</div>
          <div className="stat-label">Total Rooms</div>
        </div>
        <div className="stat-card">
          <div className="stat-value">{summary.total_quantity}</div>
          <div className="stat-label">Total Inventory Quantity</div>
        </div>
        <div className="stat-card">
          <div className="stat-value inv-stat-val-green">{summary.working_quantity}</div>
          <div className="stat-label">Working Items</div>
        </div>
        <div className="stat-card">
          <div className="stat-value inv-stat-val-red">{summary.damaged_quantity}</div>
          <div className="stat-label">Damaged / Not Working</div>
        </div>
        <div className="stat-card">
          <div className="stat-value inv-stat-val-orange">{summary.under_repair_quantity}</div>
          <div className="stat-label">Items Under Repair</div>
        </div>
      </div>

      {/* View Switch Tabs */}
      <div className="flex-between flex-wrap gap-12 mb-16">
        <div className="auth-tabs" style={{ maxWidth: 460, margin: 0 }}>
          <div
            className={`auth-tab ${tab === 'rooms' ? 'active' : ''}`}
            onClick={() => setTab('rooms')}
          >
            Rooms ({rooms.length})
          </div>
          <div
            className={`auth-tab ${tab === 'history' ? 'active' : ''}`}
            onClick={() => setTab('history')}
          >
            Update History
          </div>
          <div
            className={`auth-tab ${tab === 'types' ? 'active' : ''}`}
            onClick={() => setTab('types')}
          >
            Equipment Types ({(requirements.data || []).filter((r) => r.active !== false).length})
          </div>
        </div>

        {tab === 'types' && (
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowNewType(true)}>
            + New Equipment Type
          </button>
        )}
      </div>

      {tab === 'rooms' && (
        <>
          {dashboard.loading && <LoadingBox />}
          {dashboard.error && <ErrorBox error={dashboard.error} onRetry={dashboard.reload} />}
          {dashboard.data && (
            filteredRooms.length === 0 ? (
              <div className="card" style={{ textAlign: 'center', padding: 32 }}>
                <p className="text-secondary" style={{ marginBottom: 12 }}>
                  {rooms.length === 0
                    ? 'No rooms created in this hostel yet.'
                    : `No rooms match "${search}".`}
                </p>
                {rooms.length === 0 && (
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowAddRoom(true)}>
                    + Add First Room
                  </button>
                )}
              </div>
            ) : (
              <div className="module-grid">
                {filteredRooms.map((room) => (
                  <div
                    key={room.room_id}
                    className="module-card"
                    style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}
                    onClick={() => navigate(`/admin/${hostel}/inventory/rooms/${room.room_id}`)}
                  >
                    <div>
                      <div className="flex-between gap-8 mb-8">
                        <div>
                          <div className="card-title" style={{ marginBottom: 4 }}>
                            Room {room.room_number}
                          </div>
                          <div className="flex flex-wrap gap-6">
                            {room.staff_room ? (
                              <Badge status="STAFF_ROOM" />
                            ) : (
                              <span className="badge badge-neutral">
                                Cap {room.occupied_count}/{room.capacity}
                              </span>
                            )}
                            {room.damaged_quantity > 0 && (
                              <span className="inv-cond-badge damaged">
                                {room.damaged_quantity} Damaged
                              </span>
                            )}
                            {room.under_repair_quantity > 0 && (
                              <span className="inv-cond-badge repair">
                                {room.under_repair_quantity} Repair
                              </span>
                            )}
                          </div>
                        </div>

                        <div style={{ textAlign: 'right' }}>
                          <div className="stat-value" style={{ fontSize: 22 }}>
                            {room.total_quantity}
                          </div>
                          <div className="text-xs text-muted">Total Qty</div>
                        </div>
                      </div>

                      <div className="inv-chip-grid">
                        <div className="inv-chip">
                          <span className="inv-chip-label">
                            <InventoryItemIcon name="fan" size={14} /> Fan
                          </span>
                          <span className="inv-chip-val">{room.fan_quantity}</span>
                        </div>
                        <div className="inv-chip">
                          <span className="inv-chip-label">
                            <InventoryItemIcon name="light" size={14} /> Light
                          </span>
                          <span className="inv-chip-val">{room.light_quantity}</span>
                        </div>
                        <div className="inv-chip">
                          <span className="inv-chip-label">
                            <InventoryItemIcon name="cot" size={14} /> Cot
                          </span>
                          <span className="inv-chip-val">{room.cot_quantity}</span>
                        </div>
                        <div className="inv-chip">
                          <span className="inv-chip-label">
                            <InventoryItemIcon name="bench" size={14} /> Bench
                          </span>
                          <span className="inv-chip-val">{room.bench_quantity}</span>
                        </div>
                        <div className="inv-chip">
                          <span className="inv-chip-label">
                            <InventoryItemIcon name="other" size={14} /> Other
                          </span>
                          <span className="inv-chip-val">{room.other_quantity}</span>
                        </div>
                        <div className={`inv-chip${room.damaged_quantity > 0 ? ' damaged' : ''}`}>
                          <span className="inv-chip-label">
                            <InventoryItemIcon name="damaged" size={14} /> Damaged
                          </span>
                          <span className="inv-chip-val">{room.damaged_quantity}</span>
                        </div>
                      </div>
                    </div>

                    <div className="mt-12" style={{ paddingTop: 10, borderTop: '1px solid var(--border-subtle)' }}>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm btn-block"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/admin/${hostel}/inventory/rooms/${room.room_id}`);
                        }}
                      >
                        Manage Inventory
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )
          )}
        </>
      )}

      {tab === 'history' && (
        <div className="card">
          <div className="flex-between flex-wrap gap-8 mb-12">
            <div className="card-title" style={{ marginBottom: 0 }}>
              Inventory Change History
            </div>
            <button type="button" className="btn btn-secondary btn-xs" onClick={history.reload}>
              Refresh
            </button>
          </div>
          {history.loading && <LoadingBox />}
          {history.error && <ErrorBox error={history.error} onRetry={history.reload} />}
          {history.data && (
            <DataTable
              emptyLabel="No inventory updates recorded yet."
              columns={[
                {
                  key: 'room_number',
                  label: 'Room',
                  render: (r) => (r.room_number ? `Room ${r.room_number}` : `Room #${r.room_id || '-'}`),
                },
                { key: 'item_name', label: 'Item' },
                {
                  key: 'qty',
                  label: 'Quantity',
                  render: (r) =>
                    r.previous_quantity != null && r.updated_quantity != null
                      ? `${r.previous_quantity} -> ${r.updated_quantity}`
                      : '-',
                },
                {
                  key: 'cond',
                  label: 'Condition',
                  render: (r) =>
                    r.previous_condition || r.updated_condition
                      ? `${r.previous_condition || 'None'} -> ${r.updated_condition || 'Removed'}`
                      : '-',
                },
                { key: 'admin', label: 'Admin', render: (r) => r.admin || '-' },
                {
                  key: 'created_at',
                  label: 'Date & Time',
                  render: (r) => (
                    <span className="text-xs text-secondary" style={{ whiteSpace: 'nowrap' }}>
                      {formatDateTime(r.created_at)}
                    </span>
                  ),
                },
                { key: 'remarks', label: 'Remarks', render: (r) => r.remarks || '-' },
              ]}
              rows={history.data}
            />
          )}
        </div>
      )}

      {tab === 'types' && (
        <div className="card">
          {requirements.loading && <LoadingBox />}
          {requirements.error && <ErrorBox error={requirements.error} onRetry={requirements.reload} />}
          {requirements.data && (
            <DataTable
              emptyLabel="No custom equipment types defined yet."
              columns={[
                { key: 'name', label: 'Item Name' },
                { key: 'category', label: 'Category', render: (r) => r.category || 'General' },
                { key: 'unit', label: 'Unit', render: (r) => r.unit || 'pcs' },
                { key: 'default_quantity', label: 'Default Qty' },
                {
                  key: 'actions',
                  label: 'Action',
                  render: (r) => (
                    <div className="flex gap-8">
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditTypeTarget(r)}>
                        Edit
                      </button>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => handleDeleteType(r)}>
                        Remove
                      </button>
                    </div>
                  ),
                },
              ]}
              rows={requirements.data.filter((r) => r.active !== false)}
            />
          )}
        </div>
      )}

      {showAddRoom && (
        <CreateRoomModal
          onClose={() => setShowAddRoom(false)}
          onCreated={() => {
            setShowAddRoom(false);
            reloadAll();
          }}
        />
      )}

      {showBulkModal && (
        <BulkInventoryModal
          rooms={rooms}
          existingTypes={(requirements.data || []).filter((r) => r.active !== false).map((r) => r.name)}
          onClose={() => setShowBulkModal(false)}
          onDone={() => {
            setShowBulkModal(false);
            reloadAll();
          }}
        />
      )}

      {showNewType && (
        <NewRequirementModal
          onClose={() => setShowNewType(false)}
          onCreated={() => {
            setShowNewType(false);
            requirements.reload();
          }}
        />
      )}

      {editTypeTarget && (
        <EditRequirementModal
          target={editTypeTarget}
          onClose={() => setEditTypeTarget(null)}
          onUpdated={() => {
            setEditTypeTarget(null);
            reloadAll();
          }}
        />
      )}
    </AppLayout>
  );
}

function CreateRoomModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({
    room_number: '',
    floor: '',
    block: '',
    room_type: '',
    capacity: 6,
    staff_room: false,
  });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createRoom({ ...form, capacity: Number(form.capacity) });
      toast.success(`Room ${form.room_number} created and added to Inventory.`);
      onCreated();
    } catch (err) {
      toast.error(err.message || 'Failed to create room.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Add Room" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <div className="field">
            <label>Room Number *</label>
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
            <input
              className="input"
              value={form.room_type}
              onChange={(e) => setForm({ ...form, room_type: e.target.value })}
            />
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
          {submitting ? 'Creating Room...' : 'Create Room'}
        </button>
      </form>
    </Modal>
  );
}

function BulkInventoryModal({ rooms, existingTypes, onClose, onDone }) {
  const toast = useToast();
  const [selectedRoomIds, setSelectedRoomIds] = useState([]);
  const [rows, setRows] = useState([{ item_name: 'Fan', quantity: 1, condition: 'Working', remarks: '' }]);
  const [mode, setMode] = useState('add');
  const [submitting, setSubmitting] = useState(false);

  const suggestions = Array.from(new Set([...SUGGESTED_EQUIPMENT, ...existingTypes]));

  const toggleRoom = (roomId) => {
    setSelectedRoomIds((prev) =>
      prev.includes(roomId) ? prev.filter((id) => id !== roomId) : [...prev, roomId]
    );
  };

  const selectAllRooms = () => setSelectedRoomIds(rooms.map((r) => r.room_id));
  const selectEmptyRooms = () =>
    setSelectedRoomIds(rooms.filter((r) => (r.total_quantity || 0) === 0).map((r) => r.room_id));
  const clearRooms = () => setSelectedRoomIds([]);

  const addRow = () =>
    setRows((prev) => [...prev, { item_name: '', quantity: 1, condition: 'Working', remarks: '' }]);
  const removeRow = (idx) => setRows((prev) => prev.filter((_, i) => i !== idx));
  const updateRow = (idx, field, val) =>
    setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, [field]: val } : r)));

  const loadTemplate = () => {
    setRows(STANDARD_TEMPLATE_ITEMS.map((item) => ({ ...item })));
    toast.info('Loaded standard template (Fan: 3, Light: 4, Cot: 6, Bench: 2).');
  };

  const submit = async (e) => {
    e.preventDefault();
    if (selectedRoomIds.length === 0) {
      toast.error('Select at least one room.');
      return;
    }
    const cleanRows = rows
      .map((r) => ({ ...r, item_name: r.item_name.trim(), quantity: Number(r.quantity) }))
      .filter((r) => r.item_name);

    if (cleanRows.length === 0) {
      toast.error('Enter at least one inventory item.');
      return;
    }
    if (cleanRows.some((r) => !Number.isFinite(r.quantity) || r.quantity < 1)) {
      toast.error('Every item quantity must be at least 1.');
      return;
    }

    if (mode === 'replace') {
      const confirmed = window.confirm(
        `Replace Mode Warning: This will clear existing inventory on ${selectedRoomIds.length} selected room(s) before applying these items. Continue?`
      );
      if (!confirmed) return;
    }

    setSubmitting(true);
    try {
      const res = await bulkApplyInventory({
        room_ids: selectedRoomIds,
        items: cleanRows,
        mode,
      });
      toast.success(`Applied ${res.entries_applied} entries across ${res.rooms_updated} room(s).`);
      onDone();
    } catch (err) {
      toast.error(err.message || 'Bulk inventory update failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Bulk Inventory Entry & Template" onClose={onClose}>
      <datalist id="inv-bulk-suggestions">
        {suggestions.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>

      <form onSubmit={submit}>
        <div className="field">
          <div className="flex-between flex-wrap gap-8 mb-6">
            <label style={{ margin: 0 }}>Select Target Rooms ({selectedRoomIds.length} selected)</label>
            <div className="flex gap-6">
              <button type="button" className="btn btn-secondary btn-xs" onClick={selectAllRooms}>
                All
              </button>
              <button type="button" className="btn btn-secondary btn-xs" onClick={selectEmptyRooms}>
                Empty Rooms
              </button>
              <button type="button" className="btn btn-secondary btn-xs" onClick={clearRooms}>
                Clear
              </button>
            </div>
          </div>
          <div className="inv-room-checklist">
            {rooms.map((r) => (
              <label key={r.room_id} className="flex gap-6 text-xs" style={{ alignItems: 'center', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={selectedRoomIds.includes(r.room_id)}
                  onChange={() => toggleRoom(r.room_id)}
                />
                <span>
                  {r.room_number} ({r.total_quantity})
                </span>
              </label>
            ))}
          </div>
        </div>

        <div className="field">
          <div className="flex-between flex-wrap gap-8 mb-6">
            <label style={{ margin: 0 }}>Inventory Items</label>
            <div className="flex gap-8">
              <button type="button" className="btn btn-secondary btn-xs" onClick={loadTemplate}>
                Load Standard Template
              </button>
              <button type="button" className="btn btn-primary btn-xs" onClick={addRow}>
                + Add Row
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-8">
            {rows.map((row, idx) => (
              <div key={idx} className="inv-bulk-row">
                <input
                  className="input"
                  list="inv-bulk-suggestions"
                  required
                  placeholder="Item name"
                  value={row.item_name}
                  onChange={(e) => updateRow(idx, 'item_name', e.target.value)}
                />
                <input
                  className="input"
                  type="number"
                  min={1}
                  required
                  value={row.quantity}
                  onChange={(e) => updateRow(idx, 'quantity', e.target.value)}
                />
                <select
                  className="input"
                  value={row.condition}
                  onChange={(e) => updateRow(idx, 'condition', e.target.value)}
                >
                  {CONDITION_OPTIONS.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <input
                  className="input"
                  placeholder="Remarks"
                  value={row.remarks}
                  onChange={(e) => updateRow(idx, 'remarks', e.target.value)}
                />
                {rows.length > 1 && (
                  <button type="button" className="btn btn-secondary btn-xs" onClick={() => removeRow(idx)}>
                    Remove
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="field">
          <label>Application Mode</label>
          <div className="flex flex-wrap gap-16">
            <label className="flex gap-8 text-sm" style={{ alignItems: 'center', cursor: 'pointer' }}>
              <input
                type="radio"
                name="bulkMode"
                checked={mode === 'add'}
                onChange={() => setMode('add')}
              />
              <span>Add to existing quantities (Safe default)</span>
            </label>
            <label className="flex gap-8 text-sm" style={{ alignItems: 'center', cursor: 'pointer', color: '#fca5a5' }}>
              <input
                type="radio"
                name="bulkMode"
                checked={mode === 'replace'}
                onChange={() => setMode('replace')}
              />
              <span>Replace existing room inventory</span>
            </label>
          </div>
        </div>

        <button className="btn btn-primary btn-block mt-8" disabled={submitting}>
          {submitting ? 'Applying...' : `Apply to ${selectedRoomIds.length} Room(s)`}
        </button>
      </form>
    </Modal>
  );
}

function NewRequirementModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ name: '', category: '', unit: '', default_quantity: 1, description: '' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createRequirement({ ...form, default_quantity: Number(form.default_quantity) });
      toast.success(`Equipment type "${form.name}" created.`);
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="New Equipment Type" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Name *</label>
          <input
            className="input"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="e.g. Water Heater, Cupboard"
          />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Category</label>
            <input
              className="input"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Unit</label>
            <input className="input" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} />
          </div>
          <div className="field">
            <label>Default Quantity</label>
            <input
              className="input"
              type="number"
              min={0}
              value={form.default_quantity}
              onChange={(e) => setForm({ ...form, default_quantity: e.target.value })}
            />
          </div>
        </div>
        <div className="field">
          <label>Description</label>
          <textarea
            className="input"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : 'Create Equipment Type'}
        </button>
      </form>
    </Modal>
  );
}

function EditRequirementModal({ target, onClose, onUpdated }) {
  const toast = useToast();
  const [form, setForm] = useState({
    name: target.name || '',
    category: target.category || '',
    unit: target.unit || '',
    default_quantity: target.default_quantity || 1,
    description: target.description || '',
  });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await updateRequirement(target.id, {
        name: form.name,
        category: form.category || null,
        unit: form.unit || null,
        default_quantity: Number(form.default_quantity),
        description: form.description || null,
      });
      toast.success(`Equipment type "${form.name}" updated.`);
      onUpdated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Edit Equipment Type: ${target.name}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Name *</label>
          <input
            className="input"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Category</label>
            <input
              className="input"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Unit</label>
            <input className="input" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} />
          </div>
          <div className="field">
            <label>Default Quantity</label>
            <input
              className="input"
              type="number"
              min={0}
              value={form.default_quantity}
              onChange={(e) => setForm({ ...form, default_quantity: e.target.value })}
            />
          </div>
        </div>
        <div className="field">
          <label>Description</label>
          <textarea
            className="input"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : 'Save Changes'}
        </button>
      </form>
    </Modal>
  );
}
