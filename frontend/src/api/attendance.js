import { client } from './client';

export const getFaceStatus = () =>
  client.get('/api/v1/face/status').then((r) => r.data);

export const registerOwnFace = (imageDataUrl) =>
  client.post('/api/v1/face/register', { image_data_url: imageDataUrl }).then((r) => r.data);

export const deleteOwnFaceRegistration = () =>
  client.delete('/api/v1/face/register').then((r) => r.data);

export const registerFaceForStudent = (studentPk, imageDataUrl) =>
  client.post(`/api/v1/face/register/${studentPk}`, { image_data_url: imageDataUrl }).then((r) => r.data);

export const deleteFaceRegistration = (studentPk) =>
  client.delete(`/api/v1/face/register/${studentPk}`).then((r) => r.data);

export const markAttendance = (imageDataUrl) =>
  client.post('/api/v1/attendance/mark', { image_data_url: imageDataUrl }).then((r) => r.data);

export const markAttendanceKioskFrame = (
  imageDataUrl,
  trackId = null,
  signal = undefined,
  roi = null,
  roiCropped = false
) =>
  client
    .post(
      '/api/v1/attendance/kiosk/frame',
      { image_data_url: imageDataUrl, track_id: trackId, roi, roi_cropped: roiCropped },
      { signal }
    )
    .then((r) => r.data);

export const resetAttendanceKiosk = () =>
  client.post('/api/v1/attendance/kiosk/reset').then((r) => r.data);

export const extraModeStatus = () => client.get('/api/v1/attendance/extra-mode/status').then((r) => r.data);

export const extraModeEnable = (data) =>
  client
    .post('/api/v1/attendance/extra-mode/enable', typeof data === 'string' ? { reason: data } : data)
    .then((r) => r.data);

export const extraModeDisable = () => client.post('/api/v1/attendance/extra-mode/disable').then((r) => r.data);

export const myAttendance = () => client.get('/api/v1/attendance/me').then((r) => r.data);

// Mess APIs
export const getMessMeals = () => client.get('/api/v1/mess/meals').then((r) => r.data);

export const createMessMeal = (data) => client.post('/api/v1/mess/meals', data).then((r) => r.data);

export const updateMessMeal = (mealId, data) => client.patch(`/api/v1/mess/meals/${mealId}`, data).then((r) => r.data);

export const deleteMessMeal = (mealId) => client.delete(`/api/v1/mess/meals/${mealId}`).then((r) => r.data);

export const messOverrideStatus = () => client.get('/api/v1/mess/override/status').then((r) => r.data);

export const messOverrideEnable = (data) => client.post('/api/v1/mess/override/enable', data).then((r) => r.data);

export const messOverrideDisable = () => client.post('/api/v1/mess/override/disable').then((r) => r.data);

export const markMessKioskFrame = (
  imageDataUrl,
  trackId = null,
  signal = undefined,
  roi = null,
  roiCropped = false
) =>
  client
    .post(
      '/api/v1/mess/kiosk/frame',
      { image_data_url: imageDataUrl, track_id: trackId, roi, roi_cropped: roiCropped },
      { signal }
    )
    .then((r) => r.data);

export const resetMessKiosk = (confirmedStudentPk = null) =>
  client
    .post('/api/v1/mess/kiosk/reset', confirmedStudentPk != null ? { confirmed_student_pk: confirmedStudentPk } : undefined)
    .then((r) => r.data);

