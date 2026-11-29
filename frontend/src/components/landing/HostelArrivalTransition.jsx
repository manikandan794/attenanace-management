import { useEffect, useState, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import boysArrivalImg from '../../assets/cinematic/boys_arrival.jpg';
import girlsArrivalImg from '../../assets/cinematic/girls_arrival.jpg';

export default function HostelArrivalTransition({ hostelType, onCancel }) {
  const navigate = useNavigate();
  const [progress, setProgress] = useState(0);
  const [stageIndex, setStageIndex] = useState(0);
  const completedRef = useRef(false);

  const isBoys = hostelType === 'boys';
  const arrivalImg = isBoys ? boysArrivalImg : girlsArrivalImg;

  const title = isBoys
    ? "Boys Hostel • Men's Residence Arrival"
    : "Girls Hostel • Women's Residence Arrival";

  const stages = isBoys
    ? [
        {
          tag: 'Move-in Day Arrival',
          caption: 'A proud father and young student arrive with luggage at RRASE Men’s Residence on induction day.',
        },
        {
          tag: 'Campus Entry Walk',
          caption: 'Accompanied by his parent, the student proceeds along the illuminated walkway towards the main hostel portico.',
        },
        {
          tag: 'Gateway & Biometric Access',
          caption: 'Entering the secure residential portal. Preparing AI face recognition and student authentication...',
        },
      ]
    : [
        {
          tag: 'Move-in Day Arrival',
          caption: 'A caring mother and young student arrive with luggage at RRASE Women’s Residence on induction day.',
        },
        {
          tag: 'Campus Entry Walk',
          caption: 'Accompanied by her parent, the student proceeds across the peaceful courtyard toward the secure reception portico.',
        },
        {
          tag: 'Gateway & Biometric Access',
          caption: 'Entering the protected residential portal. Preparing AI face recognition and student authentication...',
        },
      ];

  const handleFinish = useCallback(() => {
    if (completedRef.current) return;
    completedRef.current = true;
    navigate(`/auth/${hostelType}`);
  }, [navigate, hostelType]);

  useEffect(() => {
    const duration = 4200; // 4.2s cinematic sequence
    const interval = 50;
    const step = (interval / duration) * 100;

    const timer = setInterval(() => {
      setProgress((prev) => {
        const next = prev + step;
        if (next >= 100) {
          clearInterval(timer);
          handleFinish();
          return 100;
        }

        if (next > 66) setStageIndex(2);
        else if (next > 33) setStageIndex(1);
        else setStageIndex(0);

        return next;
      });
    }, interval);

    return () => clearInterval(timer);
  }, [hostelType, handleFinish]);

  const currentStage = stages[stageIndex] || stages[0];

  return (
    <div
      className="cin-arrival-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="cin-arrival-modal-window">
        {onCancel && (
          <button
            type="button"
            className="cin-arrival-skip-btn"
            style={{
              position: 'absolute',
              top: 20,
              right: 20,
              zIndex: 10,
              borderRadius: '50%',
              width: 36,
              height: 36,
              padding: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
            onClick={onCancel}
            aria-label="Close transition"
          >
            &#10005;
          </button>
        )}

        <img
          src={arrivalImg}
          alt={title}
          className="cin-arrival-media"
        />
        <div className="cin-arrival-gradient" />

        <div className="cin-arrival-content">
          <div className="cin-arrival-stage-tag">
            <span>&#9679;</span>
            <span>{currentStage.tag}</span>
          </div>

          <h2 className="cin-arrival-title">{title}</h2>
          <p className="cin-arrival-caption">{currentStage.caption}</p>

          <div className="cin-arrival-progress-wrap">
            <div
              className="cin-arrival-progress-track"
              role="progressbar"
              aria-valuenow={Math.round(progress)}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className="cin-arrival-progress-bar"
                style={{ width: `${progress}%` }}
              />
            </div>

            <button
              type="button"
              className="cin-arrival-skip-btn"
              onClick={handleFinish}
            >
              Continue to Login &rarr;
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
