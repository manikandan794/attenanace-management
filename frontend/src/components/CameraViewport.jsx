/**
 * Shared camera preview container with always-mounted <video> element during loading,
 * loading overlay, error recovery, and face-alignment oval guide.
 */
export default function CameraViewport({
  videoRef,
  loading,
  ready,
  error,
  onRetry,
  ovalBorderColor = '2px dashed rgba(255, 255, 255, 0.65)',
  bottomBanner = null,
  loadingText = 'Starting camera...',
  loadingSubtext = 'Please allow camera permissions if prompted by your browser.',
  retryLabel = 'Retry Camera Access',
  compact = false,
}) {
  if (error) {
    return (
      <div style={{ textAlign: 'center', padding: compact ? '24px 16px' : '32px 16px' }}>
        <div className="error-banner mb-16" style={{ textAlign: 'left' }}>
          <strong>Camera Access Notice:</strong> {error}
        </div>
        <button type="button" className="btn btn-primary" onClick={onRetry}>
          &#8635; {retryLabel}
        </button>
      </div>
    );
  }

  const showOverlay = loading || !ready;

  return (
    <div className="camera-frame" style={{ position: 'relative', overflow: 'hidden', borderRadius: compact ? 8 : 12 }}>
      <video
        ref={videoRef}
        autoPlay
        muted
        playsInline
        style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
      />

      {showOverlay ? (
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
            zIndex: 2,
          }}
        >
          <div className="spinner" style={{ margin: '0 auto 12px' }} />
          <p className="text-secondary font-medium text-sm">{loadingText}</p>
          {loadingSubtext && (
            <p className="text-xs text-muted mt-4">{loadingSubtext}</p>
          )}
        </div>
      ) : (
        <>
          <div
            style={{
              position: 'absolute',
              top: '12%',
              left: '25%',
              width: '50%',
              height: '76%',
              border: ovalBorderColor,
              borderRadius: '50%',
              boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.35)',
              pointerEvents: 'none',
              transition: 'border-color 0.2s ease',
            }}
          />

          {bottomBanner && (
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
              {bottomBanner}
            </div>
          )}
        </>
      )}
    </div>
  );
}
