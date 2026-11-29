import { useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listAuditLogs } from '../../api/insights';
import DataTable from '../../components/DataTable';

import { formatDateTime } from '../../utils/dateTime';

export default function AdminAuditLogs() {
  const { hostel } = useParams();
  const [moduleFilter, setModuleFilter] = useState('');
  const { data, loading, error, reload } = useApi(() => listAuditLogs(moduleFilter || undefined), [hostel, moduleFilter]);

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">Audit Log</h1>
          <p className="section-sub">Every admin action, hostel-isolated and timestamped.</p>
        </div>
        <div className="filter-toolbar">
          <select className="input" style={{ width: 200 }} value={moduleFilter} onChange={(e) => setModuleFilter(e.target.value)}>
          <option value="">All modules</option>
          {['auth', 'rooms', 'room-inventory', 'mess', 'complaints', 'maintenance', 'leave', 'gate-passes', 'announcements', 'face'].map((m) => (
            <option key={m} value={m}>{m}</option>
          ))}
        </select>
        </div>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No audit entries."
            columns={[
              { key: 'created_at', label: 'When', render: (r) => formatDateTime(r.created_at) },
              { key: 'actor_label', label: 'Actor' }, { key: 'action', label: 'Action' },
              { key: 'module', label: 'Module' }, { key: 'summary', label: 'Summary' },
            ]}
            rows={data}
          />
        </div>
      )}
    </AppLayout>
  );
}
