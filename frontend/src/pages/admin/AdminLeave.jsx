import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listLeaveRequests, approveLeave, rejectLeave } from '../../api/requests';
import DataTable from '../../components/DataTable';
import Badge from '../../components/Badge';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/dateTime';

export default function AdminLeave() {
  const { hostel } = useParams();
  const { data, loading, error, reload } = useApi(listLeaveRequests.bind(null, undefined), [hostel]);
  const toast = useToast();

  const act = async (fn, id, label) => {
    try {
      await fn(id);
      toast.success(label);
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <AppLayout>
      <h1 className="section-title">Leave Requests</h1>
      <p className="section-sub">Approve or reject student leave applications.</p>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="card">
          <DataTable
            emptyLabel="No leave requests."
            columns={[
              { key: 'from_date', label: 'From', render: (r) => formatDate(r.from_date) },
              { key: 'to_date', label: 'To', render: (r) => formatDate(r.to_date) },
              { key: 'reason', label: 'Reason' },
              { key: 'status', label: 'Status', render: (r) => <Badge status={r.status} /> },
              {
                key: 'actions', label: 'Action',
                render: (r) => r.status === 'PENDING' ? (
                  <div className="flex gap-8">
                    <button className="btn btn-primary btn-sm" onClick={() => act(() => approveLeave(r.id), r.id, 'Leave approved.')}>Approve</button>
                    <button className="btn btn-danger btn-sm" onClick={() => act(() => rejectLeave(r.id), r.id, 'Leave rejected.')}>Reject</button>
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
