import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { useAuth } from '../../context/AuthContext';
import {
  getRoomInventory,
  listRequirements,
  upsertRoomInventoryItem,
  patchRoomInventoryItem,
  deleteRoomInventoryItemById,
  bulkApplyInventory,
} from '../../api/rooms';
import { InventoryItemIcon } from '../../components/inventory/InventoryIcons';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

const CONDITION_OPTIONS = ['Working', 'Damaged', 'Under Repair', 'Not Working'];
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

function conditionBadgeClass(condition) {
  const c = (condition || '').toLowerCase();
  if (c === 'working' || c === 'new' || c === 'replaced') return 'working';
  if (c === 'under repair' || c === 'needs repair') return 'repair';
  return 'damaged';
}

export default function AdminRoomInventory() {
  const { hostel, roomId } = useParams();
  const { session } = useAuth();
  const hostelLabel = session?.hostelCode === 'GIRLS' || hostel === 'girls' ? 'Girls Hostel' : 'Boys Hostel';
  const toast = useToast();

  const roomInv = useApi(() => getRoomInventory(roomId), [roomId, hostel]);
  const requirements = useApi(listRequirements, [hostel]);

  const [search, setSearch] = useState('');
  const [condFilter, setCondFilter] = useState('ALL');
  const [showAdd, setShowAdd] = useState(false);
  const [showBulk, setShowBulk] = useState(false);
  const [editItem, setEditItem] = useState(null);
  const [busyId, setBusyId] = useState(null);

  const data = roomInv.data;
  const items = data?.items || [];
  const summary = data?.summary || {
    total_quantity: 0,
    working_quantity: 0,
    damaged_quantity: 0,
    under_repair_quantity: 0,
  };

  const filteredItems = items.filter((item) => {
    const q = search.trim().toLowerCase();
    const matchesSearch =
      !q ||
      (item.item_name || '').toLowerCase().includes(q) ||
      (item.remarks || '').toLowerCase().includes(q);
    if (!matchesSearch) return false;
    if (condFilter !== 'ALL') {
      return (item.condition || '').toLowerCase() === condFilter.toLowerCase();
    }
    return true;
  });

  const adjustQuantity = async (item, delta) => {
    const nextQty = item.quantity + delta;
    if (nextQty < 0) return;
    if (nextQty === 0) {
      if (!window.confirm(`Set "${item.item_name}" (${item.condition}) quantity to 0 and remove it from this room?`)) {
        return;
      }
    }
    setBusyId(item.id);
    try {
      await patchRoomInventoryItem(roomId, item.id, { quantity: nextQty });
      toast.success(
        nextQty === 0
          ? `Removed "${item.item_name}" (${item.condition}).`
          : `Updated "${item.item_name}" quantity to ${nextQty}.`
      );
      roomInv.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to update quantity.');
    } finally {
      setBusyId(null);
    }
  };

  const handleRemove = async (item) => {
    if (!window.confirm(`Remove ${item.quantity} × "${item.item_name}" (${item.condition}) from Room ${data.room_number}?`)) {
      return;
    }
    setBusyId(item.id);
    try {
      await deleteRoomInventoryItemById(roomId, item.id);
      toast.success(`Removed "${item.item_name}" (${item.condition}). Change recorded in history.`);
      roomInv.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to remove item.');
    } finally {
      setBusyId(null);
    }
  };

  const existingTypeNames = (requirements.data || []).filter((r) => r.active !== false).map((r) => r.name);

  if (roomInv.loading) {
    return (
      <AppLayout>
        <LoadingBox />
      </AppLayout>
    );
  }
  if (roomInv.error) {
    return (
      <AppLayout>
        <ErrorBox error={roomInv.error} onRetry={roomInv.reload} />
      </AppLayout>
    );
  }

  return (
    <AppLayout>
      <div className="mb-8">
        <Link to={`/admin/${hostel}/inventory`} className="text-sm text-secondary">
          &larr; Back to Inventory
        </Link>
      </div>

      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <div className="flex gap-8" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
            {data.staff_room && <span className="badge badge-warning">Staff Room</span>}
          </div>
          <h1 className="section-title">Room {data.room_number} Inventory</h1>
          <p className="section-sub">
            Capacity: {data.capacity}
            {data.block ? ` · ${data.block}` : ''}
            {data.floor ? ` · Floor ${data.floor}` : ''}
          </p>
        </div>

        <div className="flex flex-wrap gap-8">
          <Link to={`/admin/${hostel}/rooms/${roomId}`} className="btn btn-secondary btn-sm">
            Room Details
          </Link>
          <button type="button" className="btn btn-secondary" onClick={() => setShowBulk(true)}>
            + Bulk Add Items
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setShowAdd(true)}>
            + Add Item
          </button>
        </div>
      </div>

      {/* Room Summary Cards */}
      <div className="inv-stat-grid mb-16">
        <div className="stat-card">
          <div className="stat-value">{summary.total_quantity}</div>
          <div className="stat-label">Total Inventory Quantity</div>
        </div>
        <div className="stat-card">
          <div className="stat-value inv-stat-val-green">{summary.working_quantity}</div>
          <div className="stat-label">Working Quantity</div>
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

      {/* Search & Condition Filters */}
      <div className="flex-between flex-wrap gap-12 mb-16">
        <div className="flex flex-wrap gap-8">
          {['ALL', ...CONDITION_OPTIONS].map((cond) => (
            <button
              key={cond}
              type="button"
              className={`btn btn-sm ${condFilter === cond ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setCondFilter(cond)}
            >
              {cond === 'ALL' ? `All (${items.length})` : cond}
            </button>
          ))}
        </div>

        <div className="filter-toolbar">
          <input
            className="input"
            placeholder="Search item or remarks..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ width: 230 }}
          />
        </div>
      </div>

      {/* Room Inventory Table */}
      <div className="card mb-24">
        <DataTable
          emptyLabel={
            items.length === 0
              ? 'No inventory items assigned to this room yet. Click "+ Add Item" to begin.'
              : 'No inventory items match the selected filter.'
          }
          columns={[
            {
              key: 'item_name',
              label: 'Item Name',
              render: (r) => (
                <div className="flex gap-8" style={{ alignItems: 'center', fontWeight: 600 }}>
                  <InventoryItemIcon name={r.item_name} size={16} />
                  <span>{r.item_name}</span>
                </div>
              ),
            },
            {
              key: 'quantity',
              label: 'Quantity',
              render: (r) => (
                <div className="inv-qty-stepper">
                  <button
                    type="button"
                    className="inv-qty-btn"
                    disabled={busyId === r.id}
                    title="Decrease stock"
                    onClick={() => adjustQuantity(r, -1)}
                  >
                    -
                  </button>
                  <strong style={{ minWidth: 24, textAlign: 'center' }}>{r.quantity}</strong>
                  <button
                    type="button"
                    className="inv-qty-btn"
                    disabled={busyId === r.id}
                    title="Increase stock"
                    onClick={() => adjustQuantity(r, 1)}
                  >
                    +
                  </button>
                </div>
              ),
            },
            {
              key: 'condition',
              label: 'Condition',
              render: (r) => (
                <span className={`inv-cond-badge ${conditionBadgeClass(r.condition)}`}>{r.condition}</span>
              ),
            },
            {
              key: 'remarks',
              label: 'Remarks',
              render: (r) => r.remarks || '-',
            },
            {
              key: 'updated_at',
              label: 'Last Updated',
              render: (r) => (
                <span className="text-xs text-secondary" style={{ whiteSpace: 'nowrap' }}>
                  {formatDateTime(r.updated_at || r.created_at)}
                </span>
              ),
            },
            {
              key: 'actions',
              label: 'Actions',
              render: (r) => (
                <div className="flex gap-8">
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    disabled={busyId === r.id}
                    onClick={() => setEditItem(r)}
                  >
                    Edit / Split
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-xs"
                    disabled={busyId === r.id}
                    onClick={() => handleRemove(r)}
                  >
                    Remove
                  </button>
                </div>
              ),
            },
          ]}
          rows={filteredItems}
        />
      </div>

      {/* Room Inventory Update History */}
      <div className="card">
        <div className="card-title">Room Inventory Update History</div>
        <DataTable
          emptyLabel="No inventory changes recorded for this room yet."
          columns={[
            { key: 'item_name', label: 'Item' },
            {
              key: 'qty',
              label: 'Quantity Change',
              render: (r) =>
                r.previous_quantity != null && r.updated_quantity != null
                  ? `${r.previous_quantity} -> ${r.updated_quantity}`
                  : '-',
            },
            {
              key: 'cond',
              label: 'Condition Change',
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
          rows={data.history || []}
        />
      </div>

      {showAdd && (
        <AddRoomItemModal
          roomId={roomId}
          roomNumber={data.room_number}
          existingTypes={existingTypeNames}
          onClose={() => setShowAdd(false)}
          onSaved={() => {
            setShowAdd(false);
            roomInv.reload();
            requirements.reload();
          }}
        />
      )}

      {showBulk && (
        <QuickBulkRoomModal
          roomId={Number(roomId)}
          roomNumber={data.room_number}
          existingTypes={existingTypeNames}
          onClose={() => setShowBulk(false)}
          onSaved={() => {
            setShowBulk(false);
            roomInv.reload();
            requirements.reload();
          }}
        />
      )}

      {editItem && (
        <EditSplitItemModal
          roomId={roomId}
          item={editItem}
          onClose={() => setEditItem(null)}
          onSaved={() => {
            setEditItem(null);
            roomInv.reload();
          }}
        />
      )}
    </AppLayout>
  );
}

function AddRoomItemModal({ roomId, roomNumber, existingTypes, onClose, onSaved }) {
  const toast = useToast();
  const [itemName, setItemName] = useState('');
  const [quantity, setQuantity] = useState(1);
  const [condition, setCondition] = useState('Working');
  const [remarks, setRemarks] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const suggestions = Array.from(new Set([...SUGGESTED_EQUIPMENT, ...existingTypes]));

  const submit = async (e) => {
    e.preventDefault();
    const cleanName = itemName.trim();
    const qty = Number(quantity);
    if (!cleanName) {
      toast.error('Please enter an item name.');
      return;
    }
    if (!Number.isFinite(qty) || qty < 1) {
      toast.error('Quantity must be at least 1.');
      return;
    }
    setSubmitting(true);
    try {
      await upsertRoomInventoryItem(roomId, {
        item_name: cleanName,
        quantity: qty,
        condition,
        remarks: remarks.trim() || null,
        mode: 'add',
      });
      toast.success(`Added ${qty} × ${cleanName} (${condition}) to Room ${roomNumber}.`);
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to add inventory item.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Add Inventory Item — Room ${roomNumber}`} onClose={onClose}>
      <datalist id="room-item-suggestions">
        {suggestions.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>

      <form onSubmit={submit}>
        <div className="field">
          <label>Item Name * (select or type custom equipment)</label>
          <input
            className="input"
            list="room-item-suggestions"
            required
            value={itemName}
            onChange={(e) => setItemName(e.target.value)}
            placeholder="e.g. Fan, Light, Cot, Cupboard, Switchboard..."
          />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Quantity *</label>
            <input
              className="input"
              type="number"
              min={1}
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
            />
          </div>
          <div className="field">
            <label>Condition *</label>
            <select className="input" value={condition} onChange={(e) => setCondition(e.target.value)}>
              {CONDITION_OPTIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="field">
          <label>Remarks (optional)</label>
          <input
            className="input"
            value={remarks}
            onChange={(e) => setRemarks(e.target.value)}
            placeholder="e.g. Installed near window, replaced regulator..."
          />
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Adding...' : 'Add Inventory Item'}
        </button>
      </form>
    </Modal>
  );
}

function EditSplitItemModal({ roomId, item, onClose, onSaved }) {
  const toast = useToast();
  const [actionMode, setActionMode] = useState(item.quantity > 1 ? 'edit' : 'edit');
  const [quantity, setQuantity] = useState(item.quantity);
  const [condition, setCondition] = useState(item.condition);
  const [remarks, setRemarks] = useState(item.remarks || '');
  const [moveQty, setMoveQty] = useState(1);
  const [targetCond, setTargetCond] = useState(
    CONDITION_OPTIONS.find((c) => c !== item.condition) || 'Damaged'
  );
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      if (actionMode === 'split') {
        const mv = Number(moveQty);
        if (!Number.isFinite(mv) || mv < 1 || mv > item.quantity) {
          toast.error(`Quantity to move must be between 1 and ${item.quantity}.`);
          setSubmitting(false);
          return;
        }
        await patchRoomInventoryItem(roomId, item.id, {
          move_quantity: mv,
          condition: targetCond,
          remarks: remarks.trim() || null,
        });
        toast.success(`Moved ${mv} × ${item.item_name} to "${targetCond}".`);
      } else {
        const q = Number(quantity);
        if (!Number.isFinite(q) || q < 0) {
          toast.error('Quantity cannot be negative.');
          setSubmitting(false);
          return;
        }
        await patchRoomInventoryItem(roomId, item.id, {
          quantity: q,
          condition,
          remarks: remarks.trim() || null,
        });
        toast.success(`Updated ${item.item_name}.`);
      }
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to update inventory item.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Manage ${item.item_name} (${item.condition})`} onClose={onClose}>
      {item.quantity > 1 && (
        <div className="auth-tabs mb-16" style={{ margin: '0 0 16px 0' }}>
          <div
            className={`auth-tab ${actionMode === 'edit' ? 'active' : ''}`}
            onClick={() => setActionMode('edit')}
          >
            Edit Entry
          </div>
          <div
            className={`auth-tab ${actionMode === 'split' ? 'active' : ''}`}
            onClick={() => setActionMode('split')}
          >
            Split Partial Condition
          </div>
        </div>
      )}

      <form onSubmit={submit}>
        {actionMode === 'split' ? (
          <>
            <p className="text-sm text-secondary mb-12">
              Currently <strong>{item.quantity}</strong> unit(s) marked as <strong>{item.condition}</strong>.
              Move part of this stock to another condition without changing total stock.
            </p>
            <div className="form-grid">
              <div className="field">
                <label>Quantity to Reassign (1 &ndash; {item.quantity})</label>
                <input
                  className="input"
                  type="number"
                  min={1}
                  max={item.quantity}
                  required
                  value={moveQty}
                  onChange={(e) => setMoveQty(e.target.value)}
                />
              </div>
              <div className="field">
                <label>New Condition</label>
                <select className="input" value={targetCond} onChange={(e) => setTargetCond(e.target.value)}>
                  {CONDITION_OPTIONS.filter((c) => c !== item.condition).map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <p className="text-xs text-secondary mb-12">
              Result: {Math.max(0, item.quantity - Number(moveQty || 0))} {item.condition} + {Number(moveQty || 0)}{' '}
              {targetCond} = Total {item.quantity}
            </p>
          </>
        ) : (
          <div className="form-grid">
            <div className="field">
              <label>Quantity (0 removes item)</label>
              <input
                className="input"
                type="number"
                min={0}
                required
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </div>
            <div className="field">
              <label>Condition</label>
              <select className="input" value={condition} onChange={(e) => setCondition(e.target.value)}>
                {CONDITION_OPTIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </div>
        )}

        <div className="field">
          <label>Remarks</label>
          <input
            className="input"
            value={remarks}
            onChange={(e) => setRemarks(e.target.value)}
            placeholder="Reason for update or condition note"
          />
        </div>

        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : actionMode === 'split' ? 'Split & Save Condition' : 'Save Changes'}
        </button>
      </form>
    </Modal>
  );
}

function QuickBulkRoomModal({ roomId, roomNumber, existingTypes, onClose, onSaved }) {
  const toast = useToast();
  const [rows, setRows] = useState([
    { item_name: 'Fan', quantity: 3, condition: 'Working', remarks: '' },
    { item_name: 'Light', quantity: 4, condition: 'Working', remarks: '' },
  ]);
  const [submitting, setSubmitting] = useState(false);
  const suggestions = Array.from(new Set([...SUGGESTED_EQUIPMENT, ...existingTypes]));

  const addRow = () =>
    setRows((prev) => [...prev, { item_name: '', quantity: 1, condition: 'Working', remarks: '' }]);
  const removeRow = (idx) => setRows((prev) => prev.filter((_, i) => i !== idx));
  const updateRow = (idx, field, val) =>
    setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, [field]: val } : r)));

  const submit = async (e) => {
    e.preventDefault();
    const cleanRows = rows
      .map((r) => ({ ...r, item_name: r.item_name.trim(), quantity: Number(r.quantity) }))
      .filter((r) => r.item_name);
    if (cleanRows.length === 0 || cleanRows.some((r) => !Number.isFinite(r.quantity) || r.quantity < 1)) {
      toast.error('Every entry needs an item name and quantity >= 1.');
      return;
    }
    setSubmitting(true);
    try {
      await bulkApplyInventory({ room_ids: [roomId], items: cleanRows, mode: 'add' });
      toast.success(`Added ${cleanRows.length} item entries to Room ${roomNumber}.`);
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to add bulk items.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Bulk Add Items — Room ${roomNumber}`} onClose={onClose}>
      <datalist id="quick-bulk-suggestions">
        {suggestions.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>

      <form onSubmit={submit}>
        <div className="flex-between mb-8">
          <span className="text-sm text-secondary">Adds quantities cleanly to existing stock</span>
          <button type="button" className="btn btn-secondary btn-xs" onClick={addRow}>
            + Add Row
          </button>
        </div>

        <div className="flex flex-col gap-8 mb-16">
          {rows.map((row, idx) => (
            <div key={idx} className="inv-bulk-row">
              <input
                className="input"
                list="quick-bulk-suggestions"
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

        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : 'Save All Entries'}
        </button>
      </form>
    </Modal>
  );
}
