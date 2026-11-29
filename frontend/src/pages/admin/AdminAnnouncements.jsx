import { useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listAnnouncementsAdmin, createAnnouncement, deactivateAnnouncement } from '../../api/requests';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/dateTime';

export default function AdminAnnouncements() {
  const { hostel } = useParams();
  const { data, loading, error, reload } = useApi(listAnnouncementsAdmin, [hostel]);
  const [showNew, setShowNew] = useState(false);
  const toast = useToast();

  const deactivate = async (id) => {
    try {
      await deactivateAnnouncement(id);
      toast.success('Announcement deactivated.');
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">Announcements</h1>
          <p className="section-sub">Hostel-wide notices visible to students.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowNew(true)}>+ New Announcement</button>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No announcements yet."
            columns={[
              { key: 'title', label: 'Title' }, { key: 'priority', label: 'Priority' },
              { key: 'active', label: 'Status', render: (r) => <Badge status={r.active ? 'APPROVED' : 'CANCELLED'}>{r.active ? 'Active' : 'Inactive'}</Badge> },
              { key: 'expires_at', label: 'Expires', render: (r) => r.expires_at ? formatDate(r.expires_at) : 'Never' },
              {
                key: 'actions', label: 'Action',
                render: (r) => r.active ? <button className="btn btn-secondary btn-sm" onClick={() => deactivate(r.id)}>Deactivate</button> : '-',
              },
            ]}
            rows={data}
          />
        </div>
      )}

      {showNew && <NewAnnouncementModal onClose={() => setShowNew(false)} onCreated={() => { setShowNew(false); reload(); }} />}
    </AppLayout>
  );
}

function NewAnnouncementModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ title: '', message: '', priority: 'Normal', expires_at: '' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createAnnouncement({ ...form, expires_at: form.expires_at ? new Date(form.expires_at).toISOString() : null });
      toast.success('Announcement published.');
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="New Announcement" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field"><label>Title</label>
          <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </div>
        <div className="field"><label>Message</label>
          <textarea className="input" required value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} />
        </div>
        <div className="form-grid">
          <div className="field"><label>Priority</label>
            <select className="input" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
              {['Low', 'Normal', 'High', 'Urgent'].map((p) => <option key={p}>{p}</option>)}
            </select>
          </div>
          <div className="field"><label>Expires (optional)</label>
            <input className="input" type="date" value={form.expires_at} onChange={(e) => setForm({ ...form, expires_at: e.target.value })} />
          </div>
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>{submitting ? 'Publishing...' : 'Publish'}</button>
      </form>
    </Modal>
  );
}
