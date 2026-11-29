import { useState } from 'react';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { myLeaveRequests, createLeave, cancelLeave } from '../../api/requests';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/dateTime';

export default function StudentLeave() {
  const { data, loading, error, reload } = useApi(myLeaveRequests, []);
  const [showNew, setShowNew] = useState(false);
  const toast = useToast();

  const cancel = async (id) => {
    try {
      await cancelLeave(id);
      toast.success('Leave request cancelled.');
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">My Leave Requests</h1>
          <p className="section-sub">Apply for leave and track approval status.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowNew(true)}>+ Apply for Leave</button>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No leave requests yet."
            columns={[
              { key: 'from_date', label: 'From', render: (r) => formatDate(r.from_date) },
              { key: 'to_date', label: 'To', render: (r) => formatDate(r.to_date) },
              { key: 'reason', label: 'Reason' },
              { key: 'status', label: 'Status', render: (r) => <Badge status={r.status} /> },
              {
                key: 'actions', label: 'Action',
                render: (r) => r.status === 'PENDING' ? (
                  <button className="btn btn-danger btn-sm" onClick={() => cancel(r.id)}>Cancel</button>
                ) : '-',
              },
            ]}
            rows={data}
          />
        </div>
      )}

      {showNew && <NewLeaveModal onClose={() => setShowNew(false)} onCreated={() => { setShowNew(false); reload(); }} />}
    </AppLayout>
  );
}

function NewLeaveModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ from_date: '', to_date: '', reason: '', destination: '', emergency_contact: '' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createLeave(form);
      toast.success('Leave request submitted.');
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Apply for Leave" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <div className="field"><label>From</label>
            <input className="input" type="date" required value={form.from_date} onChange={(e) => setForm({ ...form, from_date: e.target.value })} />
          </div>
          <div className="field"><label>To</label>
            <input className="input" type="date" required value={form.to_date} onChange={(e) => setForm({ ...form, to_date: e.target.value })} />
          </div>
        </div>
        <div className="field"><label>Reason</label>
          <textarea className="input" required value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
        </div>
        <div className="field"><label>Destination</label>
          <input className="input" value={form.destination} onChange={(e) => setForm({ ...form, destination: e.target.value })} />
        </div>
        <div className="field"><label>Emergency Contact</label>
          <input className="input" value={form.emergency_contact} onChange={(e) => setForm({ ...form, emergency_contact: e.target.value })} />
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>{submitting ? 'Submitting...' : 'Submit'}</button>
      </form>
    </Modal>
  );
}
