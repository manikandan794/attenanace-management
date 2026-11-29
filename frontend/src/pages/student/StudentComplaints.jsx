import { useState } from 'react';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { myComplaints, createComplaint } from '../../api/hostelOps';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

export default function StudentComplaints() {
  const { data, loading, error, reload } = useApi(myComplaints, []);
  const [showNew, setShowNew] = useState(false);
  const [selectedComplaint, setSelectedComplaint] = useState(null);

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">My Complaints & Grievances</h1>
          <p className="section-sub">
            Submit issues and track real-time resolution status from the hostel administration.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowNew(true)}>
          + File New Complaint
        </button>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="You haven't filed any complaints."
            columns={[
              {
                key: 'title',
                label: 'Complaint',
                render: (r) => (
                  <div>
                    <div
                      className="font-semibold text-slate-800 dark:text-slate-100 cursor-pointer hover:underline"
                      onClick={() => setSelectedComplaint(r)}
                    >
                      {r.title}
                    </div>
                    {r.description && (
                      <p className="text-xs text-slate-500 line-clamp-1 mt-2">
                        {r.description}
                      </p>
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
                key: 'admin_response',
                label: 'Admin Response',
                render: (r) =>
                  r.admin_response ? (
                    <div className="text-xs font-medium text-emerald-600 dark:text-emerald-400 max-w-xs line-clamp-2">
                      {r.admin_response}
                    </div>
                  ) : (
                    <span className="text-xs text-slate-400 italic">Pending review</span>
                  ),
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
            ]}
            rows={data}
          />
        </div>
      )}

      {showNew && (
        <NewComplaintModal
          onClose={() => setShowNew(false)}
          onCreated={() => {
            setShowNew(false);
            reload();
          }}
        />
      )}

      {selectedComplaint && (
        <Modal
          title={`Complaint: ${selectedComplaint.title}`}
          onClose={() => setSelectedComplaint(null)}
        >
          <div className="space-y-16 text-sm">
            <div className="flex-between">
              <span className="text-xs text-slate-400">Status</span>
              <Badge status={selectedComplaint.status} />
            </div>

            <div>
              <span className="text-xs font-semibold uppercase text-slate-400 tracking-wider">
                Description
              </span>
              <p className="mt-4 p-12 bg-slate-50 dark:bg-slate-800 rounded text-slate-700 dark:text-slate-300 whitespace-pre-wrap">
                {selectedComplaint.description || 'No additional description provided.'}
              </p>
            </div>

            {selectedComplaint.admin_response ? (
              <div>
                <span className="text-xs font-semibold uppercase text-emerald-600 tracking-wider">
                  Admin Resolution / Response
                </span>
                <p className="mt-4 p-12 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 rounded text-emerald-900 dark:text-emerald-200">
                  {selectedComplaint.admin_response}
                </p>
              </div>
            ) : (
              <p className="text-xs text-slate-400 italic">
                Our administration has received your complaint and is currently looking into it.
              </p>
            )}

            <div className="text-xs text-slate-400 pt-8 border-t border-slate-100 dark:border-slate-800 flex-between">
              <span>Submitted: {formatDateTime(selectedComplaint.created_at)}</span>
              {selectedComplaint.resolved_at && (
                <span>Resolved: {formatDateTime(selectedComplaint.resolved_at)}</span>
              )}
            </div>
          </div>
        </Modal>
      )}
    </AppLayout>
  );
}

function NewComplaintModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ title: '', description: '', priority: 'Normal' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) {
      toast.error('Title is required');
      return;
    }
    setSubmitting(true);
    try {
      await createComplaint(form);
      toast.success('Complaint submitted successfully.');
      onCreated();
    } catch (err) {
      toast.error(err.message || 'Failed to submit complaint.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="File New Complaint" onClose={onClose}>
      <form onSubmit={submit} className="space-y-16">
        <div className="field">
          <label className="font-medium text-sm">Complaint Title / Summary</label>
          <input
            className="input"
            required
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="e.g. Water supply issue, Mess food quality, Wi-Fi connectivity"
          />
        </div>

        <div className="field">
          <label className="font-medium text-sm">Detailed Description</label>
          <textarea
            className="input"
            rows={4}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="Provide clear details to help the hostel admin resolve the issue quickly..."
          />
        </div>

        <div className="field">
          <label className="font-medium text-sm">Priority Level</label>
          <select
            className="input"
            value={form.priority}
            onChange={(e) => setForm({ ...form, priority: e.target.value })}
          >
            <option value="Low">Low - Minor feedback or suggestion</option>
            <option value="Normal">Normal - Standard inquiry</option>
            <option value="High">High - Impedes student routine</option>
            <option value="Urgent">Urgent - Emergency attention needed</option>
          </select>
        </div>

        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Submitting Complaint...' : 'Submit Complaint'}
        </button>
      </form>
    </Modal>
  );
}
