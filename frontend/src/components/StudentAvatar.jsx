import { useEffect, useState } from 'react';
import { client } from '../api/client';

const SIZE_MAP = {
  xs: { cls: 'student-avatar-xs', px: 24, fontSize: 10 },
  sm: { cls: 'student-avatar-sm', px: 32, fontSize: 11 },
  md: { cls: 'student-avatar-md', px: 42, fontSize: 13 },
  lg: { cls: 'student-avatar-lg', px: 56, fontSize: 16 },
  xl: { cls: 'student-avatar-xl', px: 72, fontSize: 20 },
  '2xl': { cls: 'student-avatar-2xl', px: 96, fontSize: 24 },
};

const GRADIENTS = [
  'linear-gradient(135deg, #4f46e5, #7c3aed)',
  'linear-gradient(135deg, #2563eb, #06b6d4)',
  'linear-gradient(135deg, #059669, #0d9488)',
  'linear-gradient(135deg, #d97706, #ea580c)',
  'linear-gradient(135deg, #e11d48, #db2777)',
  'linear-gradient(135deg, #7c3aed, #c026d3)',
];

function getInitials(name) {
  if (!name) return '?';
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function getAvatarGradient(name = '') {
  let hash = 0;
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash);
  }
  const idx = Math.abs(hash) % GRADIENTS.length;
  return GRADIENTS[idx];
}

export default function StudentAvatar({
  studentPk,
  pendingId,
  photoPath,
  name = '',
  size = 'md',
  shape = 'circle',
  className = '',
  style = {},
}) {
  const [imgError, setImgError] = useState(false);
  const [blobUrl, setBlobUrl] = useState(null);
  const sizeConfig = SIZE_MAP[size] || SIZE_MAP.md;
  const isCircle = shape === 'circle';
  const borderRadius = isCircle ? '50%' : '10px';

  const isExternalUrl = Boolean(
    photoPath && (photoPath.startsWith('http://') || photoPath.startsWith('https://'))
  );
  const apiPath = photoPath && !isExternalUrl
    ? pendingId
      ? `/api/v1/registration/pending/${pendingId}/photo`
      : studentPk
      ? `/api/v1/students/${studentPk}/photo`
      : null
    : null;

  useEffect(() => {
    if (!apiPath) return undefined;
    let cancelled = false;
    let createdUrl = null;

    client
      .get(apiPath, { responseType: 'blob' })
      .then((res) => {
        if (cancelled) return;
        createdUrl = URL.createObjectURL(res.data);
        setBlobUrl(createdUrl);
        setImgError(false);
      })
      .catch(() => {
        if (!cancelled) {
          setBlobUrl(null);
          setImgError(true);
        }
      });

    return () => {
      cancelled = true;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [apiPath, photoPath]);

  const photoSrc = !imgError ? (isExternalUrl ? photoPath : apiPath ? blobUrl : null) : null;

  const containerStyle = {
    width: sizeConfig.px,
    height: sizeConfig.px,
    minWidth: sizeConfig.px,
    minHeight: sizeConfig.px,
    maxWidth: sizeConfig.px,
    maxHeight: sizeConfig.px,
    borderRadius,
    fontSize: sizeConfig.fontSize,
    ...style,
  };

  if (photoSrc) {
    return (
      <div
        className={`student-avatar ${sizeConfig.cls} ${isCircle ? 'circle' : 'rounded'} ${className}`}
        style={containerStyle}
      >
        <img
          src={photoSrc}
          alt={name ? `${name}'s photo` : 'Student profile'}
          onError={() => setImgError(true)}
          loading="lazy"
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            objectPosition: 'center',
            display: 'block',
            borderRadius: 'inherit',
          }}
        />
      </div>
    );
  }

  const gradient = getAvatarGradient(name);
  const initials = getInitials(name);

  return (
    <div
      className={`student-avatar ${sizeConfig.cls} ${isCircle ? 'circle' : 'rounded'} ${className}`}
      style={{
        ...containerStyle,
        background: gradient,
      }}
      title={name}
      aria-label={name ? `${name}'s avatar` : 'Student avatar'}
    >
      <span style={{ fontSize: sizeConfig.fontSize }}>{initials}</span>
    </div>
  );
}
