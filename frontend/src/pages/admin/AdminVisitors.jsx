import { useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listVisitors, recordVisitor, recordVisitorExit } from '../../api/requests';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

export default function AdminVisitors() {
  const { hostel } = useParams();
  const { data, loading, error, reload } = useApi(listVisitors, [hostel]);
  const [showNew, setShowNew] = useState(false);
  const toast = useToast();

  const markExit = async (id) => {
    try {
      await recordVisitorExit(id);
      toast.success('Exit time recorded.');
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">Visitor Management</h1>
          <p className="section-sub">Record and track visitors to the hostel.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowNew(true)}>+ Record Visitor</button>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No visitors recorded."
            columns={[
              { key: 'visitor_name', label: 'Visitor' }, { key: 'phone', label: 'Phone' },
              { key: 'purpose', label: 'Purpose' },
              { key: 'entry_time', label: 'Entry', render: (r) => formatDateTime(r.entry_time) },
              { key: 'exit_time', label: 'Exit', render: (r) => r.exit_time ? formatDateTime(r.exit_time) : '-' },
              {
                key: 'actions', label: 'Action',
                render: (r) => !r.exit_time ? (
                  <button className="btn btn-secondary btn-sm" onClick={() => markExit(r.id)}>Record Exit</button>
                ) : '-',
              },
            ]}
            rows={data}
          />
        </div>
      )}

      {showNew && <NewVisitorModal onClose={() => setShowNew(false)} onCreated={() => { setShowNew(false); reload(); }} />}
    </AppLayout>
  );
}

function NewVisitorModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ visitor_name: '', phone: '', student_pk: '', purpose: '' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await recordVisitor({ ...form, student_pk: Number(form.student_pk) });
      toast.success('Visitor recorded.');
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Record Visitor" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field"><label>Visitor Name</label>
          <input className="input" required value={form.visitor_name} onChange={(e) => setForm({ ...form, visitor_name: e.target.value })} />
        </div>
        <div className="field"><label>Phone</label>
          <input className="input" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        </div>
        <div className="field"><label>Student internal ID (numeric)</label>
          <input className="input" required value={form.student_pk} onChange={(e) => setForm({ ...form, student_pk: e.target.value })} />
        </div>
        <div className="field"><label>Purpose</label>
          <input className="input" value={form.purpose} onChange={(e) => setForm({ ...form, purpose: e.target.value })} />
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>{submitting ? 'Saving...' : 'Record'}</button>
      </form>
    </Modal>
  );
}
