import { client } from './client';

export const listRooms = (activeOnly = false) =>
  client.get('/api/v1/rooms', { params: { active_only: activeOnly } }).then((r) => r.data);

export const createRoom = (payload) => client.post('/api/v1/rooms', payload).then((r) => r.data);

export const getRoomDetails = (roomId) => client.get(`/api/v1/rooms/${roomId}`).then((r) => r.data);

export const updateRoom = (roomId, payload) => client.patch(`/api/v1/rooms/${roomId}`, payload).then((r) => r.data);

export const deleteRoom = (roomId) => client.delete(`/api/v1/rooms/${roomId}`).then((r) => r.data);

export const assignRoom = (studentPk, roomId) =>

  client.post('/api/v1/rooms/assign', { student_pk: studentPk, room_id: roomId }).then((r) => r.data);

export const transferRoom = (studentPk, destinationRoomId, reason) =>
  client.post('/api/v1/rooms/transfer', {
    student_pk: studentPk, destination_room_id: destinationRoomId, reason,
  }).then((r) => r.data);

export const myRoom = () => client.get('/api/v1/rooms/me/current').then((r) => r.data);

export const listRequirements = () => client.get('/api/v1/room-requirements').then((r) => r.data);

export const createRequirement = (payload) => client.post('/api/v1/room-requirements', payload).then((r) => r.data);

export const updateRequirement = (id, payload) => client.patch(`/api/v1/room-requirements/${id}`, payload).then((r) => r.data);

export const deleteRequirement = (id) => client.delete(`/api/v1/room-requirements/${id}`).then((r) => r.data);

export const setRoomItem = (roomId, payload) =>
  client.put(`/api/v1/room-requirements/rooms/${roomId}/items`, payload).then((r) => r.data);

export const deleteRoomItem = (roomId, requirementId) =>
  client.delete(`/api/v1/room-requirements/rooms/${roomId}/items/${requirementId}`).then((r) => r.data);

// Upgraded room-based inventory APIs
export const getInventoryDashboard = () =>
  client.get('/api/v1/room-requirements/dashboard').then((r) => r.data);

export const getRoomInventory = (roomId) =>
  client.get(`/api/v1/room-requirements/rooms/${roomId}`).then((r) => r.data);

export const upsertRoomInventoryItem = (roomId, payload) =>
  client.post(`/api/v1/room-requirements/rooms/${roomId}/items`, payload).then((r) => r.data);

export const patchRoomInventoryItem = (roomId, itemId, payload) =>
  client.patch(`/api/v1/room-requirements/rooms/${roomId}/items/${itemId}`, payload).then((r) => r.data);

export const deleteRoomInventoryItemById = (roomId, itemId) =>
  client.delete(`/api/v1/room-requirements/rooms/${roomId}/item/${itemId}`).then((r) => r.data);

export const bulkApplyInventory = (payload) =>
  client.post('/api/v1/room-requirements/bulk', payload).then((r) => r.data);

export const getInventoryHistory = (roomId = null) =>
  client
    .get('/api/v1/room-requirements/history', { params: roomId ? { room_id: roomId } : {} })
    .then((r) => r.data);

