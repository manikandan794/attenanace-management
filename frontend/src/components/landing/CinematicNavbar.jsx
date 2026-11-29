import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function CinematicNavbar({ onScrollToSection }) {
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const goSection = (id) => {
    setMenuOpen(false);
    onScrollToSection(id);
  };

  return (
    <header className="cin-navbar" role="banner">
      <div className="cin-navbar-inner">
        <a
          href="#hero"
          className="cin-brand-wrap"
          onClick={(e) => {
            e.preventDefault();
            goSection('hero');
          }}
        >
          <div className="cin-brand-icon" aria-hidden="true">R</div>
          <div className="cin-brand-text">
            <span className="cin-brand-name">RRASE College of Engineering</span>
            <span className="cin-brand-sub">Anna University Affiliated • Padappai</span>
          </div>
        </a>

        <nav className="cin-nav-links" aria-label="Main Navigation">
          <button type="button" className="cin-nav-link" onClick={() => goSection('academics')}>
            Academics
          </button>
          <button type="button" className="cin-nav-link" onClick={() => goSection('lifestyle')}>
            Residential Life
          </button>
          <button type="button" className="cin-nav-link" onClick={() => goSection('selection')}>
            Hostel Wings
          </button>
          <button
            type="button"
            className="cin-nav-link"
            onClick={() => navigate('/auth/boys')}
            title="Administrative Portal Access"
          >
            Admin Portal
          </button>
        </nav>

        <div className="cin-nav-actions">
          <button
            type="button"
            className="cin-nav-cta"
            onClick={() => goSection('selection')}
          >
            <span>Select Residence</span>
            <span aria-hidden="true">&darr;</span>
          </button>

          <button
            type="button"
            className="cin-nav-hamburger"
            aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={menuOpen}
            aria-controls="cin-mobile-drawer"
            onClick={() => setMenuOpen((prev) => !prev)}
          >
            <span aria-hidden="true">{menuOpen ? '✕' : '☰'}</span>
          </button>
        </div>
      </div>

      {menuOpen && (
        <nav id="cin-mobile-drawer" className="cin-mobile-drawer" aria-label="Mobile Navigation">
          <button type="button" className="cin-mobile-link" onClick={() => goSection('academics')}>
            Academics
          </button>
          <button type="button" className="cin-mobile-link" onClick={() => goSection('lifestyle')}>
            Residential Life
          </button>
          <button type="button" className="cin-mobile-link" onClick={() => goSection('selection')}>
            Hostel Wings
          </button>
          <button
            type="button"
            className="cin-mobile-link"
            onClick={() => {
              setMenuOpen(false);
              navigate('/auth/boys');
            }}
          >
            Admin Portal
          </button>
          <button
            type="button"
            className="cin-mobile-cta"
            onClick={() => goSection('selection')}
          >
            Select Residence &darr;
          </button>
        </nav>
      )}
    </header>
  );
}
