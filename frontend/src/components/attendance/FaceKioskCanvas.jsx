import { useEffect, useRef } from 'react';
import { computeCoverTransform, computeDisplayedRoi } from '../../utils/kioskRoi';

// Visual palette matching Hostel Face Attendance state requirements
const KIOSK_COLOR_HEX = {
  yellow: '#eab308',
  blue: '#3b82f6',
  green: '#22c55e',
  orange: '#f97316',
  red: '#ef4444',
};

// Anatomical contour paths for InsightFace 2d106det landmarks
const CONTOUR_GROUPS = [
  { start: 0, end: 32, closed: false },   // Jawline / chin
  { start: 43, end: 51, closed: false },  // Left eyebrow
  { start: 97, end: 105, closed: false }, // Right eyebrow
  { start: 33, end: 42, closed: true },   // Left eye contour
  { start: 87, end: 96, closed: true },   // Right eye contour
  { start: 72, end: 86, closed: false },  // Nose bridge & nostrils
  { start: 52, end: 63, closed: true },   // Outer lips
  { start: 64, end: 71, closed: true },   // Inner lips
];

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function drawRoundedRectPath(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w * 0.5, h * 0.5);
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

function drawCornerBrackets(ctx, x, y, w, h, color, lineWidth = 3) {
  const corner = Math.max(14, Math.min(34, Math.min(w, h) * 0.22));
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Top-left
  ctx.beginPath();
  ctx.moveTo(x, y + corner);
  ctx.lineTo(x, y);
  ctx.lineTo(x + corner, y);
  ctx.stroke();

  // Top-right
  ctx.beginPath();
  ctx.moveTo(x + w - corner, y);
  ctx.lineTo(x + w, y);
  ctx.lineTo(x + w, y + corner);
  ctx.stroke();

  // Bottom-right
  ctx.beginPath();
  ctx.moveTo(x + w, y + h - corner);
  ctx.lineTo(x + w, y + h);
  ctx.lineTo(x + w - corner, y + h);
  ctx.stroke();

  // Bottom-left
  ctx.beginPath();
  ctx.moveTo(x + corner, y + h);
  ctx.lineTo(x, y + h);
  ctx.lineTo(x, y + h - corner);
  ctx.stroke();
}

export default function FaceKioskCanvas({
  videoRef,
  detection,
  visualColor = 'yellow',
  isVerifying = false,
  mirrored = true,
}) {
  const canvasRef = useRef(null);
  const targetRef = useRef({ bbox: null, allBboxes: [], keypoints: null, landmarks106: null, updatedAt: 0 });
  const smoothRef = useRef({ bbox: null, keypoints: null, landmarks106: null });
  const metaRef = useRef({ visualColor, isVerifying, mirrored });

  useEffect(() => {
    metaRef.current = { visualColor, isVerifying, mirrored };
  }, [visualColor, isVerifying, mirrored]);

  useEffect(() => {
    if (!detection || (!detection.bbox && (!detection.all_bboxes || detection.all_bboxes.length === 0))) {
      targetRef.current = {
        bbox: null,
        allBboxes: [],
        keypoints: null,
        landmarks106: null,
        updatedAt: performance.now(),
      };
      return;
    }
    targetRef.current = {
      bbox: detection.bbox || null,
      allBboxes: Array.isArray(detection.all_bboxes) ? detection.all_bboxes : [],
      keypoints: Array.isArray(detection.keypoints) ? detection.keypoints : null,
      landmarks106: Array.isArray(detection.landmarks_106) ? detection.landmarks_106 : null,
      updatedAt: performance.now(),
    };
  }, [detection]);

  useEffect(() => {
    let rafId = null;

    const render = (now) => {
      const canvas = canvasRef.current;
      const video = videoRef?.current;
      if (canvas && video) {
        const rect = canvas.getBoundingClientRect();
        const dpr = window.devicePixelRatio || 1;
        const targetW = Math.max(1, Math.round(rect.width * dpr));
        const targetH = Math.max(1, Math.round(rect.height * dpr));
        if (canvas.width !== targetW || canvas.height !== targetH) {
          canvas.width = targetW;
          canvas.height = targetH;
        }

        const ctx = canvas.getContext('2d');
        ctx.save();
        ctx.clearRect(0, 0, targetW, targetH);

        const { visualColor: colorKey, isVerifying: verifying, mirrored: isMirrored } = metaRef.current;
        const strokeColor = KIOSK_COLOR_HEX[colorKey] || KIOSK_COLOR_HEX.yellow;
        const { drawW, drawH, offsetX, offsetY } = computeCoverTransform(video, targetW, targetH);

        // Draw centered portrait Recognition Zone (ROI) and dim surrounding preview
        const roiRect = computeDisplayedRoi(targetW, targetH);
        ctx.save();
        ctx.beginPath();
        ctx.rect(0, 0, targetW, targetH);
        drawRoundedRectPath(ctx, roiRect.x, roiRect.y, roiRect.w, roiRect.h, 14 * dpr);
        ctx.fillStyle = 'rgba(4, 8, 18, 0.56)';
        ctx.fill('evenodd');
        ctx.restore();

        ctx.save();
        ctx.beginPath();
        drawRoundedRectPath(ctx, roiRect.x, roiRect.y, roiRect.w, roiRect.h, 14 * dpr);
        ctx.strokeStyle = `${strokeColor}99`;
        ctx.lineWidth = 1.6 * dpr;
        ctx.stroke();
        drawCornerBrackets(ctx, roiRect.x, roiRect.y, roiRect.w, roiRect.h, strokeColor, 2.6 * dpr);
        ctx.restore();

        const mapX = (nx) => {
          const xNorm = isMirrored ? 1 - nx : nx;
          return offsetX + xNorm * drawW;
        };
        const mapY = (ny) => offsetY + ny * drawH;

        const target = targetRef.current;
        const ageMs = now - target.updatedAt;
        const hasFreshFace = Boolean(target.bbox) && ageMs < 650;

        if (!hasFreshFace) {
          smoothRef.current.bbox = null;
          smoothRef.current.keypoints = null;
          smoothRef.current.landmarks106 = null;
        }

        // Multiple face boxes overlay
        if (target.allBboxes.length > 1 && ageMs < 650) {
          ctx.strokeStyle = KIOSK_COLOR_HEX.orange;
          ctx.lineWidth = 2.5 * dpr;
          ctx.setLineDash([8 * dpr, 5 * dpr]);
          for (const box of target.allBboxes) {
            const x = isMirrored ? mapX(box.x + box.w) : mapX(box.x);
            const y = mapY(box.y);
            const w = box.w * drawW;
            const h = box.h * drawH;
            ctx.strokeRect(x, y, w, h);
          }
          ctx.setLineDash([]);
        } else if (hasFreshFace && target.bbox) {
          // Smooth interpolation for fluid 60fps tracking
          const alpha = 0.36;
          if (!smoothRef.current.bbox) {
            smoothRef.current.bbox = { ...target.bbox };
          } else {
            smoothRef.current.bbox = {
              x: lerp(smoothRef.current.bbox.x, target.bbox.x, alpha),
              y: lerp(smoothRef.current.bbox.y, target.bbox.y, alpha),
              w: lerp(smoothRef.current.bbox.w, target.bbox.w, alpha),
              h: lerp(smoothRef.current.bbox.h, target.bbox.h, alpha),
            };
          }

          if (target.landmarks106 && target.landmarks106.length === 106) {
            if (!smoothRef.current.landmarks106 || smoothRef.current.landmarks106.length !== 106) {
              smoothRef.current.landmarks106 = target.landmarks106.map((p) => [p[0], p[1]]);
            } else {
              for (let i = 0; i < 106; i++) {
                smoothRef.current.landmarks106[i][0] = lerp(
                  smoothRef.current.landmarks106[i][0],
                  target.landmarks106[i][0],
                  alpha
                );
                smoothRef.current.landmarks106[i][1] = lerp(
                  smoothRef.current.landmarks106[i][1],
                  target.landmarks106[i][1],
                  alpha
                );
              }
            }
          } else {
            smoothRef.current.landmarks106 = null;
          }

          if (target.keypoints && target.keypoints.length === 5) {
            if (!smoothRef.current.keypoints || smoothRef.current.keypoints.length !== 5) {
              smoothRef.current.keypoints = target.keypoints.map((p) => [p[0], p[1]]);
            } else {
              for (let i = 0; i < 5; i++) {
                smoothRef.current.keypoints[i][0] = lerp(smoothRef.current.keypoints[i][0], target.keypoints[i][0], alpha);
                smoothRef.current.keypoints[i][1] = lerp(smoothRef.current.keypoints[i][1], target.keypoints[i][1], alpha);
              }
            }
          } else {
            smoothRef.current.keypoints = null;
          }

          const sb = smoothRef.current.bbox;
          const bx = isMirrored ? mapX(sb.x + sb.w) : mapX(sb.x);
          const by = mapY(sb.y);
          const bw = sb.w * drawW;
          const bh = sb.h * drawH;

          // Subtle box fill & thin perimeter
          ctx.fillStyle = `${strokeColor}14`;
          ctx.fillRect(bx, by, bw, bh);
          ctx.strokeStyle = `${strokeColor}55`;
          ctx.lineWidth = 1.25 * dpr;
          ctx.strokeRect(bx, by, bw, bh);

          // Glowing corner brackets
          ctx.shadowColor = strokeColor;
          ctx.shadowBlur = 10 * dpr;
          drawCornerBrackets(ctx, bx, by, bw, bh, strokeColor, 3.2 * dpr);
          ctx.shadowBlur = 0;

          // Real-time scanning beam inside bounding box during VERIFYING
          if (verifying) {
            const phase = (now % 1100) / 1100;
            const scanY = by + phase * bh;
            const grad = ctx.createLinearGradient(bx, scanY - 12 * dpr, bx, scanY + 12 * dpr);
            grad.addColorStop(0, 'rgba(59, 130, 246, 0)');
            grad.addColorStop(0.5, 'rgba(59, 130, 246, 0.55)');
            grad.addColorStop(1, 'rgba(59, 130, 246, 0)');
            ctx.fillStyle = grad;
            ctx.fillRect(bx + 2 * dpr, Math.max(by, scanY - 12 * dpr), Math.max(0, bw - 4 * dpr), 24 * dpr);
          }

          // Real 106-point anatomical facial mesh wireframe
          const lms = smoothRef.current.landmarks106;
          if (lms && lms.length === 106) {
            ctx.strokeStyle = `${strokeColor}88`;
            ctx.lineWidth = 1.15 * dpr;
            for (const grp of CONTOUR_GROUPS) {
              ctx.beginPath();
              for (let idx = grp.start; idx <= grp.end; idx++) {
                const px = mapX(lms[idx][0]);
                const py = mapY(lms[idx][1]);
                if (idx === grp.start) ctx.moveTo(px, py);
                else ctx.lineTo(px, py);
              }
              if (grp.closed) ctx.closePath();
              ctx.stroke();
            }

            // Delicate mesh dots
            ctx.fillStyle = `${strokeColor}cc`;
            for (let i = 0; i < lms.length; i++) {
              const px = mapX(lms[i][0]);
              const py = mapY(lms[i][1]);
              ctx.beginPath();
              ctx.arc(px, py, 1.45 * dpr, 0, Math.PI * 2);
              ctx.fill();
            }
          }

          // Primary 5 facial landmarks (eyes, nose, mouth corners)
          const kps = smoothRef.current.keypoints;
          if (kps) {
            ctx.fillStyle = '#ffffff';
            ctx.strokeStyle = strokeColor;
            ctx.lineWidth = 1.6 * dpr;
            for (const pt of kps) {
              const px = mapX(pt[0]);
              const py = mapY(pt[1]);
              ctx.beginPath();
              ctx.arc(px, py, 3.2 * dpr, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();
            }
          }
        }

        ctx.restore();
      }
      rafId = window.requestAnimationFrame(render);
    };

    rafId = window.requestAnimationFrame(render);
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [videoRef]);

  return (
    <canvas
      ref={canvasRef}
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        pointerEvents: 'none',
      }}
    />
  );
}
