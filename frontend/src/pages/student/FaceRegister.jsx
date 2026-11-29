import { useState, useEffect, useCallback } from 'react';
import { Link, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { useCamera } from '../../hooks/useCamera';
import { getFaceStatus, registerOwnFace, deleteOwnFaceRegistration } from '../../api/attendance';
import { useToast } from '../../context/ToastContext';

const REJECTION_COPY = {
  NO_FACE: 'No face detected in the frame. Please center your face.',
  MULTIPLE_FACES: 'Multiple faces detected. Ensure only one person is in view.',
  LOW_QUALITY: 'Image quality or lighting is too low. Move closer to the light.',
  INVALID_IMAGE: 'Frame could not be processed. Please try again.',
  FACE_TOO_SMALL: 'Face is too far from camera. Please move closer.',
  BLURRY_IMAGE: 'Image is blurry. Please hold steady and look directly at camera.',
};

export default function FaceRegister() {
  const { hostel } = useParams();
  const { videoRef, ready, loading: cameraLoading, error: cameraError, captureFrame, retry } = useCamera();
  const [submitting, setSubmitting] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [lastResult, setLastResult] = useState(null);
  const [sampleCount, setSampleCount] = useState(0);
  const [isReady, setIsReady] = useState(false);

  // Engine state: 'initializing' | 'ready' | 'unavailable'
  const [engineStatus, setEngineStatus] = useState('initializing');
  const [engineError, setEngineError] = useState(null);

  const toast = useToast();

  const loadStatus = useCallback(async () => {
    setEngineStatus('initializing');
    try {
      const data = await getFaceStatus();
      if (data.engine_ready) {
        setEngineStatus('ready');
        setEngineError(null);
      } else {
        setEngineStatus('unavailable');
        setEngineError(data.engine_error || 'Face recognition engine could not be initialized.');
      }
      if (typeof data.sample_count === 'number') {
        setSampleCount(data.sample_count);
      }
      if (typeof data.ready === 'boolean') {
        setIsReady(data.ready);
      }
    } catch (err) {
      setEngineStatus('unavailable');
      setEngineError(err.message || 'Could not verify face recognition engine status.');
    }
  }, []);

  useEffect(() => {
    let active = true;
    getFaceStatus()
      .then((data) => {
        if (!active) return;
        if (data.engine_ready) {
          setEngineStatus('ready');
          setEngineError(null);
        } else {
          setEngineStatus('unavailable');
          setEngineError(data.engine_error || 'Face recognition engine could not be initialized.');
        }
        if (typeof data.sample_count === 'number') setSampleCount(data.sample_count);
        if (typeof data.ready === 'boolean') setIsReady(data.ready);
      })
      .catch((err) => {
        if (!active) return;
        setEngineStatus('unavailable');
        setEngineError(err.message || 'Could not verify face recognition engine status.');
      });
    return () => {
      active = false;
    };
  }, []);

  const getGuidance = () => {
    if (sampleCount === 0) return 'Sample 1: Look straight ahead with a neutral expression.';
    if (sampleCount === 1) return 'Sample 2: Turn your head slightly to the left.';
    if (sampleCount === 2) return 'Sample 3: Turn your head slightly to the right or tilt slightly.';
    return 'Face biometric enrolled! Extra samples improve recognition across varied lighting.';
  };

  const captureSample = async () => {
    if (!ready || submitting || engineStatus === 'unavailable') return;
    const frame = captureFrame();
    if (!frame) {
      toast.error('Unable to capture video frame. Make sure camera is active.');
      return;
    }
    setSubmitting(true);
    setLastResult(null);
    try {
      const result = await registerOwnFace(frame);
      setLastResult(result);
      if (result.status === 'ACCEPTED') {
        setSampleCount(result.sample_count);
        setIsReady(result.ready);
        toast.success(`Face sample ${result.sample_count} registered successfully!`);
      } else {
        toast.error(REJECTION_COPY[result.reason] || result.detail || 'Sample rejected. Please reposition and retry.');
      }
    } catch (err) {
      const errorMsg = err.message || 'Error communicating with face recognition engine.';
      setLastResult({ status: 'REJECTED', detail: errorMsg });
      toast.error(errorMsg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async () => {
    if (!window.confirm('Are you sure you want to clear all enrolled face samples and re-register?')) {
      return;
    }
    setResetting(true);
    try {
      await deleteOwnFaceRegistration();
      setSampleCount(0);
      setIsReady(false);
      setLastResult(null);
      toast.info('Face registration reset. You can now record fresh samples.');
    } catch (err) {
      toast.error(err.message || 'Failed to reset face registration.');
    } finally {
      setResetting(false);
    }
  };

  return (
    <AppLayout>
      {/* Header bar with breadcrumb/back */}
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
            <Link
              to={`/student/${hostel || 'boys'}/dashboard`}
              className="text-xs text-secondary"
              style={{ textDecoration: 'none' }}
            >
              &larr; Back to Dashboard
            </Link>
          </div>
          <h1 className="section-title">Face Access &amp; Biometric Registration</h1>
          <p className="section-sub">
            Enroll your face samples for automatic kiosk attendance and mess verification.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {sampleCount > 0 && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={resetting || submitting}
              onClick={handleReset}
            >
              {resetting ? 'Resetting...' : 'Reset & Re-enroll'}
            </button>
          )}
        </div>
      </div>

      <div className="card" style={{ maxWidth: 640, margin: '0 auto' }}>
        {/* Engine Status Banner */}
        <div style={{ marginBottom: 16 }}>
          {engineStatus === 'initializing' && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                padding: '8px 12px',
                borderRadius: 8,
                background: 'rgba(59, 130, 246, 0.1)',
                border: '1px solid rgba(59, 130, 246, 0.3)',
                fontSize: 13,
                color: '#3b82f6',
              }}
            >
              <div className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
              <span>Initializing face recognition engine...</span>
            </div>
          )}

          {engineStatus === 'ready' && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                padding: '8px 12px',
                borderRadius: 8,
                background: 'rgba(16, 185, 129, 0.1)',
                border: '1px solid rgba(16, 185, 129, 0.3)',
                fontSize: 13,
                color: '#10b981',
              }}
            >
              <span>✓</span>
              <span>Face recognition ready (ArcFace / InsightFace)</span>
            </div>
          )}

          {engineStatus === 'unavailable' && (
            <div
              style={{
                padding: '10px 14px',
                borderRadius: 8,
                background: 'rgba(239, 68, 68, 0.1)',
                border: '1px solid rgba(239, 68, 68, 0.3)',
                fontSize: 13,
                color: '#ef4444',
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: 2 }}>⚠️ Face Recognition Engine Unavailable</div>
              <div style={{ fontSize: 12, opacity: 0.9 }}>{engineError}</div>
              <button
                type="button"
                className="btn btn-secondary btn-xs mt-8"
                onClick={loadStatus}
              >
                &#8635; Retry Engine Connection
              </button>
            </div>
          )}
        </div>

        {/* Camera View / Fallback */}
        {cameraLoading ? (
          <div style={{ textAlign: 'center', padding: '48px 16px' }}>
            <div className="spinner" style={{ margin: '0 auto 16px' }} />
            <p className="text-secondary font-medium">Starting camera...</p>
            <p className="text-xs text-muted mt-4">Please allow camera permissions if prompted by your browser.</p>
          </div>
        ) : cameraError ? (
          <div style={{ textAlign: 'center', padding: '32px 16px' }}>
            <div className="error-banner mb-16" style={{ textAlign: 'left' }}>
              <strong>Camera Access Notice:</strong> {cameraError}
            </div>
            <button type="button" className="btn btn-primary" onClick={retry}>
              &#8635; Retry Camera Access
            </button>
          </div>
        ) : (
          <>
            <div className="camera-frame" style={{ position: 'relative', overflow: 'hidden', borderRadius: 12 }}>
              <video ref={videoRef} muted playsInline style={{ width: '100%', display: 'block' }} />

              {/* Visual Oval Face Guide Overlay */}
              <div
                style={{
                  position: 'absolute',
                  top: '12%',
                  left: '25%',
                  width: '50%',
                  height: '76%',
                  border: submitting
                    ? '2px solid var(--accent, #3b82f6)'
                    : lastResult?.status === 'ACCEPTED'
                    ? '2px solid #10b981'
                    : '2px dashed rgba(255, 255, 255, 0.65)',
                  borderRadius: '50%',
                  boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.35)',
                  pointerEvents: 'none',
                  transition: 'border-color 0.2s ease',
                }}
              />

              {/* Status Banner inside viewfinder */}
              <div
                style={{
                  position: 'absolute',
                  bottom: 12,
                  left: 12,
                  right: 12,
                  background: 'rgba(0, 0, 0, 0.75)',
                  backdropFilter: 'blur(8px)',
                  color: '#fff',
                  padding: '8px 14px',
                  borderRadius: 8,
                  fontSize: 13,
                  textAlign: 'center',
                }}
              >
                {submitting
                  ? 'Extracting ArcFace facial embeddings...'
                  : getGuidance()}
              </div>
            </div>

            {/* Sample Step Indicator Cards */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(90px, 1fr))', gap: 8, marginTop: 16 }}>
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  textAlign: 'center',
                  background: sampleCount >= 1 ? 'var(--success-bg)' : 'var(--bg-panel-alt)',
                  border: sampleCount >= 1 ? '1px solid var(--success)' : '1px solid var(--border-subtle)',
                  fontSize: 12,
                }}
              >
                <div style={{ fontWeight: 600 }}>{sampleCount >= 1 ? '✓ Sample 1' : 'Sample 1'}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>Frontal</div>
              </div>
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  textAlign: 'center',
                  background: sampleCount >= 2 ? 'var(--success-bg)' : 'var(--bg-panel-alt)',
                  border: sampleCount >= 2 ? '1px solid var(--success)' : '1px solid var(--border-subtle)',
                  fontSize: 12,
                }}
              >
                <div style={{ fontWeight: 600 }}>{sampleCount >= 2 ? '✓ Sample 2' : 'Sample 2'}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>Left angle</div>
              </div>
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  textAlign: 'center',
                  background: sampleCount >= 3 ? 'var(--success-bg)' : 'var(--bg-panel-alt)',
                  border: sampleCount >= 3 ? '1px solid var(--success)' : '1px solid var(--border-subtle)',
                  fontSize: 12,
                }}
              >
                <div style={{ fontWeight: 600 }}>{sampleCount >= 3 ? '✓ Sample 3' : 'Sample 3'}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>Right angle</div>
              </div>
            </div>

            {/* Progress Bar */}
            <div className="mt-16">
              <div className="flex-between text-xs text-secondary mb-6">
                <span>Enrolled Samples: <strong>{sampleCount} / 3 minimum</strong></span>
                <span>{isReady ? 'Biometric Profile Active' : 'Minimum 3 needed'}</span>
              </div>
              <div className="progress-bar">
                <div
                  className="progress-bar-fill"
                  style={{
                    width: `${Math.min((sampleCount / 3) * 100, 100)}%`,
                    backgroundColor: isReady ? '#10b981' : undefined,
                  }}
                />
              </div>
            </div>

            {/* Last Result Notice */}
            {lastResult && (
              <div
                className={`mt-12 p-8 text-sm rounded ${
                  lastResult.status === 'ACCEPTED'
                    ? 'badge-success'
                    : 'badge-warning'
                }`}
                style={{ padding: '8px 12px' }}
              >
                {lastResult.status === 'ACCEPTED'
                  ? `Success: Sample registered with high confidence.`
                  : REJECTION_COPY[lastResult.reason] || lastResult.detail || 'Sample rejected.'}
              </div>
            )}

            {/* Action Buttons */}
            <div className="flex gap-12 mt-16">
              <button
                type="button"
                className="btn btn-primary btn-block"
                disabled={!ready || submitting || engineStatus === 'unavailable'}
                onClick={captureSample}
              >
                {submitting
                  ? 'Analyzing Frame...'
                  : engineStatus === 'unavailable'
                  ? 'Face Engine Unavailable'
                  : 'Capture Face Sample'}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                title="Restart webcam"
                onClick={retry}
              >
                &#8635;
              </button>
            </div>
          </>
        )}
      </div>
    </AppLayout>
  );
}
