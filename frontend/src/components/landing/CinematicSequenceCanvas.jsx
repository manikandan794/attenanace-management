import { useEffect, useRef } from 'react';
import { WALKTHROUGH_FRAMES, WALKTHROUGH_TOTAL_FRAMES } from './walkthroughManifest';

/**
 * Scroll-controlled 3D image-sequence canvas renderer.
 * - Shows Frame 1 <img> fallback underneath transparent <canvas> until painted (zero blank screen).
 * - Decodes frames off the main thread (img.decode()) before caching cleanly.
 * - Loads strictly outward/nearby around active scroll position so intermediate frames never starve.
 * - Prevents stale async completions and distant forward jumps from overwriting/skipping frames.
 */
export default function CinematicSequenceCanvas({
  stageRef,
  reducedMotion = false,
  onScrollStateChange,
}) {
  const canvasRef = useRef(null);
  const scrollCallbackRef = useRef(onScrollStateChange);

  useEffect(() => {
    scrollCallbackRef.current = onScrollStateChange;
  }, [onScrollStateChange]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const stageEl = stageRef?.current;
    if (!canvas || !stageEl) return undefined;

    const ctx = canvas.getContext('2d', { alpha: true });
    if (!ctx) return undefined;

    const isLowMem =
      (typeof navigator !== 'undefined' && navigator.deviceMemory && navigator.deviceMemory <= 4) ||
      window.innerWidth <= 768;
    // Desktop holds all 238 1280x720 frames cleanly; constrained mobile keeps bounded LRU cache
    const maxCacheSize = isLowMem ? 110 : WALKTHROUGH_TOTAL_FRAMES;
    const maxConcurrency = isLowMem ? 5 : 8;

    const loadedCache = new Map(); // index -> HTMLImageElement (already decoded)
    const lastUsedAt = new Map();  // index -> access tick
    const inFlight = new Set();
    const failedFrames = new Set();
    let accessTick = 0;

    let targetFrame = 0;
    let smoothedFrame = 0;
    let lastDrawnIndex = -1;
    let lastStageBucket = -1;
    let lastScrolledFlag = false;
    let animRafId = null;
    let resizeRafId = null;
    let destroyed = false;

    const getStageBucket = (progress) => {
      if (progress < 0.09) return 0; // Welcome + Scroll to Explore
      if (progress < 0.54) return 1; // Built-in 3D cards: Comfortable Living & Smart Attendance
      if (progress < 0.70) return 2; // Mess 3D card (right) -> bottom-left Smart Mess caption
      if (progress < 0.89) return 3; // Built-in 3D card: Connected Hostel
      return 4;                      // Reception atrium -> Residence Selection transition
    };

    const evictIfNeeded = (pivotIdx) => {
      if (loadedCache.size <= maxCacheSize) return;
      while (loadedCache.size > maxCacheSize) {
        let candidateIdx = -1;
        let maxDist = -1;
        for (const key of loadedCache.keys()) {
          if (key === 0 || key === WALKTHROUGH_TOTAL_FRAMES - 1 || key === lastDrawnIndex) continue;
          const dist = Math.abs(key - pivotIdx);
          const age = accessTick - (lastUsedAt.get(key) || 0);
          const score = dist * 4 + age * 0.1;
          if (score > maxDist) {
            maxDist = score;
            candidateIdx = key;
          }
        }
        if (candidateIdx === -1) break;
        const staleImg = loadedCache.get(candidateIdx);
        loadedCache.delete(candidateIdx);
        lastUsedAt.delete(candidateIdx);
        if (staleImg) staleImg.src = '';
      }
    };

    const resizeCanvas = () => {
      const parent = canvas.parentElement;
      if (!parent) return false;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(1, parent.clientWidth);
      const h = Math.max(1, parent.clientHeight);
      const targetW = Math.floor(w * dpr);
      const targetH = Math.floor(h * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';
        lastDrawnIndex = -1;
        return true;
      }
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      return false;
    };

    const selectFrameToDraw = (desiredIdx) => {
      if (loadedCache.has(desiredIdx)) return desiredIdx;
      // Allow +-2 micro-step smoothness while decoding exact frame; otherwise hold lastDrawnIndex
      for (const offset of [1, -1, 2, -2]) {
        const candidate = desiredIdx + offset;
        if (candidate >= 0 && candidate < WALKTHROUGH_TOTAL_FRAMES && loadedCache.has(candidate)) {
          return candidate;
        }
      }
      // If user dragged scrollbar far (>25 frames) from lastDrawnIndex and local window isn't ready yet, allow nearest within +-14
      if (lastDrawnIndex === -1 || Math.abs(desiredIdx - lastDrawnIndex) > 25) {
        for (let offset = 3; offset <= 14; offset++) {
          for (const candidate of [desiredIdx - offset, desiredIdx + offset]) {
            if (candidate >= 0 && candidate < WALKTHROUGH_TOTAL_FRAMES && loadedCache.has(candidate)) {
              return candidate;
            }
          }
        }
      }
      return -1;
    };

    const paintImage = (img, idx) => {
      const cw = canvas.width;
      const ch = canvas.height;
      const iw = img.naturalWidth;
      const ih = img.naturalHeight;
      if (!cw || !ch || !iw || !ih) return;

      const canvasRatio = cw / ch;
      const imgRatio = iw / ih;

      ctx.fillStyle = '#FBF5F2';
      ctx.fillRect(0, 0, cw, ch);

      if (canvasRatio >= 1.12) {
        let drawW;
        let drawH;
        if (canvasRatio > imgRatio) {
          drawW = cw;
          drawH = cw / imgRatio;
        } else {
          drawH = ch;
          drawW = ch * imgRatio;
        }
        ctx.drawImage(img, (cw - drawW) / 2, (ch - drawH) / 2, drawW, drawH);
      } else {
        const drawW = cw;
        const drawH = cw / imgRatio;
        const centerY = Math.max(0, (ch - drawH) * 0.44);

        ctx.save();
        ctx.filter = 'blur(24px)';
        ctx.globalAlpha = 0.28;
        const coverH = ch;
        const coverW = ch * imgRatio;
        ctx.drawImage(img, (cw - coverW) / 2, 0, coverW, coverH);
        ctx.restore();

        ctx.drawImage(img, 0, centerY, drawW, drawH);
      }

      lastDrawnIndex = idx;
      lastUsedAt.set(idx, ++accessTick);
      canvas.dataset.frame = String(idx + 1);
      canvas.dataset.loaded = String(loadedCache.size);
    };

    const drawFrame = (desiredIdx, forceRedraw = false) => {
      if (canvas.width === 0 || canvas.height === 0) return;
      const idxToDraw = selectFrameToDraw(desiredIdx);
      if (idxToDraw === -1) return; // Hold current frame cleanly without clearing
      if (!forceRedraw && idxToDraw === lastDrawnIndex) return;

      const img = loadedCache.get(idxToDraw);
      if (!img || !img.complete || img.naturalWidth === 0) return;
      paintImage(img, idxToDraw);
    };

    const pickNextIndices = (pivotIdx, limit) => {
      const candidates = [];
      const seen = new Set();

      const consider = (idx) => {
        if (idx < 0 || idx >= WALKTHROUGH_TOTAL_FRAMES) return;
        if (seen.has(idx) || loadedCache.has(idx) || inFlight.has(idx) || failedFrames.has(idx)) return;
        seen.add(idx);
        candidates.push(idx);
      };

      // 1. Strict priority: active frame + immediate forward & backward window
      consider(pivotIdx);
      for (let d = 1; d <= 28; d++) {
        consider(pivotIdx + d);
        if (d <= 12) consider(pivotIdx - d);
      }
      // 2. Progressive sequential fill outward from pivot so entire sequence is gap-free
      for (let d = 13; d < WALKTHROUGH_TOTAL_FRAMES; d++) {
        consider(pivotIdx + d);
        consider(pivotIdx - d);
        if (candidates.length >= limit * 2) break;
      }

      return candidates.slice(0, limit);
    };

    const pumpQueue = () => {
      if (destroyed || reducedMotion) return;
      const pivotIdx = Math.round(targetFrame);
      const slots = maxConcurrency - inFlight.size;
      if (slots <= 0) return;

      const batch = pickNextIndices(pivotIdx, slots);
      for (const idx of batch) {
        inFlight.add(idx);
        const img = new Image();
        img.decoding = 'async';

        const finalizeLoad = () => {
          inFlight.delete(idx);
          if (destroyed) return;
          loadedCache.set(idx, img);
          lastUsedAt.set(idx, ++accessTick);
          evictIfNeeded(Math.round(targetFrame));

          // Guard against outdated async completions overwriting a closer current frame
          const currentTarget = Math.min(
            WALKTHROUGH_TOTAL_FRAMES - 1,
            Math.max(0, Math.round(smoothedFrame)),
          );
          const distNew = Math.abs(idx - currentTarget);
          const distOld = lastDrawnIndex === -1 ? Infinity : Math.abs(lastDrawnIndex - currentTarget);
          if (distNew <= 3 && distNew <= distOld) {
            paintImage(img, idx);
          } else {
            canvas.dataset.loaded = String(loadedCache.size);
          }

          pumpQueue();
        };

        img.onload = () => {
          if (typeof img.decode === 'function') {
            img.decode().then(finalizeLoad).catch(finalizeLoad);
          } else {
            finalizeLoad();
          }
        };
        img.onerror = () => {
          inFlight.delete(idx);
          failedFrames.add(idx);
          if (!destroyed) pumpQueue();
        };
        img.src = WALKTHROUGH_FRAMES[idx];
      }
    };

    const scheduleAnim = () => {
      if (animRafId !== null || destroyed) return;
      animRafId = requestAnimationFrame(renderLoop);
    };

    const renderLoop = () => {
      animRafId = null;
      if (destroyed) return;

      const diff = targetFrame - smoothedFrame;
      if (Math.abs(diff) < 0.08) {
        smoothedFrame = targetFrame;
      } else {
        smoothedFrame += diff * 0.34;
      }

      const desiredIdx = Math.min(WALKTHROUGH_TOTAL_FRAMES - 1, Math.max(0, Math.round(smoothedFrame)));
      drawFrame(desiredIdx);

      if (Math.abs(targetFrame - smoothedFrame) >= 0.08) {
        scheduleAnim();
      }
    };

    const syncFromScroll = () => {
      if (destroyed) return;
      if (reducedMotion) {
        targetFrame = 0;
        smoothedFrame = 0;
        drawFrame(0);
        return;
      }

      const rect = stageEl.getBoundingClientRect();
      const span = Math.max(1, stageEl.offsetHeight - window.innerHeight);
      const raw = Math.min(1, Math.max(0, -rect.top / span));

      targetFrame = raw * (WALKTHROUGH_TOTAL_FRAMES - 1);

      const hasScrolled = raw > 0.008 || (window.scrollY || window.pageYOffset) > 16;
      const bucket = getStageBucket(raw);
      if (bucket !== lastStageBucket || hasScrolled !== lastScrolledFlag) {
        lastStageBucket = bucket;
        lastScrolledFlag = hasScrolled;
        scrollCallbackRef.current?.({
          progress: raw,
          stageBucket: bucket,
          hasScrolled,
        });
      }

      scheduleAnim();
      pumpQueue();
    };

    const scheduleResizeRedraw = () => {
      if (resizeRafId !== null || destroyed) return;
      resizeRafId = requestAnimationFrame(() => {
        resizeRafId = null;
        if (destroyed) return;
        resizeCanvas();
        drawFrame(Math.round(smoothedFrame), true);
        syncFromScroll();
      });
    };

    resizeCanvas();

    // Load Frame 1 immediately independently of scroll events
    inFlight.add(0);
    const frameZero = new Image();
    frameZero.decoding = 'async';
    const finalizeZero = () => {
      inFlight.delete(0);
      if (destroyed) return;
      loadedCache.set(0, frameZero);
      lastUsedAt.set(0, ++accessTick);
      resizeCanvas();
      paintImage(frameZero, 0);
      if (!reducedMotion) {
        pumpQueue();
        syncFromScroll();
      }
    };
    frameZero.onload = () => {
      if (typeof frameZero.decode === 'function') {
        frameZero.decode().then(finalizeZero).catch(finalizeZero);
      } else {
        finalizeZero();
      }
    };
    frameZero.onerror = () => {
      inFlight.delete(0);
      failedFrames.add(0);
      if (!reducedMotion) pumpQueue();
    };
    frameZero.src = WALKTHROUGH_FRAMES[0];

    window.addEventListener('scroll', syncFromScroll, { passive: true });
    window.addEventListener('resize', scheduleResizeRedraw, { passive: true });

    let resizeObs = null;
    if (typeof ResizeObserver !== 'undefined' && canvas.parentElement) {
      resizeObs = new ResizeObserver(scheduleResizeRedraw);
      resizeObs.observe(canvas.parentElement);
    }

    return () => {
      destroyed = true;
      if (animRafId !== null) cancelAnimationFrame(animRafId);
      if (resizeRafId !== null) cancelAnimationFrame(resizeRafId);
      window.removeEventListener('scroll', syncFromScroll);
      window.removeEventListener('resize', scheduleResizeRedraw);
      if (resizeObs) resizeObs.disconnect();
      for (const img of loadedCache.values()) {
        img.src = '';
      }
      loadedCache.clear();
      inFlight.clear();
    };
  }, [stageRef, reducedMotion]);

  return (
    <div className="cin-sticky-viewport">
      <img
        src={WALKTHROUGH_FRAMES[0]}
        alt="RRASE College of Engineering Hostel Entrance"
        className="cin-walkthrough-fallback"
      />
      <canvas ref={canvasRef} className="cin-walkthrough-canvas" aria-hidden="true" />
    </div>
  );
}
