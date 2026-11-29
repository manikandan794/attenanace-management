import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import '../styles/cinematic-landing.css';

import CinematicSequenceCanvas from '../components/landing/CinematicSequenceCanvas';
import CinematicNavbar from '../components/landing/CinematicNavbar';
import ScrollProgressIndicator from '../components/landing/ScrollProgressIndicator';
import HostelSelectionCards from '../components/landing/HostelSelectionCards';
import HostelArrivalTransition from '../components/landing/HostelArrivalTransition';

export default function Landing() {
  const navigate = useNavigate();
  const { session, isAuthenticated } = useAuth();

  const [stageBucket, setStageBucket] = useState(0);
  const [hasScrolled, setHasScrolled] = useState(false);
  const [activeChapter, setActiveChapter] = useState(0);
  const [transitionHostel, setTransitionHostel] = useState(null); // 'boys' | 'girls' | null
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  );

  const stageRef = useRef(null);
  const selectionRef = useRef(null);
  const academicsRef = useRef(null);
  const lifestyleRef = useRef(null);

  // Sync OS reduced-motion preference dynamically
  useEffect(() => {
    if (!window.matchMedia) return undefined;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = (e) => setReducedMotion(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  // Track which major page chapter is in view for side dot navigation
  useEffect(() => {
    const handleChapterScroll = () => {
      const winH = window.innerHeight;
      const selectionTop = selectionRef.current ? selectionRef.current.getBoundingClientRect().top : Infinity;
      const academicsTop = academicsRef.current ? academicsRef.current.getBoundingClientRect().top : Infinity;

      if (academicsTop <= winH * 0.45) {
        setActiveChapter(2);
      } else if (selectionTop <= winH * 0.45) {
        setActiveChapter(1);
      } else {
        setActiveChapter(0);
      }
    };

    window.addEventListener('scroll', handleChapterScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleChapterScroll);
  }, []);

  const handleScrollStateChange = useCallback(({ stageBucket: nextBucket, hasScrolled: nextScrolled }) => {
    setStageBucket(nextBucket);
    setHasScrolled(nextScrolled);
  }, []);

  const scrollToSection = useCallback((sectionId) => {
    let target = null;
    if (sectionId === 'hero') target = stageRef.current;
    else if (sectionId === 'selection') target = selectionRef.current;
    else if (sectionId === 'academics') target = academicsRef.current;
    else if (sectionId === 'lifestyle') target = lifestyleRef.current;

    if (target) {
      target.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
    }
  }, [reducedMotion]);

  const handleSelectHostel = (hostelType) => {
    setTransitionHostel(hostelType);
  };

  return (
    <div className="cinematic-landing-root">
      {/* 1. TOP NAVBAR */}
      <CinematicNavbar onScrollToSection={scrollToSection} />

      {/* 3. ACTIVE SESSION BANNER */}
      {isAuthenticated && session?.role && session?.hostelCode && (
        <aside className="cin-active-session-banner" role="status">
          <div className="cin-session-status-dot" aria-hidden="true" />
          <div className="cin-session-info">
            Active Session:{' '}
            <span className="cin-session-user">
              {session.profile?.name || session.profile?.username || 'User'}
            </span>{' '}
            ({session.hostelName || session.hostelCode} &bull; {session.role.toUpperCase()})
          </div>
          <button
            type="button"
            className="cin-session-action-btn"
            onClick={() => navigate(`/${session.role}/${session.hostelCode.toLowerCase()}/dashboard`)}
          >
            Dashboard &rarr;
          </button>
        </aside>
      )}

      {/* 4. DESKTOP SECTION DOTS */}
      <ScrollProgressIndicator activeChapter={activeChapter} onSelectChapter={scrollToSection} />

      {/* 5. FULL-SCREEN SCROLL-CONTROLLED 3D WALKTHROUGH HERO STAGE */}
      <section
        ref={stageRef}
        id="hero"
        className={`cin-scroll-stage ${reducedMotion ? 'reduced-motion' : ''}`}
        aria-label="RRASE Hostel Architectural Walkthrough"
      >
        <CinematicSequenceCanvas
          stageRef={stageRef}
          reducedMotion={reducedMotion}
          onScrollStateChange={handleScrollStateChange}
        />

        {/* Scroll-synchronized minimal HTML overlays (never duplicating built-in 3D cards) */}
        <div className="cin-stage-hud" aria-live="polite">
          {/* Opening Welcome Card (Frames 001-021 before 3D cards appear) */}
          <div className={`cin-hud-welcome ${stageBucket === 0 ? 'visible' : ''}`}>
            <div className="cin-hud-eyebrow">Anna University Affiliated &bull; Padappai, Chennai</div>
            <h1 className="cin-hud-title">Welcome to RRASE Hostel</h1>
            <p className="cin-hud-subtitle">
              Scroll to walk through our modern campus residence portico, smart biometric security, and connected student living atrium.
            </p>
            <div className="cin-hud-actions">
              <button
                type="button"
                className="cin-btn-primary cin-btn-sm"
                onClick={() => scrollToSection('selection')}
              >
                Select Residence &darr;
              </button>
            </div>
          </div>

          {/* Mess Highlight Caption (opposite side of right-hand Mess 3D card around frames 135-165) */}
          <div className={`cin-hud-caption ${stageBucket === 2 ? 'visible' : ''}`}>
            <div className="cin-hud-eyebrow">Automated Dining Hall</div>
            <h2 className="cin-hud-caption-title">Smart Mess Management</h2>
            <p className="cin-hud-caption-text">
              Touchless face recognition dining pass verification for nutritious daily breakfast, lunch, and dinner.
            </p>
          </div>

          {/* Final Frame Continuation Cue leading straight into Boys/Girls selection below */}
          <div className={`cin-hud-arrival ${stageBucket === 4 ? 'visible' : ''}`}>
            <button
              type="button"
              className="cin-hud-continue-btn"
              onClick={() => scrollToSection('selection')}
            >
              <span>Choose Your Residence Below</span>
              <span aria-hidden="true">&darr;</span>
            </button>
          </div>

          {/* Minimal Scroll-to-Explore Indicator (fades naturally once user starts scrolling) */}
          {!reducedMotion && (
            <div className={`cin-scroll-prompt ${hasScrolled ? 'hidden' : ''}`} aria-hidden={hasScrolled}>
              <span className="cin-scroll-prompt-text">Scroll to Explore</span>
              <span className="cin-scroll-prompt-arrow">&darr;</span>
            </div>
          )}
        </div>
      </section>

      {/* 6. NATURAL CONTINUATION: HOSTEL SELECTION SECTION (BLUSH & CHARCOAL) */}
      <main className="cin-content-flow">
        <section ref={selectionRef} id="selection" className="cin-section">
          <div className="cin-chapter-container">
            <div className="cin-section-tag">Campus Residence Entry</div>
            <h2 className="cin-section-heading">Select Your Hostel</h2>
            <p className="cin-section-desc">
              Choose Boys Hostel or Girls Hostel below to enter your dedicated portal for Admin and Student login.
            </p>

            <HostelSelectionCards onSelectHostel={handleSelectHostel} />
          </div>
        </section>

        {/* CHAPTER 2: ACADEMIC & INSTITUTIONAL EXCELLENCE */}
        <section ref={academicsRef} id="academics" className="cin-section cin-section-tinted">
          <div className="cin-chapter-container">
            <div className="cin-section-tag">Campus Infrastructure &amp; Faculty</div>
            <h2 className="cin-section-heading">Architectural &amp; Academic Distinction</h2>
            <p className="cin-section-desc">
              Situated on the Tambaram-Oragadam Highway, RRASE College of Engineering delivers
              technical education alongside safe, well-governed campus residences.
            </p>

            <div className="cin-grid-3">
              <div className="cin-feature-card">
                <div className="cin-card-icon" aria-hidden="true">&#128187;</div>
                <h3 className="cin-card-title">Engineering Disciplines</h3>
                <p className="cin-card-text">
                  AIDS — Artificial Intelligence &amp; Data Science, CSE, Cyber Security, ECE,
                  EEE, IT, Mechanical, Civil Engineering, and Management Studies.
                </p>
              </div>

              <div className="cin-feature-card">
                <div className="cin-card-icon" aria-hidden="true">&#9889;</div>
                <h3 className="cin-card-title">Connected Residence Wi-Fi</h3>
                <p className="cin-card-text">
                  Campus fiber network linking research laboratories, study halls, and residential wings
                  with continuous academic connectivity.
                </p>
              </div>

              <div className="cin-feature-card">
                <div className="cin-card-icon" aria-hidden="true">&#127942;</div>
                <h3 className="cin-card-title">Library &amp; Recreation</h3>
                <p className="cin-card-text">
                  Central technical library, indoor study lounges, athletic grounds, and structured
                  collegiate transport services.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* CHAPTER 3: RESIDENTIAL LIFE & GOVERNANCE */}
        <section ref={lifestyleRef} id="lifestyle" className="cin-section">
          <div className="cin-chapter-container">
            <div className="cin-section-tag">Smart Residential Governance</div>
            <h2 className="cin-section-heading">Safe, Connected Hostel Living</h2>
            <p className="cin-section-desc">
              Real-time biometric attendance, digital room and inventory tracking, hygienic mess automation,
              and parent-transparent gate pass workflows.
            </p>

            <div className="cin-grid-3">
              <div className="cin-feature-card">
                <div className="cin-card-icon" aria-hidden="true">&#129302;</div>
                <h3 className="cin-card-title">AI Face Attendance</h3>
                <p className="cin-card-text">
                  Touchless evening roll-call kiosks powered by InsightFace embeddings for fast, accurate verification.
                </p>
              </div>

              <div className="cin-feature-card">
                <div className="cin-card-icon" aria-hidden="true">&#127829;</div>
                <h3 className="cin-card-title">Automated Mess Dining</h3>
                <p className="cin-card-text">
                  One-scan daily meal verification across breakfast, lunch, and dinner with manual confirmation guards.
                </p>
              </div>

              <div className="cin-feature-card">
                <div className="cin-card-icon" aria-hidden="true">&#128273;</div>
                <h3 className="cin-card-title">Rooms, Maintenance &amp; Passes</h3>
                <p className="cin-card-text">
                  Room allocations, asset inventory, instant repair tracking, and digital leave &amp; gate pass approvals.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* FOOTER */}
        <footer className="cin-footer-section" role="contentinfo">
          <div className="cin-footer-grid">
            <div className="cin-footer-info">
              <div className="cin-brand-wrap" style={{ marginBottom: 14 }}>
                <div className="cin-brand-icon" aria-hidden="true">R</div>
                <div className="cin-brand-text">
                  <span className="cin-brand-name">RRASE College of Engineering</span>
                  <span className="cin-brand-sub">Approved by AICTE &bull; Anna University Affiliated</span>
                </div>
              </div>
              <p>
                Padappai, Tambaram-Oragadam Highway, Chennai – 601 301, Tamil Nadu, India.
                Modern digital hostel governance for Boys Hostel and Girls Hostel communities.
              </p>
            </div>

            <div className="cin-footer-links-col">
              <h4>Residential Portals</h4>
              <ul>
                <li>
                  <button type="button" className="cin-nav-link" onClick={() => handleSelectHostel('boys')}>
                    Boys Hostel Portal
                  </button>
                </li>
                <li>
                  <button type="button" className="cin-nav-link" onClick={() => handleSelectHostel('girls')}>
                    Girls Hostel Portal
                  </button>
                </li>
                <li>
                  <button type="button" className="cin-nav-link" onClick={() => navigate('/auth/boys')}>
                    Admin &amp; Student Login
                  </button>
                </li>
              </ul>
            </div>

            <div className="cin-footer-links-col">
              <h4>Sections</h4>
              <ul>
                <li>
                  <a href="#hero" onClick={(e) => { e.preventDefault(); scrollToSection('hero'); }}>
                    Campus Walkthrough
                  </a>
                </li>
                <li>
                  <a href="#selection" onClick={(e) => { e.preventDefault(); scrollToSection('selection'); }}>
                    Select Hostel
                  </a>
                </li>
                <li>
                  <a href="#academics" onClick={(e) => { e.preventDefault(); scrollToSection('academics'); }}>
                    Academics &amp; Campus
                  </a>
                </li>
              </ul>
            </div>
          </div>

          <div className="cin-footer-bottom">
            <div>&copy; 2026 RRASE College of Engineering. All rights reserved.</div>
            <div>Hostel Management System</div>
          </div>
        </footer>
      </main>

      {/* 7. ARRIVAL TRANSITION MODAL */}
      {transitionHostel && (
        <HostelArrivalTransition
          hostelType={transitionHostel}
          onCancel={() => setTransitionHostel(null)}
        />
      )}
    </div>
  );
}
