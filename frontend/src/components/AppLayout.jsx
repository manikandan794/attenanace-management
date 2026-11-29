import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const ADMIN_TABS = [
  { to: 'dashboard', label: 'Dashboard' },
  { to: 'attendance', label: 'Attendance' },
  { to: 'students', label: 'Students' },
  { to: 'registration', label: 'Registration' },
  { to: 'rooms', label: 'Rooms' },
  { to: 'inventory', label: 'Inventory' },
  { to: 'mess', label: 'Mess' },
  { to: 'complaints', label: 'Complaints' },
  { to: 'maintenance', label: 'Maintenance' },
  { to: 'leave', label: 'Leave' },
  { to: 'gate-passes', label: 'Gate Passes' },
  { to: 'visitors', label: 'Visitors' },
  { to: 'announcements', label: 'Announcements' },
  { to: 'reports', label: 'Reports' },
  { to: 'audit-logs', label: 'Audit Log' },
];

const STUDENT_TABS = [
  { to: 'dashboard', label: 'Dashboard' },
  { to: 'attendance', label: 'Attendance' },
  { to: 'face-register', label: 'Face Access' },
  { to: 'complaints', label: 'Complaints' },
  { to: 'maintenance', label: 'Maintenance' },
  { to: 'leave', label: 'Leave' },
  { to: 'gate-passes', label: 'Gate Passes' },
  { to: 'announcements', label: 'Announcements' },
];

export default function AppLayout({ children }) {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // Scope menu state to pathname so navigation automatically closes the drawer without an effect.
  const [menuState, setMenuState] = useState({ open: false, path: '' });
  const mobileMenuOpen = menuState.open && menuState.path === location.pathname;

  const role = session?.role;
  const base = `/${role}/${session?.hostelCode?.toLowerCase()}`;
  const tabs = role === 'admin' ? ADMIN_TABS : STUDENT_TABS;
  const userName = role === 'admin' ? session?.profile?.username : session?.profile?.name;

  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') setMenuState({ open: false, path: '' });
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileMenuOpen]);

  const toggleMenu = () => {
    setMenuState((prev) =>
      prev.open && prev.path === location.pathname
        ? { open: false, path: '' }
        : { open: true, path: location.pathname },
    );
  };

  const handleLogout = () => {
    setMenuState({ open: false, path: '' });
    logout();
    navigate('/');
  };

  const isTabActive = (tabTo) => {
    const target = `${base}/${tabTo}`;
    return location.pathname === target || location.pathname.startsWith(`${target}/`);
  };

  return (
    <div className="page-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-badge" aria-hidden="true">RC</div>
          <div className="brand-copy">
            <div className="brand-title">RRASE College of Engineering</div>
            <div className="brand-subtitle">Hostel Management System</div>
          </div>
        </div>

        <div className="topbar-actions">
          <span className="hostel-chip">{session?.hostelName || session?.hostelCode}</span>
          <span className="text-sm text-secondary topbar-username">{userName}</span>
          <button type="button" className="btn btn-secondary btn-sm topbar-logout-desktop" onClick={handleLogout}>
            Logout
          </button>
          <button
            type="button"
            className="app-hamburger-btn"
            aria-label={mobileMenuOpen ? 'Close menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            aria-controls="app-mobile-nav"
            onClick={toggleMenu}
          >
            <span aria-hidden="true">{mobileMenuOpen ? '✕' : '☰'}</span>
          </button>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Module Navigation">
        {tabs.map((tab) => {
          const active = isTabActive(tab.to);
          return (
            <Link key={tab.to} to={`${base}/${tab.to}`} className={`nav-tab ${active ? 'active' : ''}`}>
              {tab.label}
            </Link>
          );
        })}
      </nav>

      {mobileMenuOpen && (
        <nav id="app-mobile-nav" className="app-mobile-drawer" aria-label="Mobile Module Navigation">
          <div className="app-mobile-meta">
            <div className="flex flex-wrap gap-8" style={{ alignItems: 'center' }}>
              <span className="hostel-chip">{session?.hostelName || session?.hostelCode}</span>
              <span className="text-sm text-secondary">{userName}</span>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
              Logout
            </button>
          </div>
          <div className="app-mobile-grid">
            {tabs.map((tab) => {
              const active = isTabActive(tab.to);
              return (
                <Link
                  key={tab.to}
                  to={`${base}/${tab.to}`}
                  className={`app-mobile-tab ${active ? 'active' : ''}`}
                >
                  {tab.label}
                </Link>
              );
            })}
          </div>
        </nav>
      )}

      <main className="page-content">{children}</main>
    </div>
  );
}
