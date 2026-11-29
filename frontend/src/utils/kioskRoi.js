function clamp01(v) {
  return Math.max(0, Math.min(1, v));
}

/**
 * Compute normalized [0..1] video-space -> pixel canvas mapping accounting for CSS object-fit: cover.
 */
export function computeCoverTransform(video, canvasW, canvasH) {
  const vw = video?.videoWidth || canvasW || 1;
  const vh = video?.videoHeight || canvasH || 1;
  const scale = Math.max(canvasW / vw, canvasH / vh);
  const drawW = vw * scale;
  const drawH = vh * scale;
  const offsetX = (canvasW - drawW) * 0.5;
  const offsetY = (canvasH - drawH) * 0.5;
  return { drawW, drawH, offsetX, offsetY };
}

/**
 * Compute the centered portrait Recognition Zone rectangle inside displayed canvas pixels.
 */
export function computeDisplayedRoi(canvasW, canvasH) {
  const safeW = Math.max(1, canvasW);
  const safeH = Math.max(1, canvasH);
  const h = Math.min(safeH * 0.76, safeW * 0.94);
  const w = Math.min(safeW * 0.62, h * 0.74);
  const x = (safeW - w) * 0.5;
  const y = Math.max(8, (safeH - h) * 0.5);
  return { x, y, w, h };
}

/**
 * Invert displayed canvas ROI pixels back into exact unmirrored [0..1] source video coordinates.
 */
export function computeSourceRoi(video, displayW, displayH, isMirrored = true) {
  if (!video || !video.videoWidth || !video.videoHeight || !displayW || !displayH) {
    return { x: 0.27, y: 0.12, w: 0.46, h: 0.76 };
  }

  const roiPx = computeDisplayedRoi(displayW, displayH);
  const { drawW, drawH, offsetX, offsetY } = computeCoverTransform(video, displayW, displayH);

  const ny1 = clamp01((roiPx.y - offsetY) / drawH);
  const ny2 = clamp01((roiPx.y + roiPx.h - offsetY) / drawH);

  let nx1;
  let nx2;
  if (isMirrored) {
    nx1 = clamp01(1 - (roiPx.x + roiPx.w - offsetX) / drawW);
    nx2 = clamp01(1 - (roiPx.x - offsetX) / drawW);
  } else {
    nx1 = clamp01((roiPx.x - offsetX) / drawW);
    nx2 = clamp01((roiPx.x + roiPx.w - offsetX) / drawW);
  }

  const x = Math.min(nx1, nx2);
  const y = Math.min(ny1, ny2);
  const w = Math.max(0.12, Math.abs(nx2 - nx1));
  const h = Math.max(0.12, Math.abs(ny2 - ny1));

  return {
    x: Number(x.toFixed(4)),
    y: Number(y.toFixed(4)),
    w: Number(Math.min(1 - x, w).toFixed(4)),
    h: Number(Math.min(1 - y, h).toFixed(4)),
  };
}
