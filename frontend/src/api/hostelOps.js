import { client } from './client';

// --- Mess ---
export const listMeals = () => client.get('/api/v1/mess/meals').then((r) => r.data);
export const createMeal = (payload) => client.post('/api/v1/mess/meals', payload).then((r) => r.data);
export const markMess = (imageDataUrl) =>
  client.post('/api/v1/mess/mark', { image_data_url: imageDataUrl }).then((r) => r.data);

// --- Complaints ---
export const listComplaintCategories = () => client.get('/api/v1/complaints/categories').then((r) => r.data);
export const createComplaintCategory = (name) =>
  client.post('/api/v1/complaints/categories', { name }).then((r) => r.data);
export const createComplaint = (payload) => client.post('/api/v1/complaints', payload).then((r) => r.data);
export const myComplaints = () => client.get('/api/v1/complaints/me').then((r) => r.data);
export const listComplaints = (statusFilter) =>
  client.get('/api/v1/complaints', { params: statusFilter ? { status_filter: statusFilter } : {} })
    .then((r) => r.data);
export const updateComplaintStatus = (id, payload) =>
  client.patch(`/api/v1/complaints/${id}`, payload).then((r) => r.data);

// --- Maintenance ---
export const listMaintenance = () => client.get('/api/v1/maintenance').then((r) => r.data);
export const createMaintenance = (payload) => client.post('/api/v1/maintenance', payload).then((r) => r.data);
export const updateMaintenance = (id, payload) =>
  client.patch(`/api/v1/maintenance/${id}`, payload).then((r) => r.data);

export const getMyRoomMaintenance = () => client.get('/api/v1/maintenance/my-room').then((r) => r.data);
export const studentCreateMaintenance = (payload) =>
  client.post('/api/v1/maintenance/student', payload).then((r) => r.data);
export const getMyMaintenanceRequests = () =>
  client.get('/api/v1/maintenance/my-requests').then((r) => r.data);

export const listMaintenanceRooms = () => client.get('/api/v1/maintenance/rooms').then((r) => r.data);
export const getRoomMaintenanceOverview = (roomId) =>
  client.get(`/api/v1/maintenance/rooms/${roomId}`).then((r) => r.data);
export const setRoomAsset = (roomId, payload) =>
  client.post(`/api/v1/maintenance/rooms/${roomId}/assets`, payload).then((r) => r.data);

