import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { EmptyBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { myAnnouncements } from '../../api/requests';
import { formatDateTime } from '../../utils/dateTime';

export default function StudentAnnouncements() {
  const { data, loading, error, reload } = useApi(myAnnouncements, []);

  return (
    <AppLayout>
      <h1 className="section-title">Announcements</h1>
      <p className="section-sub">Notices from your hostel administration.</p>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && data.length === 0 && <EmptyBox label="No announcements right now." />}
      {data && data.length > 0 && (
        <div className="flex" style={{ flexDirection: 'column', gap: 12 }}>
          {data.map((a) => (
            <div className="card" key={a.id}>
              <div className="flex-between mb-8">
                <div className="card-title">{a.title}</div>
                <span className="badge badge-info">{a.priority}</span>
              </div>
              <p className="text-sm text-secondary" style={{ margin: 0 }}>{a.message}</p>
              <p className="text-sm text-muted mt-8" style={{ margin: 0 }}>
                {formatDateTime(a.created_at)}
              </p>
            </div>
          ))}
        </div>
      )}
    </AppLayout>
  );
}
