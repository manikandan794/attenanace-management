const STATUS_MAP = {
  OPEN: 'warning', PENDING: 'warning', IN_PROGRESS: 'info', REOPENED: 'warning',
  APPROVED: 'success', RESOLVED: 'success', SENT: 'success', ACCEPTED: 'success',
  AVAILABLE: 'success', PARTIALLY_FILLED: 'warning', FULL: 'danger', STAFF_ROOM: 'info',
  REJECTED: 'danger', CANCELLED: 'neutral', CLOSED: 'neutral', FAILED: 'danger', DISABLED: 'neutral',
  ENABLED: 'success',
};

export default function Badge({ status, children }) {
  const tone = STATUS_MAP[status] || 'neutral';
  return <span className={`badge badge-${tone}`}>{children || status?.replace(/_/g, ' ')}</span>;
}
