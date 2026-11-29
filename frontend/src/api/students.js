import { client } from './client';

export const listStudents = (params = {}) => client.get('/api/v1/students', { params }).then((r) => r.data);

export const getStudentOptions = () => client.get('/api/v1/students/meta/options').then((r) => r.data);

export const createStudent = (payload) => client.post('/api/v1/students', payload).then((r) => r.data);

export const getStudentProfile = (studentPk) => client.get(`/api/v1/students/${studentPk}`).then((r) => r.data);

export const updateStudent = (studentPk, payload) =>
  client.patch(`/api/v1/students/${studentPk}`, payload).then((r) => r.data);

export const resetStudentPassword = (studentPk) =>
  client.post(`/api/v1/students/${studentPk}/reset-password`).then((r) => r.data);

export const uploadStudentPhoto = (studentPk, file) => {
  const formData = new FormData();
  formData.append('file', file);
  return client.post(`/api/v1/students/${studentPk}/photo`, formData, {
    headers: { 'Content-Type': undefined },
  }).then((r) => r.data);
};

export const deleteStudent = (studentPk) =>
  client.delete(`/api/v1/students/${studentPk}`).then((r) => r.data);

