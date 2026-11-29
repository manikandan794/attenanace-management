import { client } from './client';

export const adminLogin = (hostelCode, username, password) =>
  client.post('/api/v1/auth/admin/login', { hostel_code: hostelCode, username, password }).then((r) => r.data);

export const adminMe = () => client.get('/api/v1/auth/admin/me').then((r) => r.data);

export const adminChangePassword = (currentPassword, newPassword) =>
  client.post('/api/v1/auth/admin/change-password', {
    current_password: currentPassword, new_password: newPassword,
  }).then((r) => r.data);

// NOTE: there is no student self-registration endpoint anymore - student
// accounts are admin-controlled (created directly by admin, or approved
// from a public registration-form submission). See api/students.js and
// api/registration.js.

export const studentLogin = (hostelCode, registerNumber, password) =>
  client.post('/api/v1/auth/student/login', {
    hostel_code: hostelCode, register_number: registerNumber, password,
  }).then((r) => r.data);

export const studentMe = () => client.get('/api/v1/auth/student/me').then((r) => r.data);

export const studentChangePassword = (newPassword, currentPassword) =>
  client.post('/api/v1/auth/student/change-password', {
    current_password: currentPassword || undefined, new_password: newPassword,
  }).then((r) => r.data);

export const refreshSession = (refreshToken) =>
  client.post('/api/v1/auth/refresh', refreshToken ? { refresh_token: refreshToken } : {}).then((r) => r.data);

export const logoutApi = () =>
  client.post('/api/v1/auth/logout').then((r) => r.data).catch(() => ({}));
