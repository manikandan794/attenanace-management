import { useEffect, useState } from 'react';
import Modal from './Modal';
import { updateStudent, getStudentOptions } from '../api/students';
import { useToast } from '../context/ToastContext';

export default function EditStudentModal({ student, studentPk, onClose, onUpdated }) {
  const toast = useToast();
  const targetPk = studentPk || student.student_pk || student.id;

  const [form, setForm] = useState({
    name: student.name || '',
    student_mobile: student.student_mobile || '',
    email: student.email || '',
    parent_name: student.parent_name || '',
    parent_mobile: student.parent_mobile || '',
    year_id: student.year_id || '',
    department_id: student.department_id || '',
  });
  const [options, setOptions] = useState({ years: [], departments: [] });
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    getStudentOptions().then(setOptions).catch(() => {});
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const payload = {
        name: form.name,
        student_mobile: form.student_mobile || null,
        email: form.email || null,
        parent_name: form.parent_name || null,
        parent_mobile: form.parent_mobile || null,
        year_id: form.year_id ? Number(form.year_id) : null,
        department_id: form.department_id ? Number(form.department_id) : null,
      };
      await updateStudent(targetPk, payload);
      toast.success('Student details updated.');
      onUpdated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Edit Student Profile" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Full Name</label>
          <input
            className="input"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Year</label>
            <select
              className="input"
              value={form.year_id}
              onChange={(e) => setForm({ ...form, year_id: e.target.value })}
            >
              <option value="">Select Year...</option>
              {(options.years || []).map((y) => (
                <option key={y.id} value={y.id}>{y.label}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Department</label>
            <select
              className="input"
              value={form.department_id}
              onChange={(e) => setForm({ ...form, department_id: e.target.value })}
            >
              <option value="">Select Department...</option>
              {(options.departments || []).map((d) => (
                <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
              ))}
            </select>
          </div>
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Student Mobile</label>
            <input
              className="input"
              value={form.student_mobile}
              onChange={(e) => setForm({ ...form, student_mobile: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Email</label>
            <input
              className="input"
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Parent/Guardian Name</label>
            <input
              className="input"
              value={form.parent_name}
              onChange={(e) => setForm({ ...form, parent_name: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Parent/Guardian Mobile</label>
            <input
              className="input"
              value={form.parent_mobile}
              onChange={(e) => setForm({ ...form, parent_mobile: e.target.value })}
            />
          </div>
        </div>
        <div className="flex gap-8 mt-16" style={{ justifyContent: 'flex-end' }}>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? 'Saving...' : 'Save Changes'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
