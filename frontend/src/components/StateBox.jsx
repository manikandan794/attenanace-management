export function LoadingBox({ label = 'Loading...' }) {
  return (
    <div className="state-box">
      <div className="spinner" />
      <div>{label}</div>
    </div>
  );
}

export function ErrorBox({ error, onRetry }) {
  return (
    <div className="state-box">
      <div style={{ fontSize: 28 }}>&#9888;</div>
      <div>{error?.message || 'Something went wrong.'}</div>
      {onRetry && (
        <button className="btn btn-secondary btn-sm" onClick={onRetry}>Retry</button>
      )}
    </div>
  );
}

export function EmptyBox({ label = 'Nothing here yet.' }) {
  return (
    <div className="state-box">
      <div style={{ fontSize: 28, opacity: 0.5 }}>&#128193;</div>
      <div>{label}</div>
    </div>
  );
}
