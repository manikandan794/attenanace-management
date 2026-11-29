import { useState } from 'react';
import Modal from './Modal';
import { deleteStudent } from '../api/students';
import { useToast } from '../context/ToastContext';

export default function DeleteStudentModal({ student, hostel, onClose, onDeleted }) {
  const toast = useToast();
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const studentPk = student.student_pk || student.id;

  const handleDelete = async () => {
    if (!confirmed) return;
    setSubmitting(true);
    try {
      const result = await deleteStudent(studentPk);
      if (result.action === 'deleted') {
        toast.success(result.message || `Student ${student.name} permanently deleted.`);
      } else {
        toast.success(result.message || `Student ${student.name} archived and deactivated.`);
      }
      onDeleted(result);
    } catch (err) {
      toast.error(err.message || 'Failed to remove student.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Remove Student" onClose={onClose}>
      <div className="card mb-16" style={{ background: 'var(--surface-2, rgba(255, 255, 255, 0.03))' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '8px 16px', fontSize: '14px' }}>
          <span className="text-secondary">Student Name:</span>
          <strong>{student.name}</strong>

          <span className="text-secondary">Register Number:</span>
          <span className="font-mono" style={{ fontWeight: 600 }}>{student.register_number}</span>

          <span className="text-secondary">Hostel:</span>
          <span style={{ textTransform: 'capitalize' }}>{hostel || student.hostel || 'Hostel'}</span>

          <span className="text-secondary">Assigned Room:</span>
          <span>{student.room ? `Room ${student.room}` : 'None'}</span>
        </div>
      </div>

      <div
        className="card mb-16"
        style={{
          borderLeft: '4px solid var(--warning, #f59e0b)',
          background: 'rgba(245, 158, 11, 0.08)',
          padding: '12px 16px',
        }}
      >
        <div style={{ fontWeight: 600, color: 'var(--warning, #f59e0b)', marginBottom: 4 }}>
          Safety &amp; Compliance Policy
        </div>
        <p className="text-sm text-secondary" style={{ margin: 0, lineHeight: 1.5 }}>
          If this student has <strong>zero historical activity</strong> (e.g. test account created by mistake),
          the record will be <strong>permanently deleted</strong>.<br />
          If this student has <strong>existing records</strong> (attendance, mess, leaves, complaints, maintenance),
          the account will be <strong>archived and deactivated</strong>, any assigned room freed, and historical
          audit records preserved.
        </p>
      </div>

      <div className="field mb-16" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <input
          type="checkbox"
          id="confirm-delete-check"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
          style={{ width: 18, height: 18, cursor: 'pointer' }}
        />
        <label htmlFor="confirm-delete-check" style={{ cursor: 'pointer', userSelect: 'none', margin: 0, fontSize: 13 }}>
          I understand and confirm removing or archiving this student.
        </label>
      </div>

      <div className="flex gap-8" style={{ justifyContent: 'flex-end' }}>
        <button className="btn btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button
          className="btn btn-danger"
          disabled={!confirmed || submitting}
          onClick={handleDelete}
        >
          {submitting ? 'Processing...' : 'Delete / Archive Student'}
        </button>
      </div>
    </Modal>
  );
}
