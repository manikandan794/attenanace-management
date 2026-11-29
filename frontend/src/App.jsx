import { useLayoutEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import ProtectedRoute from './components/ProtectedRoute';
import AppErrorBoundary from './components/AppErrorBoundary';

import Landing from './pages/Landing';
import HostelAuth from './pages/HostelAuth';
import PublicRegistrationForm from './pages/PublicRegistrationForm';

import AdminDashboard from './pages/admin/AdminDashboard';
import AdminAttendance from './pages/admin/AdminAttendance';
import AdminStudents from './pages/admin/AdminStudents';
import AdminStudentProfile from './pages/admin/AdminStudentProfile';
import AdminRegistration from './pages/admin/AdminRegistration';
import AdminRooms from './pages/admin/AdminRooms';
import RoomDetail from './pages/admin/RoomDetail';
import AdminInventory from './pages/admin/AdminInventory';
import AdminRoomInventory from './pages/admin/AdminRoomInventory';
import AdminMess from './pages/admin/AdminMess';
import AdminComplaints from './pages/admin/AdminComplaints';
import AdminMaintenance from './pages/admin/AdminMaintenance';
import AdminLeave from './pages/admin/AdminLeave';
import AdminGatePasses from './pages/admin/AdminGatePasses';
import AdminVisitors from './pages/admin/AdminVisitors';
import AdminAnnouncements from './pages/admin/AdminAnnouncements';
import AdminReports from './pages/admin/AdminReports';
import AdminAuditLogs from './pages/admin/AdminAuditLogs';

import StudentDashboard from './pages/student/StudentDashboard';
import StudentAttendance from './pages/student/StudentAttendance';
import FaceRegister from './pages/student/FaceRegister';
import StudentComplaints from './pages/student/StudentComplaints';
import StudentMaintenance from './pages/student/StudentMaintenance';
import StudentLeave from './pages/student/StudentLeave';
import StudentGatePasses from './pages/student/StudentGatePasses';
import StudentAnnouncements from './pages/student/StudentAnnouncements';
import ChangePasswordGate from './pages/student/ChangePasswordGate';

function RouteThemeManager() {
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    const theme = pathname === '/' ? 'blush' : 'emerald';
    document.documentElement.setAttribute('data-theme', theme);
  }, [pathname]);
  return null;
}

function AppFallback() {
  const { session, isAuthenticated } = useAuth();
  if (isAuthenticated && session?.role && session?.hostelCode) {
    return <Navigate to={`/${session.role}/${session.hostelCode.toLowerCase()}/dashboard`} replace />;
  }
  return <Navigate to="/" replace />;
}

function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <RouteThemeManager />
          <AppErrorBoundary>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/auth/:hostel" element={<HostelAuth />} />
              <Route path="/register/:token" element={<PublicRegistrationForm />} />

              <Route path="/admin/:hostel/dashboard" element={<ProtectedRoute role="admin"><AdminDashboard /></ProtectedRoute>} />
              <Route path="/admin/:hostel/attendance" element={<ProtectedRoute role="admin"><AdminAttendance /></ProtectedRoute>} />
              <Route path="/admin/:hostel/students" element={<ProtectedRoute role="admin"><AdminStudents /></ProtectedRoute>} />
              <Route path="/admin/:hostel/students/:studentPk" element={<ProtectedRoute role="admin"><AdminStudentProfile /></ProtectedRoute>} />
              <Route path="/admin/:hostel/registration" element={<ProtectedRoute role="admin"><AdminRegistration /></ProtectedRoute>} />
              <Route path="/admin/:hostel/rooms" element={<ProtectedRoute role="admin"><AdminRooms /></ProtectedRoute>} />
              <Route path="/admin/:hostel/rooms/:roomId" element={<ProtectedRoute role="admin"><RoomDetail /></ProtectedRoute>} />
              <Route path="/admin/:hostel/inventory" element={<ProtectedRoute role="admin"><AdminInventory /></ProtectedRoute>} />
              <Route path="/admin/:hostel/inventory/rooms/:roomId" element={<ProtectedRoute role="admin"><AdminRoomInventory /></ProtectedRoute>} />
              <Route path="/admin/:hostel/mess" element={<ProtectedRoute role="admin"><AdminMess /></ProtectedRoute>} />
              <Route path="/admin/:hostel/complaints" element={<ProtectedRoute role="admin"><AdminComplaints /></ProtectedRoute>} />
              <Route path="/admin/:hostel/maintenance" element={<ProtectedRoute role="admin"><AdminMaintenance /></ProtectedRoute>} />
              <Route path="/admin/:hostel/leave" element={<ProtectedRoute role="admin"><AdminLeave /></ProtectedRoute>} />
              <Route path="/admin/:hostel/gate-passes" element={<ProtectedRoute role="admin"><AdminGatePasses /></ProtectedRoute>} />
              <Route path="/admin/:hostel/visitors" element={<ProtectedRoute role="admin"><AdminVisitors /></ProtectedRoute>} />
              <Route path="/admin/:hostel/announcements" element={<ProtectedRoute role="admin"><AdminAnnouncements /></ProtectedRoute>} />
              <Route path="/admin/:hostel/reports" element={<ProtectedRoute role="admin"><AdminReports /></ProtectedRoute>} />
              <Route path="/admin/:hostel/audit-logs" element={<ProtectedRoute role="admin"><AdminAuditLogs /></ProtectedRoute>} />

              <Route path="/student/:hostel/dashboard" element={<ProtectedRoute role="student"><StudentDashboard /></ProtectedRoute>} />
              <Route path="/student/:hostel/change-password" element={<ChangePasswordGate />} />
              <Route path="/student/:hostel/attendance" element={<ProtectedRoute role="student"><StudentAttendance /></ProtectedRoute>} />
              <Route path="/student/:hostel/face-register" element={<ProtectedRoute role="student"><FaceRegister /></ProtectedRoute>} />
              <Route path="/student/:hostel/complaints" element={<ProtectedRoute role="student"><StudentComplaints /></ProtectedRoute>} />
              <Route path="/student/:hostel/maintenance" element={<ProtectedRoute role="student"><StudentMaintenance /></ProtectedRoute>} />
              <Route path="/student/:hostel/leave" element={<ProtectedRoute role="student"><StudentLeave /></ProtectedRoute>} />
              <Route path="/student/:hostel/gate-passes" element={<ProtectedRoute role="student"><StudentGatePasses /></ProtectedRoute>} />
              <Route path="/student/:hostel/announcements" element={<ProtectedRoute role="student"><StudentAnnouncements /></ProtectedRoute>} />

              <Route path="*" element={<AppFallback />} />
            </Routes>
          </AppErrorBoundary>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  );
}

export default App;
