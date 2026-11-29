import { useState } from 'react';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { myGatePasses, createGatePass, cancelGatePass } from '../../api/requests';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

export default function StudentGatePasses() {
  const { data, loading, error, reload } = useApi(myGatePasses, []);
  const [showNew, setShowNew] = useState(false);
  const toast = useToast();

  const cancel = async (id) => {
    try {
      await cancelGatePass(id);
      toast.success('Gate pass cancelled.');
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">My Gate Passes</h1>
          <p className="section-sub">Apply for outings and track approval status.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowNew(true)}>+ Apply for Gate Pass</button>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No gate pass requests yet."
            columns={[
              { key: 'reason', label: 'Reason' },
              { key: 'departure_time', label: 'Departure', render: (r) => formatDateTime(r.departure_time) },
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

      {showNew && <NewGatePassModal onClose={() => setShowNew(false)} onCreated={() => { setShowNew(false); reload(); }} />}
    </AppLayout>
  );
}

function NewGatePassModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ reason: '', departure_time: '', expected_return_time: '', destination: '', emergency_contact: '' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createGatePass({
        ...form,
        expected_return_time: form.expected_return_time || undefined,
      });
      toast.success('Gate pass request submitted.');
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Apply for Gate Pass" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field"><label>Reason</label>
          <textarea className="input" required value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
        </div>
        <div className="form-grid">
          <div className="field"><label>Departure</label>
            <input className="input" type="datetime-local" required value={form.departure_time}
              onChange={(e) => setForm({ ...form, departure_time: e.target.value })} />
          </div>
          <div className="field"><label>Expected Return</label>
            <input className="input" type="datetime-local" value={form.expected_return_time}
              onChange={(e) => setForm({ ...form, expected_return_time: e.target.value })} />
          </div>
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
