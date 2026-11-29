import { client } from './client';

// --- Admin: link management ---
export const listRegistrationLinks = () =>
  client.get('/api/v1/registration/links').then((r) => r.data);

export const createRegistrationLink = (data = {}) =>
  client.post('/api/v1/registration/links', data).then((r) => r.data);

export const deactivateRegistrationLink = (id) =>
  client.patch(`/api/v1/registration/links/${id}/deactivate`).then((r) => r.data);

export const activateRegistrationLink = (id) =>
  client.patch(`/api/v1/registration/links/${id}/activate`).then((r) => r.data);

export const deleteRegistrationLink = (id) =>
  client.delete(`/api/v1/registration/links/${id}`).then((r) => r.data);

// --- Public: the form itself (no auth) ---
export const getPublicFormInfo = (token) =>
  client.get(`/api/v1/registration/public/${token}`).then((r) => r.data);

export const submitRegistration = (token, formValues, photoFile) => {
  const formData = new FormData();
  Object.entries(formValues).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') formData.append(key, value);
  });
  if (photoFile) formData.append('photo', photoFile);
  return client.post(`/api/v1/registration/public/${token}/submit`, formData, {
    headers: { 'Content-Type': undefined },
  }).then((r) => r.data);
};

// --- Admin: review queue ---
export const listPendingRegistrations = (statusFilter) =>
  client.get('/api/v1/registration/pending', {
    params: statusFilter ? { status_filter: statusFilter } : {},
  }).then((r) => r.data);

export const approvePendingRegistration = (id) =>
  client.post(`/api/v1/registration/pending/${id}/approve`).then((r) => r.data);

export const rejectPendingRegistration = (id, note) =>
  client.post(`/api/v1/registration/pending/${id}/reject`, { note }).then((r) => r.data);

export function resolveRegistrationUrl(link) {
  if (!link) return '';
  const formPath = link.form_path || (link.token ? `/register/${link.token}` : '');
  const envPublic = (import.meta.env.VITE_PUBLIC_FRONTEND_URL || '').trim().replace(/\/+$/, '');
  if (envPublic) return `${envPublic}${formPath}`;
  if (link.public_url) return link.public_url;
  if (typeof window !== 'undefined' && window.location?.origin) {
    return `${window.location.origin}${formPath}`;
  }
  return formPath;
}
