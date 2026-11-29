import { useCallback, useEffect, useState } from 'react';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import {
  getMyRoomMaintenance,
  getMyMaintenanceRequests,
  studentCreateMaintenance,
} from '../../api/hostelOps';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';
import { getMaintenanceStatusMeta } from '../../utils/maintenanceStatus';

const POLL_INTERVAL_MS = 8000;

export default function StudentMaintenance() {
  const [roomData, setRoomData] = useState(null);
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [showNewModal, setShowNewModal] = useState(false);

  const loadData = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const [room, reqs] = await Promise.all([
        getMyRoomMaintenance(),
        getMyMaintenanceRequests(),
      ]);
      setRoomData(room);
      setRequests(reqs || []);
      setError(null);
    } catch (err) {
      if (!silent) {
        setError(err.message || 'Failed to load maintenance data.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    let active = true;

    const loadInitial = async () => {
      try {
        const [room, reqs] = await Promise.all([
          getMyRoomMaintenance(),
          getMyMaintenanceRequests(),
        ]);
        if (active) {
          setRoomData(room);
          setRequests(reqs || []);
          setError(null);
        }
      } catch (err) {
        if (active) {
          setError(err.message || 'Failed to load maintenance data.');
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };

    const refreshIfVisible = () => {
      if (document.visibilityState === 'visible') {
        loadData(true);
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
  }, [loadData]);

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">Room Maintenance & Assets</h1>
          <p className="section-sub">
            View your room equipment, check asset status, and report maintenance issues.
          </p>
        </div>
        {roomData?.assigned && (
          <button className="btn btn-primary" onClick={() => setShowNewModal(true)}>
            + Report Maintenance Issue
          </button>
        )}
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={() => loadData(false)} />}

      {!loading && !error && (
        <div className="space-y-24">
          {/* Room Summary Header */}
          {roomData?.assigned ? (
            <div className="card p-20 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-slate-800 dark:to-slate-800/80 border border-blue-100 dark:border-slate-700">
              <div className="flex-between flex-wrap gap-12">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wider text-blue-600 dark:text-blue-400">
                    Allocated Room
                  </span>
                  <h2 className="text-2xl font-bold text-slate-800 dark:text-slate-100">
                    Room {roomData.room_number}
                  </h2>
                  <p className="text-sm text-slate-500 dark:text-slate-400 mt-2">
                    Floor: <span className="font-medium text-slate-700 dark:text-slate-300">{roomData.floor || 'N/A'}</span>
                    {' • '}Block: <span className="font-medium text-slate-700 dark:text-slate-300">{roomData.block || 'N/A'}</span>
                  </p>
                </div>
                <div className="text-right">
                  <span className="badge badge-info text-sm">
                    {roomData.assets?.length || 0} Registered Asset Types
                  </span>
                </div>
              </div>

              {/* Assets Grid */}
              <div className="mt-16 pt-16 border-t border-blue-100 dark:border-slate-700">
                <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300 mb-10">
                  Room Assets & Amenities:
                </h3>
                {roomData.assets && roomData.assets.length > 0 ? (
                  <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-12">
                    {roomData.assets.map((asset) => (
                      <div
                        key={asset.id}
                        className="bg-white dark:bg-slate-900/60 p-12 rounded-lg border border-slate-200 dark:border-slate-700 shadow-sm"
                      >
                        <div className="text-xs text-slate-400">{asset.category}</div>
                        <div className="font-semibold text-slate-800 dark:text-slate-200 text-sm mt-1">
                          {asset.name}
                        </div>
                        <div className="flex-between mt-6 text-xs">
                          <span className="text-slate-500">Qty: {asset.quantity}</span>
                          <span className={`font-medium ${asset.condition === 'Working' ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}`}>
                            {asset.condition || 'Working'}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-slate-500 italic">No assets registered for this room yet.</p>
                )}
              </div>
            </div>
          ) : (
            <div className="card p-24 text-center">
              <p className="text-base text-slate-600 dark:text-slate-300">
                You have not been assigned to a room yet. Maintenance requests can only be filed after room allocation.
              </p>
            </div>
          )}

          {/* Maintenance Requests List */}
          <div className="card">
            <div className="p-16 border-b border-slate-100 dark:border-slate-800 flex-between">
              <h2 className="text-lg font-bold text-slate-800 dark:text-slate-100">
                My Maintenance Requests
              </h2>
              <span className="text-xs text-slate-400">Total: {requests.length}</span>
            </div>
            <DataTable
              emptyLabel="No maintenance requests submitted yet."
              columns={[
                {
                  key: 'asset_name',
                  label: 'Asset / Item',
                  render: (r) => (
                    <div>
                      <span className="font-medium text-slate-800 dark:text-slate-200">
                        {r.asset_name || r.item_name || 'Room General'}
                      </span>
                      {r.room_number && (
                        <span className="block text-xs text-slate-400">Room {r.room_number}</span>
                      )}
                    </div>
                  ),
                },
                {
                  key: 'issue',
                  label: 'Issue Description',
                  render: (r) => (
                    <div className="max-w-md">
                      <p className="text-sm text-slate-700 dark:text-slate-300 line-clamp-2">{r.issue}</p>
                      {r.remarks && (
                        <p className="text-xs text-emerald-600 dark:text-emerald-400 mt-1">
                          Admin Remarks: {r.remarks}
                        </p>
                      )}
                    </div>
                  ),
                },
                {
                  key: 'priority',
                  label: 'Priority',
                  render: (r) => (
                    <span className={`badge ${
                      r.priority === 'Urgent' ? 'badge-danger' :
                      r.priority === 'High' ? 'badge-warning' : 'badge-neutral'
                    }`}>
                      {r.priority}
                    </span>
                  ),
                },
                {
                  key: 'status',
                  label: 'Status',
                  render: (r) => {
                    const meta = getMaintenanceStatusMeta(r.status);
                    return <span className={`badge badge-${meta.tone}`}>{meta.label}</span>;
                  },
                },
                {
                  key: 'created_at',
                  label: 'Submitted At',
                  render: (r) => (
                    <span className="text-xs text-slate-500">
                      {formatDateTime(r.created_at)}
                    </span>
                  ),
                },
              ]}
              rows={requests}
            />
          </div>
        </div>
      )}

      {showNewModal && (
        <NewMaintenanceModal
          roomData={roomData}
          onClose={() => setShowNewModal(false)}
          onCreated={() => {
            setShowNewModal(false);
            loadData();
          }}
        />
      )}
    </AppLayout>
  );
}

function NewMaintenanceModal({ roomData, onClose, onCreated }) {
  const toast = useToast();
  const [assetName, setAssetName] = useState('');
  const [customAsset, setCustomAsset] = useState('');
  const [selectedItemId, setSelectedItemId] = useState('');
  const [issue, setIssue] = useState('');
  const [priority, setPriority] = useState('Normal');
  const [submitting, setSubmitting] = useState(false);

  // Flatten available units from registered assets
  const availableOptions = [];
  if (roomData?.assets) {
    roomData.assets.forEach((asset) => {
      if (asset.units && asset.units.length > 0) {
        asset.units.forEach((u) => {
          availableOptions.push({ label: u, itemId: asset.id, name: u });
        });
      } else {
        availableOptions.push({ label: asset.name, itemId: asset.id, name: asset.name });
      }
    });
  }

  const handleSelectAsset = (e) => {
    const val = e.target.value;
    setAssetName(val);
    if (val === '__custom__') {
      setSelectedItemId('');
    } else {
      const match = availableOptions.find((o) => o.name === val);
      if (match) {
        setSelectedItemId(match.itemId);
      }
    }
  };

  const submit = async (e) => {
    e.preventDefault();
    const finalAssetName = assetName === '__custom__' ? customAsset.trim() : assetName.trim();
    if (!finalAssetName) {
      toast.error('Please select or specify which asset needs repair.');
      return;
    }
    if (!issue.trim()) {
      toast.error('Please provide a description of the issue.');
      return;
    }

    setSubmitting(true);
    try {
      await studentCreateMaintenance({
        asset_name: finalAssetName,
        requirement_item_id: selectedItemId ? Number(selectedItemId) : null,
        issue: issue.trim(),
        priority,
      });
      toast.success('Maintenance request submitted successfully.');
      onCreated();
    } catch (err) {
      toast.error(err.message || 'Failed to submit maintenance request.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Report Room Maintenance (Room ${roomData?.room_number || ''})`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-16">
        <div className="field">
          <label className="font-medium text-sm">Select Room Asset / Equipment</label>
          <select
            className="input"
            required
            value={assetName}
            onChange={handleSelectAsset}
          >
            <option value="">-- Choose asset from room --</option>
            {availableOptions.map((opt, i) => (
              <option key={i} value={opt.name}>
                {opt.label}
              </option>
            ))}
            <option value="__custom__">+ Other / Not Listed Item</option>
          </select>
        </div>

        {assetName === '__custom__' && (
          <div className="field">
            <label className="font-medium text-sm">Specify Item / Asset Name</label>
            <input
              type="text"
              className="input"
              required
              value={customAsset}
              onChange={(e) => setCustomAsset(e.target.value)}
              placeholder="e.g. Door Lock, Window Glass, Water Tap"
            />
          </div>
        )}

        <div className="field">
          <label className="font-medium text-sm">Describe the Issue</label>
          <textarea
            className="input"
            rows={3}
            required
            value={issue}
            onChange={(e) => setIssue(e.target.value)}
            placeholder="e.g. Making continuous noise, switch sparking, not turning on..."
          />
        </div>

        <div className="field">
          <label className="font-medium text-sm">Priority</label>
          <select
            className="input"
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
          >
            <option value="Low">Low - Minor cosmetic / non-urgent</option>
            <option value="Normal">Normal - Standard repair</option>
            <option value="High">High - Affects daily routine</option>
            <option value="Urgent">Urgent - Safety hazard / complete failure</option>
          </select>
        </div>

        <div className="pt-8">
          <button
            type="submit"
            className="btn btn-primary btn-block"
            disabled={submitting}
          >
            {submitting ? 'Submitting...' : 'Submit Maintenance Request'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
