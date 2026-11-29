import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useAuth } from '../../context/AuthContext';
import {
  listMaintenanceRooms,
  getRoomMaintenanceOverview,
  updateMaintenance,
} from '../../api/hostelOps';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';
import {
  MAINTENANCE_STATUS_OPTIONS,
  getMaintenanceStatusMeta,
  isUnresolvedMaintenanceStatus,
} from '../../utils/maintenanceStatus';

const POLL_INTERVAL_MS = 8000;

export default function AdminMaintenance() {
  const { hostel } = useParams();
  const { session } = useAuth();
  const hostelLabel =
    session?.hostelCode === 'GIRLS' || hostel === 'girls' ? 'Girls Hostel' : 'Boys Hostel';
  const toast = useToast();

  const [rooms, setRooms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [searchRoom, setSearchRoom] = useState('');

  const [selectedRoomId, setSelectedRoomId] = useState(null);
  const [roomOverview, setRoomOverview] = useState(null);
  const [loadingRoom, setLoadingRoom] = useState(false);
  const [updatingId, setUpdatingId] = useState(null);

  const selectedRoomRef = useRef(null);

  useEffect(() => {
    selectedRoomRef.current = selectedRoomId;
  }, [selectedRoomId]);

  const fetchRooms = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const data = await listMaintenanceRooms();
      setRooms(data || []);
      setError(null);
    } catch (err) {
      if (!silent) {
        setError(err.message || 'Failed to load maintenance rooms.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, []);

  const refreshSelectedRoom = useCallback(async (roomId) => {
    if (!roomId) return;
    try {
      const [overview, roomList] = await Promise.all([
        getRoomMaintenanceOverview(roomId),
        listMaintenanceRooms(),
      ]);
      if (selectedRoomRef.current === roomId) {
        setRoomOverview(overview);
      }
      setRooms(roomList || []);
    } catch {
      // keep existing UI state intact on transient background refresh error
    }
  }, []);

  useEffect(() => {
    let active = true;

    const loadInitial = async () => {
      try {
        const data = await listMaintenanceRooms();
        if (active) {
          setSelectedRoomId(null);
          setRoomOverview(null);
          setRooms(data || []);
          setError(null);
        }
      } catch (err) {
        if (active) {
          setError(err.message || 'Failed to load maintenance rooms.');
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };

    const refreshIfVisible = () => {
      if (document.visibilityState !== 'visible') return;
      fetchRooms(true);
      if (selectedRoomRef.current) {
        getRoomMaintenanceOverview(selectedRoomRef.current)
          .then((overview) => {
            if (active && selectedRoomRef.current === overview?.room?.room_id) {
              setRoomOverview(overview);
            }
          })
          .catch(() => {});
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

  const openRoomOverview = async (roomId) => {
    setSelectedRoomId(roomId);
    setRoomOverview(null);
    setLoadingRoom(true);
    try {
      const data = await getRoomMaintenanceOverview(roomId);
      setRoomOverview(data);
    } catch (err) {
      toast.error(err.message || 'Failed to load room maintenance requests.');
      setSelectedRoomId(null);
    } finally {
      setLoadingRoom(false);
    }
  };

  const handleStatusChange = async (requestId, nextStatus) => {
    setUpdatingId(requestId);
    try {
      await updateMaintenance(requestId, { status: nextStatus });
      const statusMeta = getMaintenanceStatusMeta(nextStatus);
      toast.success(`Status updated to ${statusMeta.label}.`);
      await refreshSelectedRoom(selectedRoomId);
    } catch (err) {
      toast.error(err.message || 'Failed to update maintenance status.');
    } finally {
      setUpdatingId(null);
    }
  };

  const filteredRooms = (rooms || []).filter((r) =>
    r.room_number.toLowerCase().includes(searchRoom.trim().toLowerCase())
  );

  return (
    <AppLayout>
      <div className="mb-16">
        <div className="flex gap-8" style={{ alignItems: 'center', marginBottom: 4 }}>
          <span className="badge badge-info">{hostelLabel}</span>
        </div>
        <h1 className="section-title">Hostel Maintenance</h1>
        <p className="section-sub">
          Select a room card to view and update maintenance requests.
        </p>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={() => fetchRooms(false)} />}

      {!loading && !error && (
        <>
          <div className="maint-toolbar">
            <div className="maint-search-wrap">
              <input
                className="input maint-search-input"
                placeholder="Search room number..."
                value={searchRoom}
                onChange={(e) => setSearchRoom(e.target.value)}
              />
              <span className="text-sm text-secondary">
                Showing {filteredRooms.length} of {rooms.length} rooms
              </span>
            </div>

            <div className="maint-legend">
              <span className="maint-legend-item">
                <span className="maint-dot clear" /> All Clear
              </span>
              <span className="maint-legend-item">
                <span className="maint-dot active" /> Active Request
              </span>
            </div>
          </div>

          {filteredRooms.length === 0 ? (
            <div className="card text-secondary text-sm">
              No rooms match your search.
            </div>
          ) : (
            <div className="module-grid">
              {filteredRooms.map((room) => {
                const activeCount = room.open_maintenance_count || 0;
                const hasIssues = activeCount > 0;
                return (
                  <div
                    key={room.room_id}
                    className={`module-card maint-room-card ${hasIssues ? 'has-issues' : 'all-clear'}`}
                    onClick={() => openRoomOverview(room.room_id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        openRoomOverview(room.room_id);
                      }
                    }}
                  >
                    <div className="maint-room-top">
                      <div className="maint-room-name">Room {room.room_number}</div>
                      {hasIssues ? (
                        <span
                          className="maint-count-pill"
                          aria-label={`${activeCount} active maintenance request${activeCount === 1 ? '' : 's'}`}
                        >
                          {activeCount}
                        </span>
                      ) : (
                        <span className="maint-clear-pill">All Clear</span>
                      )}
                    </div>

                    <div className={`maint-room-count-text ${hasIssues ? '' : 'clear'}`}>
                      {activeCount} Active Request{activeCount === 1 ? '' : 's'}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}

      {selectedRoomId && (
        <Modal
          title={roomOverview ? `Room ${roomOverview.room?.room_number} Maintenance` : 'Loading Room...'}
          onClose={() => {
            setSelectedRoomId(null);
            setRoomOverview(null);
          }}
        >
          {loadingRoom && <LoadingBox />}
          {!loadingRoom && roomOverview && (
            <>
              {roomOverview.requests && roomOverview.requests.length > 0 ? (
                <div className="maint-req-list">
                  {roomOverview.requests.map((req) => {
                    const statusMeta = getMaintenanceStatusMeta(req.status);
                    const unresolved = isUnresolvedMaintenanceStatus(req.status);
                    const isSaving = updatingId === req.id;

                    return (
                      <div
                        key={req.id}
                        className={`maint-req-card ${unresolved ? 'unresolved' : ''}`}
                      >
                        <div className="maint-req-top">
                          <div className="maint-req-title">
                            {req.asset_name || req.item_name || 'Maintenance Request'}
                          </div>
                          <span className={`badge badge-${statusMeta.tone}`}>
                            {statusMeta.label}
                          </span>
                        </div>

                        <p className="maint-req-desc">{req.issue}</p>

                        <div className="maint-req-footer">
                          <div className="maint-req-meta">
                            <span>
                              Student: <strong>{req.student_name || 'Hostel Staff'}</strong>
                            </span>
                            <span>
                              Reg No: <strong>{req.register_number || '—'}</strong>
                            </span>
                            <span>
                              Submitted: <strong>{formatDateTime(req.created_at, '—')}</strong>
                            </span>
                          </div>

                          <div className="maint-status-control">
                            <label
                              htmlFor={`maint-status-${req.id}`}
                              className="text-sm text-secondary"
                            >
                              Status:
                            </label>
                            <select
                              id={`maint-status-${req.id}`}
                              className="input maint-status-select"
                              value={statusMeta.value}
                              disabled={isSaving}
                              onChange={(e) => handleStatusChange(req.id, e.target.value)}
                            >
                              {MAINTENANCE_STATUS_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-sm text-secondary">
                  No maintenance requests recorded for Room {roomOverview.room?.room_number}.
                </p>
              )}
            </>
          )}
        </Modal>
      )}
    </AppLayout>
  );
}
