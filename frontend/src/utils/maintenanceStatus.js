export const MAINTENANCE_STATUS_OPTIONS = [
  { value: 'OPEN', label: 'Received' },
  { value: 'IN_PROGRESS', label: 'Ongoing' },
  { value: 'RESOLVED', label: 'Resolved' },
];

export function getMaintenanceStatusMeta(status) {
  switch (status) {
    case 'IN_PROGRESS':
      return { value: 'IN_PROGRESS', label: 'Ongoing', tone: 'info' };
    case 'RESOLVED':
    case 'CLOSED':
      return { value: 'RESOLVED', label: 'Resolved', tone: 'success' };
    case 'OPEN':
    default:
      return { value: 'OPEN', label: 'Received', tone: 'warning' };
  }
}

export function isUnresolvedMaintenanceStatus(status) {
  return status === 'OPEN' || status === 'IN_PROGRESS';
}
