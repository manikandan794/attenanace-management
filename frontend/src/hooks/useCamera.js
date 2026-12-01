import { useCallback, useEffect, useRef, useState } from 'react';

const INIT_TIMEOUT_MS = 12000;

function hasLiveVideoTrack(stream) {
  if (!stream) return false;
  return stream.getVideoTracks().some((t) => t.readyState === 'live');
}

function hasDecodedFrame(video, stream) {
  return Boolean(
    video &&
    stream &&
    hasLiveVideoTrack(stream) &&
    video.srcObject === stream &&
    video.readyState >= 2 &&
    video.videoWidth > 0 &&
    video.videoHeight > 0 &&
    !video.ended
  );
}

export function useCamera({ initialFacingMode = 'user' } = {}) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const captureCanvasRef = useRef(null);
  const requestSeqRef = useRef(0);
  const detachVideoListenersRef = useRef(null);

  const [facingMode, setFacingMode] = useState(initialFacingMode);
  const [streamVersion, setStreamVersion] = useState(0);
  const [ready, setReady] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [errorType, setErrorType] = useState(null); // 'insecure' | 'denied' | 'not_found' | 'in_use' | 'disconnected' | 'unknown'
  const [videoDimensions, setVideoDimensions] = useState({ width: 0, height: 0 });

  const clearVideoAttachment = useCallback(() => {
    if (detachVideoListenersRef.current) {
      detachVideoListenersRef.current();
      detachVideoListenersRef.current = null;
    }
  }, []);

  const stopStream = useCallback((stream) => {
    if (!stream) return;
    stream.getTracks().forEach((t) => {
      t.onended = null;
      try {
        t.stop();
      } catch {
        // Ignore already-stopped track errors
      }
    });
  }, []);

  const stopCamera = useCallback(() => {
    requestSeqRef.current += 1;
    clearVideoAttachment();
    if (streamRef.current) {
      stopStream(streamRef.current);
      streamRef.current = null;
    }
    if (videoRef.current) {
      try {
        videoRef.current.pause();
      } catch {
        // Ignore pause errors
      }
      videoRef.current.srcObject = null;
    }
    setReady(false);
    setVideoDimensions({ width: 0, height: 0 });
  }, [clearVideoAttachment, stopStream]);

  const attachAndWaitForFrame = useCallback((video, stream, seq) => {
    if (!video || !stream) return;
    clearVideoAttachment();

    // Ensure mobile WebKit / Android Chrome autoplay policies are satisfied
    video.autoplay = true;
    video.muted = true;
    video.playsInline = true;
    video.setAttribute('autoplay', '');
    video.setAttribute('muted', '');
    video.setAttribute('playsinline', '');

    if (video.srcObject !== stream) {
      video.srcObject = stream;
    }

    let settled = false;
    let rafId = null;
    let rvfcId = null;
    let timeoutId = null;

    const cleanup = () => {
      settled = true;
      video.removeEventListener('loadedmetadata', checkReady);
      video.removeEventListener('loadeddata', checkReady);
      video.removeEventListener('canplay', checkReady);
      video.removeEventListener('playing', checkReady);
      video.removeEventListener('resize', checkReady);
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (rvfcId !== null && typeof video.cancelVideoFrameCallback === 'function') {
        try {
          video.cancelVideoFrameCallback(rvfcId);
        } catch {
          // Ignore callback cancellation errors
        }
        rvfcId = null;
      }
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
        timeoutId = null;
      }
    };

    detachVideoListenersRef.current = cleanup;

    const markReady = () => {
      if (settled || requestSeqRef.current !== seq || streamRef.current !== stream) return;
      if (!hasDecodedFrame(video, stream)) return;
      cleanup();
      setVideoDimensions({
        width: video.videoWidth,
        height: video.videoHeight,
      });
      setReady(true);
      setLoading(false);
    };

    const schedulePaintedFrameCheck = () => {
      if (settled || requestSeqRef.current !== seq) return;
      if (typeof video.requestVideoFrameCallback === 'function') {
        rvfcId = video.requestVideoFrameCallback(() => {
          rvfcId = null;
          markReady();
        });
        // Fallback in case rVFC waits while tab/frame throttles
        rafId = requestAnimationFrame(() => {
          rafId = null;
          markReady();
        });
      } else {
        rafId = requestAnimationFrame(() => {
          rafId = null;
          markReady();
        });
      }
    };

    function checkReady() {
      if (settled || requestSeqRef.current !== seq || streamRef.current !== stream) return;
      if (hasDecodedFrame(video, stream)) {
        schedulePaintedFrameCheck();
      }
    }

    video.addEventListener('loadedmetadata', checkReady);
    video.addEventListener('loadeddata', checkReady);
    video.addEventListener('canplay', checkReady);
    video.addEventListener('playing', checkReady);
    video.addEventListener('resize', checkReady);

    timeoutId = setTimeout(() => {
      if (settled || requestSeqRef.current !== seq || streamRef.current !== stream) return;
      if (hasDecodedFrame(video, stream)) {
        markReady();
        return;
      }
      cleanup();
      setReady(false);
      setLoading(false);
      setErrorType('unknown');
      setError('Camera started, but no video frames were received. Check if another app is blocking the webcam and click Retry.');
    }, INIT_TIMEOUT_MS);

    video.play().catch(() => {
      // Muted inline playback is normally allowed; fallback events still drive readiness if play settles asynchronously
    });

    checkReady();
  }, [clearVideoAttachment]);

  const startCamera = useCallback(async (overrideFacingMode) => {
    const targetFacing = overrideFacingMode || facingMode;
    stopCamera();
    const seq = requestSeqRef.current;

    setLoading(true);
    setReady(false);
    setError(null);
    setErrorType(null);

    if (
      typeof window !== 'undefined' &&
      !window.isSecureContext &&
      window.location.hostname !== 'localhost' &&
      window.location.hostname !== '127.0.0.1'
    ) {
      setError(
        'Camera requires HTTPS when accessing over LAN or Wi-Fi (http:// is blocked by modern browsers). Please access this system via HTTPS or configure browser flags.'
      );
      setErrorType('insecure');
      setLoading(false);
      return;
    }

    if (!navigator?.mediaDevices?.getUserMedia) {
      setError('Camera API is not supported or is blocked on this connection. Please use HTTPS.');
      setErrorType('insecure');
      setLoading(false);
      return;
    }

    let stream = null;
    try {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: targetFacing },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
          audio: false,
        });
      } catch (constraintErr) {
        if (constraintErr?.name === 'OverconstrainedError' || constraintErr?.name === 'ConstraintNotSatisfiedError') {
          stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        } else {
          throw constraintErr;
        }
      }

      // Discard orphaned stream if component unmounted, StrictMode restarted, or retry was clicked mid-flight
      if (requestSeqRef.current !== seq) {
        stopStream(stream);
        return;
      }

      streamRef.current = stream;
      const track = stream.getVideoTracks()[0];
      if (track) {
        track.onended = () => {
          if (requestSeqRef.current !== seq || streamRef.current !== stream) return;
          clearVideoAttachment();
          setReady(false);
          setLoading(false);
          setErrorType('disconnected');
          setError('Camera stream disconnected. Check the webcam connection and click Retry Camera.');
        };
      }

      setStreamVersion((v) => v + 1);
      if (videoRef.current) {
        attachAndWaitForFrame(videoRef.current, stream, seq);
      }
    } catch (err) {
      if (stream) stopStream(stream);
      if (requestSeqRef.current !== seq) return;

      setReady(false);
      setLoading(false);
      let userMsg = 'Camera access was denied or is unavailable.';
      let type = 'unknown';

      if (err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError') {
        userMsg =
          'Camera permission was denied. Please allow camera permissions in your browser address bar (click the camera/tune icon) and click Retry.';
        type = 'denied';
      } else if (err?.name === 'NotFoundError' || err?.name === 'DevicesNotFoundError') {
        userMsg = 'No camera device was detected. Please connect a webcam and click Retry.';
        type = 'not_found';
      } else if (err?.name === 'NotReadableError' || err?.name === 'TrackStartError') {
        userMsg =
          'Camera is currently in use by another application or tab. Please close other apps and click Retry.';
        type = 'in_use';
      } else {
        userMsg = `Camera error: ${err?.message || 'Unknown error'}. Please check device permissions.`;
      }

      setError(userMsg);
      setErrorType(type);
    }
  }, [facingMode, stopCamera, stopStream, clearVideoAttachment, attachAndWaitForFrame]);

  // Safety net: if the consumer mounted <video> after getUserMedia resolved, attach the live stream automatically
  useEffect(() => {
    const stream = streamRef.current;
    const video = videoRef.current;
    if (!error && stream && video && video.srcObject !== stream) {
      attachAndWaitForFrame(video, stream, requestSeqRef.current);
    }
  }, [streamVersion, loading, error, attachAndWaitForFrame]);

  useEffect(() => {
    const timer = setTimeout(() => {
      startCamera();
    }, 0);
    return () => {
      clearTimeout(timer);
      stopCamera();
    };
  }, [startCamera, stopCamera]);

  const toggleFacingMode = useCallback(() => {
    setFacingMode((prev) => (prev === 'user' ? 'environment' : 'user'));
  }, []);

  const retry = useCallback(() => {
    startCamera(facingMode);
  }, [startCamera, facingMode]);

  const captureFrame = useCallback((options = {}) => {
    const video = videoRef.current;
    const stream = streamRef.current;
    if (!hasDecodedFrame(video, stream)) {
      return null;
    }
    const { maxWidth = null, quality = 0.88, roi = null } = options;

    let sx = 0;
    let sy = 0;
    let sw = video.videoWidth;
    let sh = video.videoHeight;

    if (roi && typeof roi.x === 'number' && typeof roi.y === 'number' && typeof roi.w === 'number' && typeof roi.h === 'number') {
      sx = Math.max(0, Math.min(video.videoWidth - 16, Math.round(roi.x * video.videoWidth)));
      sy = Math.max(0, Math.min(video.videoHeight - 16, Math.round(roi.y * video.videoHeight)));
      sw = Math.max(16, Math.min(video.videoWidth - sx, Math.round(roi.w * video.videoWidth)));
      sh = Math.max(16, Math.min(video.videoHeight - sy, Math.round(roi.h * video.videoHeight)));
    }

    let targetW = sw;
    let targetH = sh;
    if (maxWidth && targetW > maxWidth) {
      const scale = maxWidth / targetW;
      targetW = Math.round(targetW * scale);
      targetH = Math.max(1, Math.round(targetH * scale));
    }

    if (!captureCanvasRef.current) {
      captureCanvasRef.current = document.createElement('canvas');
    }
    const canvas = captureCanvasRef.current;
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(video, sx, sy, sw, sh, 0, 0, targetW, targetH);
    return canvas.toDataURL('image/jpeg', quality);
  }, []);

  return {
    videoRef,
    ready,
    loading,
    error,
    errorType,
    facingMode,
    videoDimensions,
    toggleFacingMode,
    captureFrame,
    retry,
    stop: stopCamera,
  };
}
