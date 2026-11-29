import { useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listComplaints, updateComplaintStatus } from '../../api/hostelOps';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

const COMPLAINT_TRANSITIONS = {
  OPEN: ['IN_PROGRESS', 'RESOLVED', 'CLOSED'],
  IN_PROGRESS: ['RESOLVED', 'CLOSED'],
  RESOLVED: ['REOPENED', 'CLOSED'],
  REOPENED: ['IN_PROGRESS', 'RESOLVED', 'CLOSED'],
  CLOSED: ['REOPENED'],
};

export default function AdminComplaints() {
  const { hostel } = useParams();
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const complaints = useApi(listComplaints.bind(null, undefined), [hostel]);
  const [respondTarget, setRespondTarget] = useState(null);
  const [viewDetailTarget, setViewDetailTarget] = useState(null);

  const changeStatus = async (complaint, newStatus) => {
    // Open modal to capture admin response for any status update
    setRespondTarget({ complaint, newStatus });
  };

  const filtered = (complaints.data || []).filter((c) => {
    if (statusFilter !== 'ALL' && c.status !== statusFilter) return false;
    if (search) {
      const q = search.toLowerCase();
      const matchName = c.student_name?.toLowerCase().includes(q);
      const matchReg = c.register_number?.toLowerCase().includes(q);
      const matchTitle = c.title?.toLowerCase().includes(q);
      const matchRoom = c.room_number?.toLowerCase().includes(q);
      if (!matchName && !matchReg && !matchTitle && !matchRoom) return false;
    }
    return true;
  });

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">Student Complaints & Grievances</h1>
          <p className="section-sub">
            Review, investigate, and resolve complaints submitted by hostel residents.
          </p>
        </div>

        <div className="filter-toolbar">
          <input
            className="input"
            placeholder="Search student, reg no, room..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ width: 240 }}
          />

          <select
            className="input"
            style={{ width: 160 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="ALL">All Statuses</option>
            <option value="OPEN">Open</option>
            <option value="IN_PROGRESS">In Progress</option>
            <option value="RESOLVED">Resolved</option>
            <option value="CLOSED">Closed</option>
          </select>
        </div>
      </div>

      {complaints.loading && <LoadingBox />}
      {complaints.error && <ErrorBox error={complaints.error} onRetry={complaints.reload} />}

      {complaints.data && (
        <div className="card">
          <div className="p-16 border-b border-slate-100 dark:border-slate-800 flex-between">
            <span className="text-sm font-semibold text-slate-700 dark:text-slate-300">
              Total Complaints: {filtered.length}
            </span>
          </div>

          <DataTable
            emptyLabel="No complaints found."
            columns={[
              {
                key: 'id',
                label: 'ID',
                render: (r) => <span className="font-mono text-xs">#{r.id}</span>,
              },
              {
                key: 'student',
                label: 'Student',
                render: (r) => (
                  <div>
                    <div className="font-medium text-slate-800 dark:text-slate-200">
                      {r.student_name || 'Anonymous / Student'}
                    </div>
                    <div className="text-xs text-slate-400 font-mono">
                      {r.register_number || '-'}
                    </div>
                  </div>
                ),
              },
              {
                key: 'room',
                label: 'Room',
                render: (r) => (
                  <span className="font-medium text-slate-700 dark:text-slate-300">
                    {r.room_number ? `Room ${r.room_number}` : '-'}
                  </span>
                ),
              },
              {
                key: 'title',
                label: 'Complaint & Details',
                render: (r) => (
                  <div className="max-w-md">
                    <div
                      className="font-semibold text-sm text-slate-800 dark:text-slate-200 cursor-pointer hover:underline"
                      onClick={() => setViewDetailTarget(r)}
                    >
                      {r.title}
                    </div>
                    {r.description && (
                      <p className="text-xs text-slate-500 dark:text-slate-400 line-clamp-2 mt-2">
                        {r.description}
                      </p>
                    )}
                    {r.admin_response && (
                      <div className="text-xs text-emerald-600 dark:text-emerald-400 mt-4 p-4 bg-emerald-50 dark:bg-emerald-950/20 rounded">
                        <strong>Response:</strong> {r.admin_response}
                      </div>
                    )}
                  </div>
                ),
              },
              {
                key: 'priority',
                label: 'Priority',
                render: (r) => (
                  <span
                    className={`badge ${
                      r.priority === 'Urgent'
                        ? 'badge-danger'
                        : r.priority === 'High'
                        ? 'badge-warning'
                        : 'badge-neutral'
                    }`}
                  >
                    {r.priority}
                  </span>
                ),
              },
              {
                key: 'status',
                label: 'Status',
                render: (r) => <Badge status={r.status} />,
              },
              {
                key: 'created_at',
                label: 'Submitted At',
                render: (r) => (
                  <span className="text-xs text-slate-500 whitespace-nowrap">
                    {formatDateTime(r.created_at)}
                  </span>
                ),
              },
              {
                key: 'actions',
                label: 'Update Status',
                render: (r) => (
                  <div className="flex items-center gap-8">
                    <select
                      className="input input-sm"
                      style={{ width: 140, fontSize: 12 }}
                      value=""
                      onChange={(e) => e.target.value && changeStatus(r, e.target.value)}
                    >
                      <option value="">Update to...</option>
                      {(COMPLAINT_TRANSITIONS[r.status] || []).map((s) => (
                        <option key={s} value={s}>
                          {s.replace('_', ' ')}
                        </option>
                      ))}
                    </select>
                  </div>
                ),
              },
            ]}
            rows={filtered}
          />
        </div>
      )}

      {/* Complaint Detail Modal */}
      {viewDetailTarget && (
        <Modal
          title={`Complaint #${viewDetailTarget.id}`}
          onClose={() => setViewDetailTarget(null)}
        >
          <div className="space-y-16 text-sm">
            <div className="flex-between flex-wrap gap-8 pb-12 border-b border-slate-100 dark:border-slate-800">
              <div>
                <span className="text-xs text-slate-400">Student:</span>
                <div className="font-bold text-slate-800 dark:text-slate-100">
                  {viewDetailTarget.student_name} ({viewDetailTarget.register_number})
                </div>
              </div>
              <div>
                <span className="text-xs text-slate-400">Allocated Room:</span>
                <div className="font-bold text-slate-800 dark:text-slate-100">
                  {viewDetailTarget.room_number ? `Room ${viewDetailTarget.room_number}` : 'N/A'}
                </div>
              </div>
              <div>
                <span className="text-xs text-slate-400">Status:</span>
                <div><Badge status={viewDetailTarget.status} /></div>
              </div>
            </div>

            <div>
              <span className="text-xs text-slate-400 font-semibold uppercase tracking-wider">Title</span>
              <p className="font-semibold text-base text-slate-800 dark:text-slate-200 mt-2">
                {viewDetailTarget.title}
              </p>
            </div>

            <div>
              <span className="text-xs text-slate-400 font-semibold uppercase tracking-wider">Description</span>
              <p className="text-slate-700 dark:text-slate-300 whitespace-pre-wrap mt-4 p-12 rounded bg-slate-50 dark:bg-slate-800">
                {viewDetailTarget.description || 'No detailed description provided.'}
              </p>
            </div>

            {viewDetailTarget.admin_response && (
              <div>
                <span className="text-xs text-emerald-600 font-semibold uppercase tracking-wider">Admin Response</span>
                <p className="text-emerald-800 dark:text-emerald-200 mt-4 p-12 rounded bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800">
                  {viewDetailTarget.admin_response}
                </p>
              </div>
            )}

            <div className="text-xs text-slate-400 flex-between pt-12 border-t border-slate-100 dark:border-slate-800">
              <span>Submitted: {formatDateTime(viewDetailTarget.created_at)}</span>
              {viewDetailTarget.resolved_at && (
                <span>Resolved: {formatDateTime(viewDetailTarget.resolved_at)}</span>
              )}
            </div>

            <div className="flex gap-8 pt-8">
              <button
                className="btn btn-primary btn-block"
                onClick={() => {
                  setRespondTarget({ complaint: viewDetailTarget, newStatus: viewDetailTarget.status });
                  setViewDetailTarget(null);
                }}
              >
                Respond / Update Status
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Status & Response Modal */}
      {respondTarget && (
        <RespondModal
          target={respondTarget}
          onClose={() => setRespondTarget(null)}
          onDone={() => {
            setRespondTarget(null);
            complaints.reload();
          }}
        />
      )}
    </AppLayout>
  );
}

function RespondModal({ target, onClose, onDone }) {
  const toast = useToast();
  const { complaint, newStatus } = target;
  const [status, setStatus] = useState(newStatus || complaint.status);
  const [response, setResponse] = useState(complaint.admin_response || '');
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await updateComplaintStatus(complaint.id, {
        status,
        admin_response: response.trim() || undefined,
      });
      toast.success('Complaint updated successfully.');
      onDone();
    } catch (err) {
      toast.error(err.message || 'Failed to update complaint.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Respond to Complaint #${complaint.id}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-16">
        <div>
          <div className="text-sm font-semibold text-slate-800 dark:text-slate-200">
            {complaint.title}
          </div>
          <div className="text-xs text-slate-400 mt-2">
            By: {complaint.student_name} (Room {complaint.room_number || 'N/A'})
          </div>
        </div>

        <div className="field">
          <label className="font-medium text-sm">Status</label>
          <select
            className="input"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="OPEN">Open</option>
            <option value="IN_PROGRESS">In Progress</option>
            <option value="RESOLVED">Resolved</option>
            <option value="CLOSED">Closed</option>
            <option value="REOPENED">Reopened</option>
          </select>
        </div>

        <div className="field">
          <label className="font-medium text-sm">Admin Response / Action Taken</label>
          <textarea
            className="input"
            rows={4}
            value={response}
            onChange={(e) => setResponse(e.target.value)}
            placeholder="Explain action taken, resolution, or instructions for the student..."
          />
        </div>

        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving Response...' : 'Save & Update'}
        </button>
      </form>
    </Modal>
  );
}
