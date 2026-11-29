import { Navigate, useParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

/**
 * Guards a route to a specific role ('admin' | 'student') and, when the
 * route includes a :hostel param, to that hostel's own session only - a
 * Boys session can never render a /girls/... route and vice versa.
 *
 * Section 8: a student who still has must_change_password set is routed
 * to the forced password-change gate before anything else, no matter
 * which page they tried to open first.
 */
export default function ProtectedRoute({ role, children }) {
  const { session, isAuthenticated } = useAuth();
  const { hostel } = useParams();

  if (!isAuthenticated) {
    const targetHostel = hostel || session?.hostelCode?.toLowerCase() || 'boys';
    return <Navigate to={`/auth/${targetHostel}`} replace />;
  }
  if (role && session.role !== role) {
    const targetHostel = session?.hostelCode?.toLowerCase() || 'boys';
    return <Navigate to={`/${session.role}/${targetHostel}/dashboard`} replace />;
  }
  if (hostel && session.hostelCode?.toLowerCase() !== hostel.toLowerCase()) {
    const targetHostel = session?.hostelCode?.toLowerCase() || 'boys';
    return <Navigate to={`/${session.role}/${targetHostel}/dashboard`} replace />;
  }
  if (session.role === 'student' && session.mustChangePassword) {
    return <Navigate to={`/student/${hostel}/change-password`} replace />;
  }
  return children;
}
