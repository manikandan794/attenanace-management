import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export default function HostelAuth() {
  const { hostel } = useParams(); // 'boys' | 'girls'
  const hostelCode = hostel?.toUpperCase();
  const navigate = useNavigate();
  const toast = useToast();
  const { adminLogin, studentLogin } = useAuth();

  const [userType, setUserType] = useState('student'); // 'admin' | 'student'
  const [submitting, setSubmitting] = useState(false);

  const [adminForm, setAdminForm] = useState({ username: 'admin', password: '' });
  const [studentForm, setStudentForm] = useState({ registerNumber: '', password: '' });

  const hostelLabel = hostelCode === 'BOYS' ? 'Boys Hostel' : 'Girls Hostel';

  useEffect(() => {
    try {
      if (sessionStorage.getItem('hostel_session_ended') === 'true') {
        sessionStorage.removeItem('hostel_session_ended');
        toast.info('Your session has ended. Please sign in again.');
      }
    } catch {}
  }, [toast]);

  const handleAdminSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await adminLogin(hostelCode, adminForm.username, adminForm.password);
      toast.success(`Welcome back, ${adminForm.username}.`);
      navigate(`/admin/${hostel}/dashboard`);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleStudentSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const session = await studentLogin(hostelCode, studentForm.registerNumber, studentForm.password);
      toast.success('Logged in successfully.');
      if (session.mustChangePassword) {
        navigate(`/student/${hostel}/change-password`);
      } else {
        navigate(`/student/${hostel}/dashboard`);
      }
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="mb-16">
          <Link
            to="/"
            className="btn btn-secondary btn-sm"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              textDecoration: 'none',
              padding: '6px 14px',
              borderRadius: 'var(--radius-sm)',
            }}
          >
            &larr; Back to Main Page
          </Link>
        </div>

        <div className="mb-16" style={{ textAlign: 'center' }}>
          <div className="landing-eyebrow">{hostelLabel}</div>
          <h2 style={{ margin: '4px 0' }}>Sign in</h2>
          <p className="text-sm text-secondary" style={{ margin: 0 }}>
            Sign in to access your {hostelLabel.toLowerCase()} portal.
          </p>
        </div>

        <div className="card">
          <div className="auth-tabs">
            <div className={`auth-tab ${userType === 'student' ? 'active' : ''}`} onClick={() => setUserType('student')}>
              Student
            </div>
            <div className={`auth-tab ${userType === 'admin' ? 'active' : ''}`} onClick={() => setUserType('admin')}>
              Admin
            </div>
          </div>

          {userType === 'admin' ? (
            <form onSubmit={handleAdminSubmit}>
              <div className="field">
                <label>Username</label>
                <input className="input" value={adminForm.username}
                  onChange={(e) => setAdminForm({ ...adminForm, username: e.target.value })} required />
              </div>
              <div className="field">
                <label>Password</label>
                <input className="input" type="password" value={adminForm.password}
                  onChange={(e) => setAdminForm({ ...adminForm, password: e.target.value })} required />
              </div>
              <button className="btn btn-primary btn-block" disabled={submitting}>
                {submitting ? 'Signing in...' : 'Sign in as Admin'}
              </button>
            </form>
          ) : (
            <>
              <form onSubmit={handleStudentSubmit}>
                <div className="field">
                  <label>Register Number</label>
                  <input className="input" value={studentForm.registerNumber}
                    onChange={(e) => setStudentForm({ ...studentForm, registerNumber: e.target.value })} required />
                </div>
                <div className="field">
                  <label>Password</label>
                  <input className="input" type="password" value={studentForm.password}
                    onChange={(e) => setStudentForm({ ...studentForm, password: e.target.value })} required />
                </div>
                <button className="btn btn-primary btn-block" disabled={submitting}>
                  {submitting ? 'Signing in...' : 'Sign in'}
                </button>
              </form>
              <p className="text-sm text-secondary mt-16" style={{ textAlign: 'center' }}>
                New students: your hostel admin creates your account, or ask them for the
                self-registration form link if your batch is using one.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
