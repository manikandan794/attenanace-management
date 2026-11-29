import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listGatePasses, approveGatePass, rejectGatePass } from '../../api/requests';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../utils/dateTime';

export default function AdminGatePasses() {
  const { hostel } = useParams();
  const { data, loading, error, reload } = useApi(listGatePasses.bind(null, undefined), [hostel]);
  const toast = useToast();

  const act = async (fn, label) => {
    try {
      await fn();
      toast.success(label);
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <h1 className="section-title">Gate Passes</h1>
      <p className="section-sub">Review and approve student gate pass requests.</p>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No gate pass requests."
            columns={[
              { key: 'reason', label: 'Reason' },
              { key: 'departure_time', label: 'Departure', render: (r) => formatDateTime(r.departure_time) },
              { key: 'destination', label: 'Destination' },
              { key: 'status', label: 'Status', render: (r) => <Badge status={r.status} /> },
              {
                key: 'actions', label: 'Action',
                render: (r) => r.status === 'PENDING' ? (
                  <div className="flex gap-8">
                    <button className="btn btn-primary btn-sm" onClick={() => act(() => approveGatePass(r.id), 'Gate pass approved.')}>Approve</button>
                    <button className="btn btn-danger btn-sm" onClick={() => act(() => rejectGatePass(r.id), 'Gate pass rejected.')}>Reject</button>
                  </div>
                ) : '-',
              },
            ]}
            rows={data}
          />
        </div>
      )}
    </AppLayout>
  );
}
