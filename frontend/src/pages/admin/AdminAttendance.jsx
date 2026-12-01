import { useCallback, useEffect, useRef, useState } from 'react';
import AppLayout from '../../components/AppLayout';
import Modal from '../../components/Modal';
import StudentAvatar from '../../components/StudentAvatar';
import FaceKioskCanvas from '../../components/attendance/FaceKioskCanvas';
import { useCamera } from '../../hooks/useCamera';
import { computeSourceRoi } from '../../utils/kioskRoi';
import { useAuth } from '../../context/AuthContext';
import {
  markAttendanceKioskFrame,
  resetAttendanceKiosk,
  extraModeStatus,
  extraModeEnable,
  extraModeDisable,
} from '../../api/attendance';
import { playSuccess, playAlreadyDone, playRejected } from '../../utils/sound';
import { useToast } from '../../context/ToastContext';

const PIPELINE_STEPS = [
  { key: 'IDLE', label: 'IDLE' },
  { key: 'FACE_DETECTED', label: 'FACE DETECTED' },
  { key: 'QUALITY_CHECK', label: 'QUALITY CHECK' },
  { key: 'VERIFYING', label: 'VERIFYING' },
  { key: 'RECOGNIZED', label: 'RECOGNIZED' },
  { key: 'ATTENDANCE_SAVED', label: 'SAVED' },
  { key: 'SUCCESS', label: 'SUCCESS' },
  { key: 'READY_FOR_NEXT_STUDENT', label: 'READY' },
];

const SUCCESS_HOLD_MS = 1000;
const IDLE_DELAY_MS = 260;
const ACTIVE_DELAY_MS = 90;
const ERROR_DELAY_MS = 900;

function mapResponseVisuals(res, cameraReady, running, holdResult) {
  if (holdResult) {
    return {
      color: 'green',
      headline: 'Attendance Marked Successfully — Please Move',
      subline: holdResult.student
        ? `${holdResult.student.name} (${holdResult.student.register_number})`
        : 'Preparing for next student...',
      state: 'SUCCESS',
    };
  }
  if (!running) {
    return {
      color: 'yellow',
      headline: 'Scanner Paused',
      subline: 'Click Resume Scanner to continue face verification.',
      state: 'IDLE',
    };
  }
  if (!cameraReady || !res) {
    return {
      color: 'yellow',
      headline: 'Searching for Face...',
      subline: 'Stand in view of the camera for automatic verification.',
      state: 'IDLE',
    };
  }

  switch (res.event) {
    case 'ATTENDANCE_SUCCESS':
    case 'EXTRA_ATTENDANCE_SUCCESS':
      return {
        color: 'green',
        headline: 'Attendance Marked Successfully — Please Move',
        subline: res.student ? `${res.student.name} (${res.student.register_number})` : res.message,
        state: 'SUCCESS',
      };
    case 'AWAITING_CONSENSUS':
      return {
        color: 'blue',
        headline: `Verifying Identity (${res.consistency_count || 1}/${res.consistency_required || 2})...`,
        subline: 'Face aligned — confirming match.',
        state: 'VERIFYING',
      };
    case 'LOW_QUALITY':
      return {
        color: 'orange',
        headline: 'Adjust Position / Lighting',
        subline: res.message || 'Face quality insufficient for reliable recognition.',
        state: 'QUALITY_CHECK',
      };
    case 'MULTIPLE_FACES':
      return {
        color: 'orange',
        headline: 'Multiple Faces in Zone',
        subline: 'Please step inside the recognition zone one student at a time.',
        state: 'QUALITY_CHECK',
      };
    case 'ATTENDANCE_ALREADY_PRESENT':
    case 'ALREADY_PROCESSED_RECENTLY':
      return {
        color: 'orange',
        headline: 'Already Marked Present Today',
        subline: res.student
          ? `${res.student.name} (${res.student.register_number}) — Please step aside`
          : res.message || 'Please step aside for the next student.',
        state: 'ALREADY_MARKED',
      };
    case 'ATTENDANCE_OUTSIDE_WINDOW':
      return {
        color: 'orange',
        headline: 'Attendance Window Closed',
        subline: res.message || 'Enable Timing Override to record attendance outside scheduled hours.',
        state: 'OUTSIDE_WINDOW',
      };
    case 'UNKNOWN_FACE':
      return {
        color: 'red',
        headline: 'Unknown Face',
        subline: res.message || 'Not recognized in this hostel directory.',
        state: 'UNKNOWN_FACE',
      };
    case 'AMBIGUOUS_FACE':
      return {
        color: 'red',
        headline: 'Uncertain Match — Rejected',
        subline: res.message || 'Please step closer to good light and face straight ahead.',
        state: 'AMBIGUOUS_FACE',
      };
    case 'SPOOF_SUSPECTED':
      return {
        color: 'red',
        headline: 'Live Verification Failed',
        subline: res.message || 'Screen, printed photo, or frozen replay detected.',
        state: 'SPOOF_SUSPECTED',
      };
    case 'ENGINE_UNAVAILABLE':
      return {
        color: 'red',
        headline: 'Recognition Model Unavailable (503)',
        subline: res.message || 'Face recognition engine is not ready.',
        state: 'ENGINE_UNAVAILABLE',
      };
    case 'BACKEND_UNAVAILABLE':
    case 'RATE_LIMITED':
    case 'INVALID_IMAGE':
    case 'SERVER_ERROR':
      return {
        color: 'red',
        headline: res.event === 'RATE_LIMITED' ? 'Slowing Scan Rate' : 'Backend Error',
        subline: res.message || 'Could not process frame with backend server.',
        state: res.event,
      };
    case 'NO_FACE':
    default:
      return {
        color: 'yellow',
        headline: 'Searching Inside Zone...',
        subline: 'Position your face inside the centered Recognition Zone.',
        state: 'IDLE',
      };
  }
}

function stepIndexForState(state) {
  switch (state) {
    case 'IDLE':
      return 0;
    case 'FACE_DETECTED':
      return 1;
    case 'QUALITY_CHECK':
      return 2;
    case 'VERIFYING':
      return 3;
    case 'RECOGNIZED':
      return 4;
    case 'ATTENDANCE_SAVED':
      return 5;
    case 'SUCCESS':
      return 6;
    case 'READY_FOR_NEXT_STUDENT':
      return 7;
    default:
      return 1;
  }
}

export default function AdminAttendance() {
  const { session } = useAuth();
  const hostelLabel = session?.hostelCode === 'GIRLS' ? 'Girls Hostel' : 'Boys Hostel';
  const {
    videoRef,
    ready,
    loading: cameraLoading,
    error: cameraError,
    errorType: cameraErrorType,
    facingMode,
    toggleFacingMode,
    captureFrame,
    retry,
  } = useCamera();

  const [latestResponse, setLatestResponse] = useState(null);
  const [holdResult, setHoldResult] = useState(null);
  const [displayCard, setDisplayCard] = useState(null);
  const [recentCheckins, setRecentCheckins] = useState([]);
  const [running, setRunning] = useState(true);
  const [mirrored, setMirrored] = useState(true);
  const [extraMode, setExtraMode] = useState(null);
  const [showOverrideModal, setShowOverrideModal] = useState(false);

  const inFlightRef = useRef(false);
  const trackIdRef = useRef(null);
  const holdUntilRef = useRef(0);
  const holdTimerRef = useRef(null);
  const lastSoundEventRef = useRef(null);
  const lastAudioStudentRef = useRef(null);
  const abortRef = useRef(null);
  const mirroredRef = useRef(mirrored);
  const toast = useToast();

  useEffect(() => {
    mirroredRef.current = mirrored;
  }, [mirrored]);

  const fetchStatus = useCallback(() => {
    extraModeStatus().then(setExtraMode).catch(() => {});
  }, []);

  useEffect(() => {
    fetchStatus();
    const timer = setInterval(fetchStatus, 15000);
    return () => clearInterval(timer);
  }, [fetchStatus]);

  useEffect(() => {
    return () => {
      if (holdTimerRef.current) clearTimeout(holdTimerRef.current);
      if (abortRef.current) abortRef.current.abort();
      resetAttendanceKiosk().catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (!ready || !running) return undefined;

    let cancelled = false;
    let loopTimer = null;

    const scheduleNext = (delayMs) => {
      if (!cancelled) {
        loopTimer = setTimeout(runTick, delayMs);
      }
    };

    const runTick = async () => {
      if (cancelled || inFlightRef.current) return;

      // Hold the Green success card cleanly for ~1 second before accepting next transition
      const remainingHold = holdUntilRef.current - performance.now();
      if (remainingHold > 0) {
        scheduleNext(Math.min(remainingHold + 20, 250));
        return;
      }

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

      inFlightRef.current = true;
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const result = await markAttendanceKioskFrame(
          frame,
          trackIdRef.current,
          controller.signal,
          sourceRoi,
          true
        );
        if (cancelled) return;

        trackIdRef.current = result.track_id ?? null;
        setLatestResponse(result);

        if (result.event === 'ATTENDANCE_SUCCESS' || result.event === 'EXTRA_ATTENDANCE_SUCCESS') {
          playSuccess();
          lastSoundEventRef.current = result.event;
          lastAudioStudentRef.current = result.student?.student_pk ?? null;

          // Only display SUCCESS after backend confirms attendance was saved
          setHoldResult(result);
          setDisplayCard({ tone: 'green', result, headline: 'Attendance Marked Successfully — Please Move' });
          holdUntilRef.current = performance.now() + SUCCESS_HOLD_MS;

          if (result.student) {
            setRecentCheckins((prev) => {
              const filtered = prev.filter((item) => item.student_pk !== result.student.student_pk);
              return [{ ...result.student, confidence: result.confidence }, ...filtered].slice(0, 6);
            });
          }

          if (holdTimerRef.current) clearTimeout(holdTimerRef.current);
          holdTimerRef.current = setTimeout(() => {
            if (cancelled) return;
            holdUntilRef.current = 0;
            setHoldResult(null);
            setDisplayCard(null);
            setLatestResponse((prev) =>
              prev && (prev.event === 'ATTENDANCE_SUCCESS' || prev.event === 'EXTRA_ATTENDANCE_SUCCESS')
                ? { ...prev, state: 'READY_FOR_NEXT_STUDENT', event: 'NO_FACE', bbox: null, landmarks_106: null, keypoints: null }
                : prev
            );
          }, SUCCESS_HOLD_MS);

          scheduleNext(SUCCESS_HOLD_MS);
          return;
        }

        if (result.event === 'ATTENDANCE_ALREADY_PRESENT' || result.event === 'ALREADY_PROCESSED_RECENTLY') {
          const sid = result.student?.student_pk ?? null;
          if (lastSoundEventRef.current !== 'ALREADY' || lastAudioStudentRef.current !== sid) {
            playAlreadyDone();
            lastSoundEventRef.current = 'ALREADY';
            lastAudioStudentRef.current = sid;
          }
          setDisplayCard({
            tone: 'orange',
            result,
            headline: 'Already Marked Present Today',
          });
          scheduleNext(260);
          return;
        }

        if (['UNKNOWN_FACE', 'AMBIGUOUS_FACE', 'SPOOF_SUSPECTED', 'MULTIPLE_FACES'].includes(result.event)) {
          if (lastSoundEventRef.current !== result.event) {
            playRejected();
            lastSoundEventRef.current = result.event;
          }
          setDisplayCard(null);
          scheduleNext(result.event === 'MULTIPLE_FACES' ? 220 : ACTIVE_DELAY_MS);
          return;
        }

        if (result.event === 'NO_FACE') {
          lastSoundEventRef.current = 'NO_FACE';
          lastAudioStudentRef.current = null;
          setDisplayCard(null);
          scheduleNext(IDLE_DELAY_MS);
          return;
        }

        // AWAITING_CONSENSUS / LOW_QUALITY / OUTSIDE_WINDOW
        lastSoundEventRef.current = result.event;
        if (result.event === 'LOW_QUALITY' || result.event === 'ATTENDANCE_OUTSIDE_WINDOW') {
          setDisplayCard(null);
        }
        scheduleNext(result.event === 'ATTENDANCE_OUTSIDE_WINDOW' ? 400 : ACTIVE_DELAY_MS);
      } catch (err) {
        if (cancelled || err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') {
          return;
        }
        let mappedEvent = 'SERVER_ERROR';
        let message = err?.message || 'Could not reach attendance server.';
        if (err?.code === 'ENGINE_UNAVAILABLE' || err?.status === 503) {
          mappedEvent = 'ENGINE_UNAVAILABLE';
        } else if (err?.code === 'NETWORK_ERROR') {
          mappedEvent = 'BACKEND_UNAVAILABLE';
        } else if (err?.code === 'RATE_LIMITED' || err?.status === 429) {
          mappedEvent = 'RATE_LIMITED';
        } else if (err?.code === 'VALIDATION_ERROR' || err?.status === 422) {
          mappedEvent = 'SERVER_ERROR';
          message = `Validation error: ${err.message}`;
        }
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
  }, [ready, running, captureFrame, videoRef]);

  const handleToggleRunning = () => {
    setRunning((prev) => {
      const next = !prev;
      if (!next) {
        if (abortRef.current) abortRef.current.abort();
        resetAttendanceKiosk().catch(() => {});
      }
      return next;
    });
  };

  const visuals = cameraError
    ? {
        color: 'red',
        headline: cameraErrorType === 'disconnected' ? 'Camera Disconnected' : 'Camera Permission / Device Error',
        subline: cameraError,
        state: cameraErrorType === 'disconnected' ? 'CAMERA_DISCONNECTED' : 'CAMERA_DENIED',
      }
    : mapResponseVisuals(latestResponse, ready, running, holdResult);

  const activeStepIdx = stepIndexForState(visuals.state);
  const activeStudent = displayCard?.result?.student || holdResult?.student || null;
  const activeTimings = latestResponse?.timings_ms;
  const activeQuality = latestResponse?.quality;
  const activeLiveness = latestResponse?.liveness;

  return (
    <AppLayout>
      <div className="kiosk-header">
        <div>
          <div className="flex gap-8" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
            <span className="badge badge-neutral">Face Attendance Kiosk</span>
          </div>
          <h1 className="section-title">Hostel Face Attendance</h1>
          <p className="section-sub">
            ROI landmark tracking &amp; aligned ArcFace &middot; Window:{' '}
            {extraMode?.normal_start || '19:00'} &ndash; {extraMode?.normal_end || '21:00'} (Asia/Kolkata)
          </p>
        </div>

        <div className="flex flex-wrap gap-8" style={{ alignItems: 'center' }}>
          <span
            className={`badge ${
              extraMode?.enabled ? 'badge-warning' : extraMode?.is_open ? 'badge-success' : 'badge-neutral'
            }`}
          >
            {extraMode?.enabled
              ? `Override Active: ${extraMode.start_time ? `${extraMode.start_time}-${extraMode.end_time}` : 'Indefinite'}`
              : extraMode?.is_open
              ? 'Normal Window Active'
              : 'Window Closed'}
          </span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowOverrideModal(true)}>
            {extraMode?.enabled ? 'Edit / Disable Override' : 'Timing Override'}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={toggleFacingMode} title="Switch Front / Rear Camera">
            {facingMode === 'user' ? 'Back Cam' : 'Front Cam'}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setMirrored((m) => !m)}>
            {mirrored ? 'Unmirror' : 'Mirror'}
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={handleToggleRunning}>
            {running ? 'Pause Scanner' : 'Resume Scanner'}
          </button>
        </div>
      </div>

      {extraMode?.enabled ? (
        <div
          className="badge-warning mb-16"
          style={{
            padding: '12px 16px',
            borderRadius: 8,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
            flexWrap: 'wrap',
          }}
        >
          <div>
            <strong>Admin Timing Override Enabled</strong>
            {extraMode.start_time && extraMode.end_time && (
              <span> &mdash; Window: {extraMode.start_time} to {extraMode.end_time}</span>
            )}
            {extraMode.reason && <span className="text-secondary"> &middot; Reason: {extraMode.reason}</span>}
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={async () => {
              try {
                await extraModeDisable();
                toast.info('Timing override disabled.');
                fetchStatus();
              } catch (e) {
                toast.error(e.message);
              }
            }}
          >
            Disable Override
          </button>
        </div>
      ) : extraMode && !extraMode.is_open ? (
        <div className="badge-neutral mb-16" style={{ padding: '10px 14px', borderRadius: 8 }}>
          Normal attendance window is currently closed. Click <strong>Timing Override</strong> to mark Extra Attendance.
        </div>
      ) : null}

      <div className="kiosk-grid">
        {/* Left column: Compact real-time ROI camera & landmark tracking viewport */}
        <div className="card kiosk-cam-card">
          {cameraError ? (
            <div style={{ textAlign: 'center', padding: '48px 16px' }}>
              <div className="error-banner mb-16">{cameraError}</div>
              <button type="button" className="btn btn-primary" onClick={retry}>
                &#8635; Retry Camera
              </button>
            </div>
          ) : (
            <>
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
                    <p className="text-secondary">Starting camera device...</p>
                  </div>
                )}

                <FaceKioskCanvas
                  videoRef={videoRef}
                  detection={holdResult || latestResponse}
                  visualColor={visuals.color}
                  isVerifying={visuals.state === 'VERIFYING'}
                  mirrored={mirrored}
                />

                <div className="kiosk-hud-top">
                  <div className="kiosk-hud-pill">
                    <span className={`kiosk-dot ${visuals.color}`} />
                    <span>{visuals.state.replace(/_/g, ' ')}</span>
                  </div>
                  <div className="kiosk-hud-pill">
                    <span>
                      {latestResponse?.landmarks_106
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

              <div className="kiosk-pipeline mt-12">
                {PIPELINE_STEPS.map((step, idx) => (
                  <span
                    key={step.key}
                    className={`kiosk-step${
                      idx === activeStepIdx ? ' active' : idx < activeStepIdx && visuals.color === 'green' ? ' done' : ''
                    }`}
                  >
                    {step.label}
                  </span>
                ))}
              </div>
            </>
          )}
        </div>

        {/* Right column: Recognized student card, live diagnostics, scrollable recent check-ins */}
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
                        ? 'Attendance Already Recorded Today'
                        : 'Attendance Marked Successfully — Please Move'}
                    </div>
                    <div style={{ fontSize: 18, fontWeight: 700 }}>{activeStudent.name}</div>
                    <div className="text-sm text-secondary">{activeStudent.register_number}</div>
                  </div>
                </div>

                <div className="kiosk-student-meta">
                  <div>
                    <span className="kiosk-meta-label">Department</span>
                    <span className="kiosk-meta-val">{activeStudent.department || 'Not Assigned'}</span>
                  </div>
                  <div>
                    <span className="kiosk-meta-label">Room Number</span>
                    <span className="kiosk-meta-val">{activeStudent.room_number || 'Not Assigned'}</span>
                  </div>
                  <div>
                    <span className="kiosk-meta-label">Attendance Status</span>
                    <span className="kiosk-meta-val">{activeStudent.attendance_status}</span>
                  </div>
                  <div>
                    <span className="kiosk-meta-label">Attendance Time</span>
                    <span className="kiosk-meta-val">{activeStudent.attendance_time || '--:--:--'}</span>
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

            {/* Real-time CV & Passive Anti-Spoof Telemetry */}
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
              Recent Session Check-Ins
            </div>
            {recentCheckins.length === 0 ? (
              <p className="text-sm text-secondary" style={{ marginBottom: 0 }}>
                No check-ins recorded in this kiosk session yet.
              </p>
            ) : (
              <div className="kiosk-recent-list">
                {recentCheckins.map((item) => (
                  <div
                    key={`${item.student_pk}-${item.attendance_time}`}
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
                          {item.room_number ? ` · Room ${item.room_number}` : ''}
                        </div>
                      </div>
                    </div>
                    <div style={{ textAlign: 'right', flexShrink: 0 }}>
                      <span className="badge badge-success" style={{ fontSize: 11 }}>
                        {item.attendance_time || 'Marked'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {showOverrideModal && (
        <AttendanceOverrideModal
          extraMode={extraMode}
          onClose={() => setShowOverrideModal(false)}
          onSaved={() => {
            setShowOverrideModal(false);
            fetchStatus();
          }}
        />
      )}
    </AppLayout>
  );
}

function AttendanceOverrideModal({ extraMode, onClose, onSaved }) {
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [useCustomTime, setUseCustomTime] = useState(Boolean(extraMode?.start_time && extraMode?.end_time));
  const [startTime, setStartTime] = useState(extraMode?.start_time || '20:00');
  const [endTime, setEndTime] = useState(extraMode?.end_time || '22:30');
  const [reason, setReason] = useState(extraMode?.reason || '');

  const handleEnable = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const payload = {
        reason: reason || null,
        start_time: useCustomTime && startTime ? `${startTime}:00` : null,
        end_time: useCustomTime && endTime ? `${endTime}:00` : null,
      };
      await extraModeEnable(payload);
      toast.success('Attendance override window enabled.');
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to enable override');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDisable = async () => {
    setSubmitting(true);
    try {
      await extraModeDisable();
      toast.info('Attendance override disabled.');
      onSaved();
    } catch (err) {
      toast.error(err.message || 'Failed to disable override');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="Attendance Timing Override" onClose={onClose}>
      <p className="text-sm text-secondary mb-16">
        Override normal attendance hours ({extraMode?.normal_start || '19:00'} &ndash;{' '}
        {extraMode?.normal_end || '21:00'}). Attendance remains 100% face-recognition based.
      </p>

      <form onSubmit={handleEnable}>
        <div className="field mb-16">
          <label className="flex gap-8" style={{ alignItems: 'center', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={useCustomTime}
              onChange={(e) => setUseCustomTime(e.target.checked)}
            />
            <span>Set specific start and end time</span>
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
          <label>Reason for Timing Override</label>
          <input
            className="input"
            placeholder="e.g. Bus delay, college fest, exam preparation"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </div>

        <div className="flex gap-12 mt-20">
          <button type="submit" className="btn btn-primary btn-block" disabled={submitting}>
            {submitting ? 'Saving...' : extraMode?.enabled ? 'Update Override' : 'Enable Override'}
          </button>
          {extraMode?.enabled && (
            <button type="button" className="btn btn-secondary" disabled={submitting} onClick={handleDisable}>
              Disable
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}
