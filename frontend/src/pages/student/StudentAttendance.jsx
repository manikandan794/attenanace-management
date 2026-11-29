import AppLayout from '../../components/AppLayout';
import DataTable from '../../components/DataTable';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { myAttendance } from '../../api/attendance';
import Badge from '../../components/Badge';

export default function StudentAttendance() {
  const { data, loading, error, reload } = useApi(myAttendance, []);

  return (
    <AppLayout>
      <h1 className="section-title">My Attendance</h1>
      <p className="section-sub">Your attendance history, most recent first.</p>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No attendance recorded yet."
            columns={[
              { key: 'date', label: 'Date' },
              { key: 'time', label: 'Time' },
              { key: 'type', label: 'Type', render: (r) => <Badge status={r.type === 'Extra' ? 'IN_PROGRESS' : 'APPROVED'}>{r.type}</Badge> },
              { key: 'confidence', label: 'Confidence', render: (r) => r.confidence ? `${(r.confidence * 100).toFixed(1)}%` : '-' },
            ]}
            rows={data.map((r, i) => ({ ...r, id: i }))}
          />
        </div>
      )}
    </AppLayout>
  );
}
