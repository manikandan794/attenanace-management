import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listMeals, createMeal } from '../../api/hostelOps';
import {
  updateMessMeal,
  deleteMessMeal,
  messOverrideStatus,
  messOverrideEnable,
  messOverrideDisable,
  markMessKioskFrame,
  resetMessKiosk,
} from '../../api/attendance';
import { useCamera } from '../../hooks/useCamera';
import { computeSourceRoi } from '../../utils/kioskRoi';
import { useAuth } from '../../context/AuthContext';
import Modal from '../../components/Modal';
import StudentAvatar from '../../components/StudentAvatar';
import FaceKioskCanvas from '../../components/attendance/FaceKioskCanvas';
import { useToast } from '../../context/ToastContext';
import { playSuccess, playAlreadyDone, playRejected } from '../../utils/sound';

const IDLE_DELAY_MS = 260;
const ACTIVE_DELAY_MS = 90;
const CLEAR_WAIT_DELAY_MS = 180;
const ERROR_DELAY_MS = 900;

function mapMessVisuals(res, cameraReady, running, scannerState, confirmationModal) {
  if (confirmationModal) {
    const isDup = confirmationModal.tone === 'orange';
    return {
      color: isDup ? 'orange' : 'green',
      headline: isDup ? 'Food Already Collected' : 'Food Collected Successfully',
      subline: 'Waiting for operator confirmation (OK — Next Student)...',
      state: 'WAITING_FOR_CONFIRMATION',
    };
  }
  if (!running) {
    return {
      color: 'yellow',
      headline: 'Scanner Paused',
      subline: 'Click Resume Scanner to continue mess face verification.',
      state: 'PAUSED',
    };
  }
  if (!cameraReady || !res) {
    if (scannerState === 'WAITING_FOR_NEXT_STUDENT') {
      return {
        color: 'blue',
        headline: 'Ready for Next Student',
        subline: 'Position the next student inside the Recognition Zone.',
        state: 'WAITING_FOR_NEXT_STUDENT',
      };
    }
    return {
      color: 'yellow',
      headline: 'Ready — Searching inside zone...',
      subline: 'Position your face inside the centered Recognition Zone.',
      state: 'READY',
    };
  }

  switch (res.event) {
    case 'MESS_SUCCESS':
      return {
        color: 'green',
        headline: 'Food Collected Successfully',
        subline: res.student
          ? `${res.student.name} (${res.student.register_number}) — ${res.student.meal_name}`
          : res.message || 'Meal access granted.',
        state: 'WAITING_FOR_CONFIRMATION',
      };
    case 'WAIT_FOR_CLEAR':
      return {
        color: 'blue',
        headline: 'Please Move',
        subline: 'Waiting for previous student to leave the recognition zone...',
        state: 'WAITING_FOR_NEXT_STUDENT',
      };
    case 'AWAITING_CONSENSUS':
      return {
        color: 'blue',
        headline: `Recognizing face (${res.consistency_count || 1}/${res.consistency_required || 2})...`,
        subline: 'Face detected & aligned — confirming identity.',
        state: 'VERIFYING',
      };
    case 'LOW_QUALITY':
      return {
        color: 'orange',
        headline: 'Poor face quality',
        subline: res.message || 'Look straight at the camera in clear light.',
        state: 'SCANNING',
      };
    case 'MULTIPLE_FACES':
      return {
        color: 'orange',
        headline: 'Multiple faces in zone',
        subline: 'Please verify inside the recognition zone one student at a time.',
        state: 'SCANNING',
      };
    case 'MESS_ALREADY_USED':
    case 'ALREADY_PROCESSED_RECENTLY':
      return {
        color: 'orange',
        headline: 'Food Already Collected',
        subline: res.student
          ? `${res.student.name} (${res.student.register_number}) already recorded ${res.student.meal_name}.`
          : res.message || 'Already recorded for this meal today.',
        state: 'WAITING_FOR_CONFIRMATION',
      };
    case 'NO_ACTIVE_MEAL':
      return {
        color: 'orange',
        headline: 'Meal period closed',
        subline: res.message || 'No meal period is currently active. Use Timing Override to serve outside scheduled hours.',
        state: 'SCANNING',
      };
    case 'UNKNOWN_FACE':
      return {
        color: 'red',
        headline: 'Unknown student',
        subline: res.message || 'Not recognized or unauthorized in this hostel.',
        state: 'SCANNING',
      };
    case 'AMBIGUOUS_FACE':
      return {
        color: 'red',
        headline: 'Unknown student (Uncertain match)',
        subline: res.message || 'Please look straight toward the camera in good lighting.',
        state: 'SCANNING',
      };
    case 'SPOOF_SUSPECTED':
      return {
        color: 'red',
        headline: 'Live Verification Failed',
        subline: res.message || 'Screen, photo, or frozen replay detected.',
        state: 'SCANNING',
      };
    case 'ENGINE_UNAVAILABLE':
      return {
        color: 'red',
        headline: 'Backend unavailable (503)',
        subline: res.message || 'Face recognition engine is currently unavailable.',
        state: 'ENGINE_UNAVAILABLE',
      };
    case 'BACKEND_UNAVAILABLE':
    case 'RATE_LIMITED':
    case 'INVALID_IMAGE':
    case 'SERVER_ERROR':
      return {
        color: 'red',
        headline: res.event === 'RATE_LIMITED' ? 'Slowing Scan Rate' : 'Backend unavailable',
        subline: res.message || 'Could not reach mess verification server.',
        state: res.event,
      };
    case 'NO_FACE':
    default:
      if (scannerState === 'WAITING_FOR_NEXT_STUDENT') {
        return {
          color: 'blue',
          headline: 'Ready for Next Student',
          subline: 'Recognition zone is clear — step forward for scanning.',
          state: 'WAITING_FOR_NEXT_STUDENT',
        };
      }
      return {
        color: 'yellow',
        headline: 'Searching inside zone...',
        subline: 'Position your face inside the centered Recognition Zone.',
        state: 'READY',
      };
  }
}

export default function AdminMess() {
  const { hostel } = useParams();
  const { session } = useAuth();
  const hostelLabel = session?.hostelCode === 'GIRLS' || hostel === 'girls' ? 'Girls Hostel' : 'Boys Hostel';
  const { data: meals, loading, error, reload } = useApi(listMeals, [hostel]);
  const [showKiosk, setShowKiosk] = useState(false);
  const [showNewMeal, setShowNewMeal] = useState(false);
  const [editingMeal, setEditingMeal] = useState(null);
  const [showOverrideModal, setShowOverrideModal] = useState(false);
  const [overrideStatus, setOverrideStatus] = useState(null);
  const toast = useToast();

  const fetchOverride = useCallback(() => {
    messOverrideStatus().then(setOverrideStatus).catch(() => {});
  }, []);

  useEffect(() => {
    fetchOverride();
    const refresh = () => {
      if (document.visibilityState === 'visible') {
        fetchOverride();
        reload();
      }
    };
    const interval = setInterval(refresh, 15000);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      clearInterval(interval);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [hostel, fetchOverride, reload]);

  const formattedDateLine = overrideStatus?.display_date
    ? `${overrideStatus.display_date} | ${overrideStatus.weekday || ''}`
    : meals?.[0]?.display_date
    ? `${meals[0].display_date} | ${meals[0].weekday || ''}`
    : null;

  const handleDeleteMeal = async (meal) => {
    if (!window.confirm(`Are you sure you want to delete meal period "${meal.name}"?`)) {
      return;
    }
    try {
      const res = await deleteMessMeal(meal.id);
      toast.success(res.message || 'Meal period updated.');
      reload();
      fetchOverride();
    } catch (err) {
      toast.error(err.message || 'Failed to delete meal');
    }
  };

  if (showKiosk) {
    return (
      <AppLayout>
        <MessKioskView
          hostelLabel={hostelLabel}
          overrideStatus={overrideStatus}
          onRefreshOverride={() => {
            fetchOverride();
            reload();
          }}
          onOpenOverrideModal={() => setShowOverrideModal(true)}
          onClose={() => {
            setShowKiosk(false);
            fetchOverride();
            reload();
          }}
        />
        {showOverrideModal && (
          <MessOverrideModal
            meals={meals || []}
            overrideStatus={overrideStatus}
            onClose={() => setShowOverrideModal(false)}
            onSaved={() => {
              setShowOverrideModal(false);
              fetchOverride();
            }}
          />
        )}
      </AppLayout>
    );
  }

  const openMealId = overrideStatus?.active_meal?.id ?? null;

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <div className="flex gap-8 flex-wrap" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
            {formattedDateLine && (
              <span className="mess-date-pill">{formattedDateLine}</span>
            )}
          </div>
          <h1 className="section-title">Mess Management</h1>
          <p className="section-sub">Configure meal periods, timing override, and run the biometric mess kiosk.</p>
        </div>
        <div className="flex flex-wrap gap-8" style={{ alignItems: 'center' }}>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowOverrideModal(true)}>
            {overrideStatus?.enabled ? 'Edit / Disable Override' : 'Timing Override'}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowNewMeal(true)}>
            + Meal Period
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowKiosk(true)}>
            Open Mess Kiosk
          </button>
        </div>
      </div>

      {/* Override / Active Meal Banner */}
      {overrideStatus?.enabled ? (
        <div className="badge-warning mb-16 mess-override-banner">
          <div>
            <strong>Meal Override Active:</strong> {overrideStatus.override_meal?.name || 'Configured Meal'}
            {overrideStatus.start_time && overrideStatus.end_time && (
              <span> ({overrideStatus.start_time} - {overrideStatus.end_time})</span>
            )}
            {overrideStatus.reason && <span className="text-secondary"> &middot; {overrideStatus.reason}</span>}
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={async () => {
              try {
                await messOverrideDisable();
                toast.info('Mess override disabled.');
                fetchOverride();
              } catch (e) {
                toast.error(e.message);
              }
            }}
          >
            Disable Override
          </button>
        </div>
      ) : overrideStatus?.active_meal ? (
        <div className="badge-success mb-16" style={{ padding: '10px 14px', borderRadius: 8 }}>
          Currently Open Meal: <strong>{overrideStatus.active_meal.name}</strong>
        </div>
      ) : (
        <div className="badge-neutral mb-16" style={{ padding: '10px 14px', borderRadius: 8 }}>
          No meal period is currently open. To serve outside scheduled hours, click <strong>Timing Override</strong>.
        </div>
      )}

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {meals && (
        <div className="mess-meals-grid">
          {meals.map((m) => {
            const isOpenNow = openMealId === m.id;
            return (
              <div
                key={m.id}
                className={`mess-meal-card ${isOpenNow ? 'is-open-now' : ''}`}
              >
                <div className="mess-meal-card-body">
                  <div className="mess-meal-header">
                    <h3 className="mess-meal-title">{m.name}</h3>
                    <div className="mess-meal-badges">
                      <span className={`badge ${m.active ? 'badge-info' : 'badge-neutral'}`}>
                        {m.active ? 'Enabled' : 'Disabled'}
                      </span>
                      {isOpenNow && (
                        <span className="badge badge-success">
                          Open Now
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="mess-meal-timing">
                    {m.start_time.substring(0, 5)} &ndash; {m.end_time.substring(0, 5)}
                  </div>
                  <div className="mess-meal-days">
                    Days: {m.applicable_days || 'Every day'}
                  </div>
                  <div className="mess-meal-stats">
                    <div className="mess-meal-stat">
                      <span className="mess-meal-stat-label">Collected Today</span>
                      <span className="mess-meal-stat-val collected">{m.collected_today ?? 0}</span>
                    </div>
                    <div className="mess-meal-stat">
                      <span className="mess-meal-stat-label">Not Collected</span>
                      <span className="mess-meal-stat-val">{m.not_collected_today ?? 0}</span>
                    </div>
                  </div>
                </div>

                <div className="mess-meal-actions">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setEditingMeal(m)}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => handleDeleteMeal(m)}
                  >
                    Delete
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showNewMeal && (
        <NewMealModal
          onClose={() => setShowNewMeal(false)}
          onCreated={() => {
            setShowNewMeal(false);
            reload();
            fetchOverride();
          }}
        />
      )}

      {editingMeal && (
        <EditMealModal
          meal={editingMeal}
          onClose={() => setEditingMeal(null)}
          onUpdated={() => {
            setEditingMeal(null);
            reload();
            fetchOverride();
          }}
        />
      )}

      {showOverrideModal && (
        <MessOverrideModal
          meals={meals || []}
          overrideStatus={overrideStatus}
          onClose={() => setShowOverrideModal(false)}
          onSaved={() => {
            setShowOverrideModal(false);
            fetchOverride();
          }}
        />
      )}
    </AppLayout>
  );
}

function MessKioskView({ hostelLabel, overrideStatus, onRefreshOverride, onOpenOverrideModal, onClose }) {
  const toast = useToast();
  const {
    videoRef,
    ready,
    loading: cameraLoading,
    error: cameraError,
    facingMode,
    toggleFacingMode,
    captureFrame,
    retry,
  } = useCamera();

  const [latestResponse, setLatestResponse] = useState(null);
  const [confirmationModal, setConfirmationModal] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [scannerState, setScannerState] = useState('READY');
  const [displayCard, setDisplayCard] = useState(null);
  const [recentScans, setRecentScans] = useState([]);
  const [running, setRunning] = useState(true);
  const [mirrored, setMirrored] = useState(true);

  const inFlightRef = useRef(false);
  const trackIdRef = useRef(null);
  const scanGenerationRef = useRef(0);
  const scannerStateRef = useRef('READY');
  const confirmingRef = useRef(false);
  const lastSoundEventRef = useRef(null);
  const lastAudioStudentRef = useRef(null);
  const abortRef = useRef(null);
  const mirroredRef = useRef(mirrored);

  useEffect(() => {
    mirroredRef.current = mirrored;
  }, [mirrored]);

  useEffect(() => {
    scannerStateRef.current = scannerState;
  }, [scannerState]);

  useEffect(() => {
    return () => {
      scanGenerationRef.current += 1;
      if (abortRef.current) abortRef.current.abort();
      resetMessKiosk().catch(() => {});
    };
  }, []);

  const isWaitingConfirmation = scannerState === 'WAITING_FOR_CONFIRMATION';

  useEffect(() => {
    if (!ready || !running || isWaitingConfirmation) return undefined;

    let cancelled = false;
    let loopTimer = null;

    const scheduleNext = (delayMs) => {
      if (!cancelled && scannerStateRef.current !== 'WAITING_FOR_CONFIRMATION') {
        loopTimer = setTimeout(runTick, delayMs);
      }
    };

    const runTick = async () => {
      if (cancelled || inFlightRef.current || scannerStateRef.current === 'WAITING_FOR_CONFIRMATION') return;

      const videoEl = videoRef.current;
      const rect = videoEl ? videoEl.getBoundingClientRect() : null;
      const sourceRoi = computeSourceRoi(
        videoEl,
        rect?.width || 0,
        rect?.height || 0,
        mirroredRef.current
      );
      const frame = captureFrame({ roi: sourceRoi, maxWidth: 520, quality: 0.85 });
      if (!frame) {
        scheduleNext(IDLE_DELAY_MS);
        return;
      }

      const requestGen = scanGenerationRef.current;
      inFlightRef.current = true;
      if (scannerStateRef.current === 'READY') {
        setScannerState('SCANNING');
      }
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const result = await markMessKioskFrame(
          frame,
          trackIdRef.current,
          controller.signal,
          sourceRoi,
          true
        );
        // Ignore stale or late responses from previous scanning sessions
        if (
          cancelled ||
          requestGen !== scanGenerationRef.current ||
          scannerStateRef.current === 'WAITING_FOR_CONFIRMATION'
        ) {
          return;
        }

        trackIdRef.current = result.track_id ?? null;
        setLatestResponse(result);

        if (result.event === 'MESS_SUCCESS') {
          scanGenerationRef.current += 1;
          scannerStateRef.current = 'WAITING_FOR_CONFIRMATION';
          setScannerState('WAITING_FOR_CONFIRMATION');
          playSuccess();
          lastSoundEventRef.current = result.event;
          lastAudioStudentRef.current = result.student?.student_pk ?? null;

          // Pause recognition and display notification until operator clicks OK — Next Student
          setDisplayCard({
            tone: 'green',
            result,
            headline: 'Food Collected Successfully',
          });
          setConfirmationModal({
            tone: 'green',
            result,
          });

          if (result.student) {
            setRecentScans((prev) => {
              const filtered = prev.filter((item) => item.student_pk !== result.student.student_pk);
              return [{ ...result.student, confidence: result.confidence }, ...filtered].slice(0, 6);
            });
          }
          return;
        }

        if (result.event === 'MESS_ALREADY_USED' || result.event === 'ALREADY_PROCESSED_RECENTLY') {
          scanGenerationRef.current += 1;
          scannerStateRef.current = 'WAITING_FOR_CONFIRMATION';
          setScannerState('WAITING_FOR_CONFIRMATION');
          playAlreadyDone();
          lastSoundEventRef.current = 'ALREADY';
          lastAudioStudentRef.current = result.student?.student_pk ?? null;

          setDisplayCard({
            tone: 'orange',
            result,
            headline: 'Food Already Collected',
          });
          setConfirmationModal({
            tone: 'orange',
            result,
          });
          return;
        }

        if (result.event === 'WAIT_FOR_CLEAR') {
          setDisplayCard(null);
          setScannerState('WAITING_FOR_NEXT_STUDENT');
          scheduleNext(CLEAR_WAIT_DELAY_MS);
          return;
        }

        if (['UNKNOWN_FACE', 'AMBIGUOUS_FACE', 'SPOOF_SUSPECTED', 'MULTIPLE_FACES'].includes(result.event)) {
          if (lastSoundEventRef.current !== result.event) {
            playRejected();
            lastSoundEventRef.current = result.event;
          }
          setDisplayCard(null);
          setScannerState('SCANNING');
          scheduleNext(result.event === 'MULTIPLE_FACES' ? 220 : ACTIVE_DELAY_MS);
          return;
        }

        if (result.event === 'NO_FACE') {
          lastSoundEventRef.current = 'NO_FACE';
          lastAudioStudentRef.current = null;
          setDisplayCard(null);
          setScannerState('READY');
          scheduleNext(IDLE_DELAY_MS);
          return;
        }

        if (result.event === 'AWAITING_CONSENSUS') {
          setScannerState('VERIFYING');
        } else {
          setScannerState('SCANNING');
        }

        lastSoundEventRef.current = result.event;
        if (result.event === 'LOW_QUALITY' || result.event === 'NO_ACTIVE_MEAL') {
          setDisplayCard(null);
        }
        scheduleNext(result.event === 'NO_ACTIVE_MEAL' ? 400 : ACTIVE_DELAY_MS);
      } catch (err) {
        if (
          cancelled ||
          requestGen !== scanGenerationRef.current ||
          err?.name === 'CanceledError' ||
          err?.code === 'ERR_CANCELED'
        ) {
          return;
        }
        let mappedEvent = 'SERVER_ERROR';
        let message = err?.message || 'Could not reach mess verification server.';
        if (err?.code === 'ENGINE_UNAVAILABLE' || err?.status === 503) {
          mappedEvent = 'ENGINE_UNAVAILABLE';
        } else if (err?.code === 'NETWORK_ERROR') {
          mappedEvent = 'BACKEND_UNAVAILABLE';
        } else if (err?.code === 'RATE_LIMITED' || err?.status === 429) {
          mappedEvent = 'RATE_LIMITED';
        }
        setDisplayCard(null);
        setLatestResponse({
          state: mappedEvent,
          event: mappedEvent,
          matched: false,
          message,
          bbox: null,
          all_bboxes: [],
          landmarks_106: null,
          keypoints: null,
        });
        scheduleNext(ERROR_DELAY_MS);
      } finally {
        inFlightRef.current = false;
      }
    };

    runTick();

    return () => {
      cancelled = true;
      if (loopTimer) clearTimeout(loopTimer);
      if (abortRef.current) abortRef.current.abort();
      inFlightRef.current = false;
    };
  }, [ready, running, isWaitingConfirmation, captureFrame, videoRef]);

  const handleConfirmNextStudent = async () => {
    if (confirmingRef.current || scannerStateRef.current !== 'WAITING_FOR_CONFIRMATION') return;
    confirmingRef.current = true;
    setConfirming(true);

    const confirmedPk = confirmationModal?.result?.student?.student_pk ?? null;

    scanGenerationRef.current += 1;
    if (abortRef.current) abortRef.current.abort();

    setConfirmationModal(null);
    setDisplayCard(null);
    setLatestResponse(null);
    trackIdRef.current = null;
    lastSoundEventRef.current = null;
    lastAudioStudentRef.current = null;

    try {
      await resetMessKiosk(confirmedPk);
      onRefreshOverride();
    } catch {
      // safe recovery if offline
    } finally {
      scannerStateRef.current = 'WAITING_FOR_NEXT_STUDENT';
      setScannerState('WAITING_FOR_NEXT_STUDENT');
      confirmingRef.current = false;
      setConfirming(false);
    }
  };

  const handleToggleRunning = () => {
    setRunning((prev) => {
      const next = !prev;
      if (!next) {
        scanGenerationRef.current += 1;
        if (abortRef.current) abortRef.current.abort();
        resetMessKiosk().catch(() => {});
      } else if (scannerStateRef.current !== 'WAITING_FOR_CONFIRMATION') {
        setScannerState('READY');
      }
      return next;
    });
  };

  const visuals = cameraError
    ? {
        color: 'red',
        headline: 'Camera unavailable',
        subline: cameraError,
        state: 'CAMERA_UNAVAILABLE',
      }
    : mapMessVisuals(latestResponse, ready, running, scannerState, confirmationModal);

  const activeMealLabel =
    latestResponse?.active_meal_name ||
    overrideStatus?.active_meal?.name ||
    (overrideStatus?.enabled ? overrideStatus?.override_meal?.name : null);

  const activeStudent = displayCard?.result?.student || confirmationModal?.result?.student || null;
  const activeTimings = latestResponse?.timings_ms;
  const activeQuality = latestResponse?.quality;
  const activeLiveness = latestResponse?.liveness;
  const dateLabel = overrideStatus?.display_date
    ? `${overrideStatus.display_date} | ${overrideStatus.weekday || ''}`
    : null;
  const effectiveMealDate =
    activeStudent?.transaction_date ||
    latestResponse?.effective_meal_date ||
    overrideStatus?.effective_meal_date ||
    overrideStatus?.business_date ||
    null;

  return (
    <>
      <div className="kiosk-header">
        <div>
          <div className="flex gap-8 flex-wrap" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
            <span className="badge badge-neutral">Mess Kiosk</span>
            {dateLabel && <span className="mess-date-pill">{dateLabel}</span>}
            {effectiveMealDate && effectiveMealDate !== overrideStatus?.business_date && (
              <span className="badge badge-info">Meal Date: {effectiveMealDate}</span>
            )}
          </div>
          <h1 className="section-title">Mess Face Verification Kiosk</h1>
          <p className="section-sub">
            ROI landmark tracking &amp; aligned ArcFace recognition for meal access.
          </p>
        </div>

        <div className="flex flex-wrap gap-8" style={{ alignItems: 'center' }}>
          <span
            className={`badge ${
              overrideStatus?.enabled ? 'badge-warning' : activeMealLabel ? 'badge-success' : 'badge-neutral'
            }`}
          >
            {overrideStatus?.enabled
              ? `Override: ${activeMealLabel || 'Active'}`
              : activeMealLabel
              ? `Open Meal: ${activeMealLabel}`
              : 'Meal Period Closed'}
          </span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onOpenOverrideModal}>
            Timing Override
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={toggleFacingMode}>
            {facingMode === 'user' ? 'Back Cam' : 'Front Cam'}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setMirrored((m) => !m)}>
            {mirrored ? 'Unmirror' : 'Mirror'}
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={handleToggleRunning}>
            {running ? 'Pause Scanner' : 'Resume Scanner'}
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              onRefreshOverride();
              onClose();
            }}
          >
            Back to Meals
          </button>
        </div>
      </div>

      {overrideStatus?.enabled ? (
        <div className="badge-warning mb-16 mess-override-banner">
          <div>
            <strong>Meal Timing Override Active:</strong> {overrideStatus.override_meal?.name || 'Configured Meal'}
            {overrideStatus.start_time && overrideStatus.end_time && (
              <span> ({overrideStatus.start_time} - {overrideStatus.end_time})</span>
            )}
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={async () => {
              try {
                await messOverrideDisable();
                toast.info('Mess override disabled.');
                onRefreshOverride();
              } catch (e) {
                toast.error(e.message);
              }
            }}
          >
            Disable Override
          </button>
        </div>
      ) : null}

      <div className="kiosk-grid">
        {/* Live Camera & Real Landmark Overlay */}
        <div className="card kiosk-cam-card">
          {cameraError ? (
            <div style={{ textAlign: 'center', padding: '48px 16px' }}>
              <div className="error-banner mb-16">{cameraError}</div>
              <button type="button" className="btn btn-primary" onClick={retry}>
                &#8635; Retry Camera
              </button>
            </div>
          ) : (
            <div className="kiosk-viewport" data-tone={visuals.color}>
              <video
                ref={videoRef}
                autoPlay
                muted
                playsInline
                className={`kiosk-video${mirrored ? ' mirrored' : ''}`}
              />

              {(cameraLoading || !ready) && (
                <div
                  style={{
                    position: 'absolute',
                    inset: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    justifyContent: 'center',
                    padding: '24px 16px',
                    textAlign: 'center',
                    background: 'rgba(7, 25, 18, 0.92)',
                    zIndex: 5,
                  }}
                >
                  <div className="spinner" style={{ margin: '0 auto 12px' }} />
                  <p className="text-secondary">Starting kiosk camera...</p>
                </div>
              )}

              <FaceKioskCanvas
                videoRef={videoRef}
                detection={confirmationModal ? null : latestResponse}
                visualColor={visuals.color}
                isVerifying={visuals.state === 'VERIFYING'}
                mirrored={mirrored}
              />

              <div className="kiosk-hud-top">
                <div className="kiosk-hud-pill">
                  <span className={`kiosk-dot ${visuals.color}`} />
                  <span>{activeMealLabel ? `Meal: ${activeMealLabel}` : 'Meal Closed'}</span>
                </div>
                <div className="kiosk-hud-pill">
                  <span>
                    {confirmationModal
                      ? 'Paused (Awaiting OK)'
                      : latestResponse?.landmarks_106
                      ? '106 Landmarks Active'
                      : latestResponse?.all_bboxes?.length > 1
                      ? `${latestResponse.all_bboxes.length} Faces`
                      : running
                      ? 'Live Tracking'
                      : 'Paused'}
                  </span>
                  {activeTimings?.total_ms != null && (
                    <span style={{ opacity: 0.78 }}>&middot; {Math.round(activeTimings.total_ms)} ms</span>
                  )}
                </div>
              </div>

              <div className="kiosk-hud-bottom">
                <div className="kiosk-status-title">{visuals.headline}</div>
                <div className="kiosk-status-sub">{visuals.subline}</div>
              </div>
            </div>
          )}
        </div>

        {/* Right Panel: Verification Result, Diagnostics & Recent Meal Scans */}
        <div className="kiosk-side-col">
          <div className="card kiosk-side-card">
            <div className="card-title" style={{ marginBottom: 10 }}>
              Verification Result
            </div>

            {activeStudent ? (
              <div className={`kiosk-result-card tone-${displayCard?.tone || 'green'}`}>
                <div className="flex gap-14" style={{ alignItems: 'center' }}>
                  <StudentAvatar
                    studentPk={activeStudent.student_pk}
                    photoPath={activeStudent.has_photo ? 'protected' : null}
                    name={activeStudent.name}
                    size="xl"
                    shape="rounded"
                  />
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: 12,
                        fontWeight: 700,
                        color: displayCard?.tone === 'orange' ? '#fdba74' : '#86efac',
                        marginBottom: 4,
                      }}
                    >
                      {displayCard?.tone === 'orange'
                        ? 'Food Already Collected'
                        : 'Food Collected Successfully'}
                    </div>
                    <div style={{ fontSize: 18, fontWeight: 700 }}>{activeStudent.name}</div>
                    <div className="text-sm text-secondary">{activeStudent.register_number}</div>
                  </div>
                </div>

                <div className="kiosk-student-meta">
                  <div>
                    <span className="kiosk-meta-label">Room Number</span>
                    <span className="kiosk-meta-val">{activeStudent.room_number || 'Not Assigned'}</span>
                  </div>
                  <div>
                    <span className="kiosk-meta-label">Current Meal Period</span>
                    <span className="kiosk-meta-val">{activeStudent.meal_name}</span>
                  </div>
                  <div>
                    <span className="kiosk-meta-label">Verification Result</span>
                    <span className="kiosk-meta-val">{activeStudent.meal_status}</span>
                  </div>
                  <div>
                    <span className="kiosk-meta-label">Transaction Time</span>
                    <span className="kiosk-meta-val">
                      {activeStudent.transaction_time || '--:--:--'}
                      {activeStudent.transaction_date ? ` (${activeStudent.transaction_date})` : ''}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <div className="kiosk-result-card">
                <div className="flex gap-10" style={{ alignItems: 'center' }}>
                  <span className={`kiosk-dot ${visuals.color}`} />
                  <strong>{visuals.headline}</strong>
                </div>
                <p className="text-sm text-secondary mt-8" style={{ marginBottom: 0 }}>
                  {visuals.subline}
                </p>
              </div>
            )}

            <div className="kiosk-student-meta mt-16" style={{ paddingTop: 12, borderTop: '1px solid var(--border-subtle)' }}>
              <div>
                <span className="kiosk-meta-label">Match Confidence</span>
                <span className="kiosk-meta-val">
                  {latestResponse?.confidence != null ? `${(latestResponse.confidence * 100).toFixed(1)}%` : '--'}
                </span>
              </div>
              <div>
                <span className="kiosk-meta-label">Quality / Sharpness</span>
                <span className="kiosk-meta-val">
                  {activeQuality
                    ? `${Math.round(activeQuality.det_score * 100)}% det / ${Math.round(activeQuality.blur_score)} lap`
                    : '--'}
                </span>
              </div>
              <div>
                <span className="kiosk-meta-label">Passive Liveness Check</span>
                <span className="kiosk-meta-val">
                  {activeLiveness
                    ? activeLiveness.passed
                      ? `Pass (${Math.round((1 - activeLiveness.spoof_risk) * 100)}%)`
                      : `Flagged (${activeLiveness.flags.join(', ')})`
                    : 'Awaiting face'}
                </span>
              </div>
              <div>
                <span className="kiosk-meta-label">Backend Frame Latency</span>
                <span className="kiosk-meta-val">
                  {activeTimings?.total_ms != null ? `${Math.round(activeTimings.total_ms)} ms` : '--'}
                </span>
              </div>
            </div>
          </div>

          <div className="card kiosk-side-card">
            <div className="card-title" style={{ marginBottom: 8 }}>
              Recent Meal Verifications
            </div>
            {recentScans.length === 0 ? (
              <p className="text-sm text-secondary" style={{ marginBottom: 0 }}>
                No meal transactions recorded in this kiosk session yet.
              </p>
            ) : (
              <div className="kiosk-recent-list">
                {recentScans.map((item) => (
                  <div
                    key={`${item.student_pk}-${item.transaction_time}-${item.meal_name}`}
                    className="flex-between gap-12"
                    style={{
                      padding: '8px 10px',
                      borderRadius: 8,
                      background: 'var(--bg-elevated)',
                      border: '1px solid var(--border-subtle)',
                    }}
                  >
                    <div className="flex gap-10" style={{ alignItems: 'center', minWidth: 0 }}>
                      <StudentAvatar
                        studentPk={item.student_pk}
                        photoPath={item.has_photo ? 'protected' : null}
                        name={item.name}
                        size="sm"
                      />
                      <div style={{ minWidth: 0 }}>
                        <div className="text-sm" style={{ fontWeight: 600 }}>
                          {item.name}
                        </div>
                        <div className="text-xs text-secondary">
                          {item.register_number}
                          {item.room_number ? ` · Room ${item.room_number}` : ''} &middot; {item.meal_name}
                        </div>
                      </div>
                    </div>
                    <span className="badge badge-success" style={{ fontSize: 11, flexShrink: 0 }}>
                      {item.transaction_time || 'Recorded'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {confirmationModal?.result?.student && (
        <div
          className="mess-confirm-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="mess-confirm-heading"
        >
          <div className={`mess-confirm-card tone-${confirmationModal.tone}`}>
            <div className="mess-confirm-head">
              <div className="mess-confirm-icon" aria-hidden="true">
                {confirmationModal.tone === 'green' ? (
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
                    <polyline points="20 6 9 17 4 12" />
                  </svg>
                ) : (
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="8" x2="12" y2="12" />
                    <line x1="12" y1="16" x2="12.01" y2="16" />
                  </svg>
                )}
              </div>
              <div>
                <h2 id="mess-confirm-heading" className="mess-confirm-title">
                  {confirmationModal.tone === 'green'
                    ? 'Food Collected Successfully'
                    : 'Food Already Collected'}
                </h2>
                <div className="text-xs text-secondary" style={{ marginTop: 2 }}>
                  {confirmationModal.tone === 'green'
                    ? 'Meal transaction saved. Click OK before scanning the next student.'
                    : 'Duplicate meal collection prevented. Click OK to continue.'}
                </div>
              </div>
            </div>

            <div className="mess-confirm-student">
              <StudentAvatar
                studentPk={confirmationModal.result.student.student_pk}
                photoPath={confirmationModal.result.student.has_photo ? 'protected' : null}
                name={confirmationModal.result.student.name}
                size="lg"
                shape="rounded"
              />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 17, fontWeight: 700, color: 'var(--text-primary)' }}>
                  {confirmationModal.result.student.name}
                </div>
                <div className="text-sm text-secondary">
                  {confirmationModal.result.student.register_number}
                </div>
              </div>
            </div>

            <div className="mess-confirm-grid">
              <div>
                <span className="kiosk-meta-label">Room Number</span>
                <span className="kiosk-meta-val">
                  {confirmationModal.result.student.room_number || 'Not Assigned'}
                </span>
              </div>
              <div>
                <span className="kiosk-meta-label">Current Meal Period</span>
                <span className="kiosk-meta-val">
                  {confirmationModal.result.student.meal_name}
                </span>
              </div>
            </div>

            <button
              type="button"
              className={`btn mess-confirm-btn tone-${confirmationModal.tone}`}
              disabled={confirming}
              onClick={handleConfirmNextStudent}
            >
              {confirming ? 'Resetting Scanner...' : 'OK — Next Student'}
            </button>
          </div>
        </div>
      )}
    </>
  );
}

function NewMealModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ name: '', start_time: '07:30', end_time: '09:00', applicable_days: '' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createMeal({
        ...form,
        start_time: `${form.start_time}:00`,
        end_time: `${form.end_time}:00`,
        applicable_days: form.applicable_days || null,
      });
      toast.success(`Meal period "${form.name}" created.`);
      onCreated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="New Meal Period" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Meal Name</label>
          <input
            className="input"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Start Time</label>
            <input
              className="input"
              type="time"
              required
              value={form.start_time}
              onChange={(e) => setForm({ ...form, start_time: e.target.value })}
            />
          </div>
          <div className="field">
            <label>End Time</label>
            <input
              className="input"
              type="time"
              required
              value={form.end_time}
              onChange={(e) => setForm({ ...form, end_time: e.target.value })}
            />
          </div>
        </div>
        <div className="field">
          <label>Applicable Days (e.g. MO,TU,WE - blank = every day)</label>
          <input
            className="input"
            value={form.applicable_days}
            onChange={(e) => setForm({ ...form, applicable_days: e.target.value })}
          />
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : 'Create Meal'}
        </button>
      </form>
    </Modal>
  );
}

function EditMealModal({ meal, onClose, onUpdated }) {
  const toast = useToast();
  const [form, setForm] = useState({
    name: meal.name,
    start_time: meal.start_time.substring(0, 5),
    end_time: meal.end_time.substring(0, 5),
    applicable_days: meal.applicable_days || '',
    active: meal.active,
  });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await updateMessMeal(meal.id, {
        name: form.name,
        start_time: `${form.start_time}:00`,
        end_time: `${form.end_time}:00`,
        applicable_days: form.applicable_days || null,
        active: form.active,
      });
      toast.success(`Meal period "${form.name}" updated.`);
      onUpdated();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Edit Meal: ${meal.name}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Meal Name</label>
          <input
            className="input"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Start Time</label>
            <input
              className="input"
              type="time"
              required
              value={form.start_time}
              onChange={(e) => setForm({ ...form, start_time: e.target.value })}
            />
          </div>
          <div className="field">
            <label>End Time</label>
            <input
              className="input"
              type="time"
              required
              value={form.end_time}
              onChange={(e) => setForm({ ...form, end_time: e.target.value })}
            />
          </div>
        </div>
        <div className="field">
          <label>Applicable Days (e.g. MO,TU,WE - blank = every day)</label>
          <input
            className="input"
            value={form.applicable_days}
            onChange={(e) => setForm({ ...form, applicable_days: e.target.value })}
          />
        </div>
        <div className="field mb-16">
          <label className="flex gap-8" style={{ alignItems: 'center', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={form.active}
              onChange={(e) => setForm({ ...form, active: e.target.checked })}
            />
            <span>Active for allocation and mess scanner</span>
          </label>
        </div>
        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Saving...' : 'Save Changes'}
        </button>
      </form>
    </Modal>
  );
}

function MessOverrideModal({ meals, overrideStatus, onClose, onSaved }) {
  const toast = useToast();
  const [mealId, setMealId] = useState(overrideStatus?.meal_id || meals[0]?.id || '');
  const [useCustomTime, setUseCustomTime] = useState(Boolean(overrideStatus?.start_time && overrideStatus?.end_time));
  const [startTime, setStartTime] = useState(overrideStatus?.start_time || '12:00');
  const [endTime, setEndTime] = useState(overrideStatus?.end_time || '14:30');
  const [reason, setReason] = useState(overrideStatus?.reason || '');
  const [submitting, setSubmitting] = useState(false);

  const handleEnable = async (e) => {
    e.preventDefault();
    if (!mealId) {
      toast.error('Please select a meal to override.');
      return;
    }
    setSubmitting(true);
    try {
      await messOverrideEnable({
        meal_id: Number(mealId),
        start_time: useCustomTime && startTime ? `${startTime}:00` : null,
        end_time: useCustomTime && endTime ? `${endTime}:00` : null,
        reason: reason || null,
      });
      toast.success('Mess timing override enabled.');
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to enable mess override');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDisable = async () => {
    setSubmitting(true);
    try {
      await messOverrideDisable();
      toast.info('Mess timing override disabled.');
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to disable mess override');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Mess Meal Timing Override" onClose={onClose}>
      <p className="text-sm text-secondary mb-16">
        Temporarily open or extend a meal period outside normal schedule hours.
      </p>

      <form onSubmit={handleEnable}>
        <div className="field mb-16">
          <label>Select Meal Period to Override</label>
          <select
            className="input"
            required
            value={mealId}
            onChange={(e) => setMealId(e.target.value)}
          >
            <option value="">Select Meal...</option>
            {meals.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name} (Normal: {m.start_time.substring(0, 5)} - {m.end_time.substring(0, 5)})
              </option>
            ))}
          </select>
        </div>

        <div className="field mb-16">
          <label className="flex gap-8" style={{ alignItems: 'center', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={useCustomTime}
              onChange={(e) => setUseCustomTime(e.target.checked)}
            />
            <span>Set specific timing window</span>
          </label>
        </div>

        {useCustomTime && (
          <div className="form-grid mb-16">
            <div className="field">
              <label>Override Start Time</label>
              <input
                type="time"
                className="input"
                required
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
              />
            </div>
            <div className="field">
              <label>Override End Time</label>
              <input
                type="time"
                className="input"
                required
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
              />
            </div>
          </div>
        )}

        <div className="field mb-16">
          <label>Reason</label>
          <input
            className="input"
            placeholder="e.g. Exam special, extended dinner"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </div>

        <div className="flex gap-12 mt-20">
          <button type="submit" className="btn btn-primary btn-block" disabled={submitting}>
            {submitting ? 'Saving...' : overrideStatus?.enabled ? 'Update Override' : 'Enable Override'}
          </button>
          {overrideStatus?.enabled && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={submitting}
              onClick={handleDisable}
            >
              Disable
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}
