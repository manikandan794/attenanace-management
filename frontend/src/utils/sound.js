let audioCtx = null;

function getContext() {
  if (!audioCtx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    audioCtx = new Ctx();
  }
  return audioCtx;
}

function beep(frequency, duration, type = 'sine', volume = 0.15) {
  try {
    const ctx = getContext();
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = type;
    oscillator.frequency.value = frequency;
    gain.gain.value = volume;
    oscillator.connect(gain);
    gain.connect(ctx.destination);
    oscillator.start();
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration);
    oscillator.stop(ctx.currentTime + duration);
  } catch {
    // Audio not available (e.g. autoplay policy) - fail silently, never block the UI.
  }
}

// A newly recorded attendance/mess success - one clean rising tone.
export function playSuccess() {
  beep(880, 0.18, 'sine');
}

// Already-present / already-used - a distinct, lower double-beep so it's
// never confused with success.
export function playAlreadyDone() {
  beep(392, 0.12, 'square');
  setTimeout(() => beep(392, 0.12, 'square'), 160);
}

// Unknown/ambiguous/rejected face - a short low buzz.
export function playRejected() {
  beep(220, 0.25, 'sawtooth', 0.1);
}
