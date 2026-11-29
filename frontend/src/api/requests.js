import { client } from './client';

// --- Leave ---
export const createLeave = (payload) => client.post('/api/v1/leave', payload).then((r) => r.data);
export const myLeaveRequests = () => client.get('/api/v1/leave/me').then((r) => r.data);
export const cancelLeave = (id) => client.post(`/api/v1/leave/${id}/cancel`).then((r) => r.data);
export const listLeaveRequests = (statusFilter) =>
  client.get('/api/v1/leave', { params: statusFilter ? { status_filter: statusFilter } : {} }).then((r) => r.data);
export const approveLeave = (id, remarks) => client.post(`/api/v1/leave/${id}/approve`, { remarks }).then((r) => r.data);
export const rejectLeave = (id, remarks) => client.post(`/api/v1/leave/${id}/reject`, { remarks }).then((r) => r.data);

// --- Gate Passes ---
export const createGatePass = (payload) => client.post('/api/v1/gate-passes', payload).then((r) => r.data);
export const myGatePasses = () => client.get('/api/v1/gate-passes/me').then((r) => r.data);
export const cancelGatePass = (id) => client.post(`/api/v1/gate-passes/${id}/cancel`).then((r) => r.data);
export const listGatePasses = (statusFilter) =>
  client.get('/api/v1/gate-passes', { params: statusFilter ? { status_filter: statusFilter } : {} }).then((r) => r.data);
export const approveGatePass = (id, remarks) =>
  client.post(`/api/v1/gate-passes/${id}/approve`, { remarks }).then((r) => r.data);
export const rejectGatePass = (id, remarks) =>
  client.post(`/api/v1/gate-passes/${id}/reject`, { remarks }).then((r) => r.data);

// --- Visitors ---
export const recordVisitor = (payload) => client.post('/api/v1/visitors', payload).then((r) => r.data);
export const recordVisitorExit = (id) => client.post(`/api/v1/visitors/${id}/exit`, {}).then((r) => r.data);
export const listVisitors = () => client.get('/api/v1/visitors').then((r) => r.data);

// --- Announcements ---
export const createAnnouncement = (payload) => client.post('/api/v1/announcements', payload).then((r) => r.data);
export const listAnnouncementsAdmin = () => client.get('/api/v1/announcements').then((r) => r.data);
export const deactivateAnnouncement = (id) =>
  client.patch(`/api/v1/announcements/${id}/deactivate`).then((r) => r.data);
export const myAnnouncements = () => client.get('/api/v1/announcements/me').then((r) => r.data);
