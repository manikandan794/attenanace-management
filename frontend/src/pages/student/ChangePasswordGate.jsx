import { useState } from 'react';
import { Navigate, useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import * as authApi from '../../api/auth';

export default function ChangePasswordGate() {
  const { hostel } = useParams();
  const { session, isAuthenticated, clearMustChangePassword } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [newPassword, setNewPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (!isAuthenticated || session.role !== 'student') {
    return <Navigate to="/" replace />;
  }
  if (!session.mustChangePassword) {
    return <Navigate to={`/student/${hostel}/dashboard`} replace />;
  }

  const submit = async (e) => {
    e.preventDefault();
    if (!newPassword || newPassword.length < 8) {
      toast.error('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirm) {
      toast.error("Passwords don't match.");
      return;
    }
    setSubmitting(true);
    try {
      await authApi.studentChangePassword(newPassword);
      clearMustChangePassword();
      toast.success('Password updated.');
      navigate(`/student/${hostel}/dashboard`);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Set a new password</h2>
          <p className="text-sm text-secondary">
            You&apos;re using a temporary password. Please set your own new permanent password to continue.
          </p>
          <form onSubmit={submit}>
            <div className="field">
              <label>New Password</label>
              <input className="input" type="password" minLength={8} required value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)} />
            </div>
            <div className="field">
              <label>Confirm New Password</label>
              <input className="input" type="password" minLength={8} required value={confirm}
                onChange={(e) => setConfirm(e.target.value)} />
            </div>
            <button className="btn btn-primary btn-block" disabled={submitting}>
              {submitting ? 'Saving...' : 'Set Password'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
