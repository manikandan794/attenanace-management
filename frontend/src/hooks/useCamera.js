import { useCallback, useEffect, useRef, useState } from 'react';

export function useCamera({ initialFacingMode = 'user' } = {}) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const captureCanvasRef = useRef(null);
  const [facingMode, setFacingMode] = useState(initialFacingMode);
  const [ready, setReady] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [errorType, setErrorType] = useState(null); // 'insecure' | 'denied' | 'not_found' | 'in_use' | 'disconnected' | 'unknown'
  const [videoDimensions, setVideoDimensions] = useState({ width: 0, height: 0 });

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => {
        t.onended = null;
        t.stop();
      });
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setReady(false);
  }, []);

  const startCamera = useCallback(async (overrideFacingMode) => {
    const targetFacing = overrideFacingMode || facingMode;
    setLoading(true);
    setError(null);
    setErrorType(null);
    stopCamera();

    // Check secure context
    if (
      typeof window !== 'undefined' &&
      !window.isSecureContext &&
      window.location.hostname !== 'localhost' &&
      window.location.hostname !== '127.0.0.1'
    ) {
      const msg =
        'Camera requires HTTPS when accessing over LAN or Wi-Fi (http:// is blocked by modern browsers). Please access this system via HTTPS or configure browser flags.';
      setError(msg);
      setErrorType('insecure');
      setLoading(false);
      return;
    }

    if (!navigator?.mediaDevices?.getUserMedia) {
      const msg =
        'Camera API is not supported or is blocked on this connection. Please use HTTPS.';
      setError(msg);
      setErrorType('insecure');
      setLoading(false);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: targetFacing },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });

      streamRef.current = stream;
      const track = stream.getVideoTracks()[0];
      if (track) {
        track.onended = () => {
          setReady(false);
          setErrorType('disconnected');
          setError('Camera stream disconnected. Check the webcam connection and click Retry Camera.');
        };
      }

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        try {
          await videoRef.current.play();
        } catch {
          // Play might require user gesture on some browsers
        }
        if (videoRef.current.videoWidth) {
          setVideoDimensions({
            width: videoRef.current.videoWidth,
            height: videoRef.current.videoHeight,
          });
        }
      }
      setReady(true);
      setLoading(false);
    } catch (err) {
      setLoading(false);
      let userMsg = 'Camera access was denied or is unavailable.';
      let type = 'unknown';

      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        userMsg =
          'Camera permission was denied. Please allow camera permissions in your browser address bar (click the camera/tune icon) and click Retry.';
        type = 'denied';
      } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
        userMsg = 'No camera device was detected. Please connect a webcam and click Retry.';
        type = 'not_found';
      } else if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
        userMsg =
          'Camera is currently in use by another application or tab. Please close other apps and click Retry.';
        type = 'in_use';
      } else {
        userMsg = `Camera error: ${err.message || 'Unknown error'}. Please check device permissions.`;
      }

      setError(userMsg);
      setErrorType(type);
    }
  }, [facingMode, stopCamera]);

  useEffect(() => {
    startCamera();
    return () => {
      stopCamera();
    };
  }, [startCamera, stopCamera]);

  const toggleFacingMode = useCallback(() => {
    const next = facingMode === 'user' ? 'environment' : 'user';
    setFacingMode(next);
  }, [facingMode]);

  const captureFrame = useCallback((options = {}) => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight || video.readyState < 2) {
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
    retry: () => startCamera(facingMode),
    stop: stopCamera,
  };
}

