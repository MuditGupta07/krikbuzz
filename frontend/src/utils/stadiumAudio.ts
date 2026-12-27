/**
 * Zero-asset Web Audio API stadium sound synthesizer.
 * Synthesizes subtle cues for 4 (boundary), 6 (maximum), and W (wicket).
 */

let audioCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctor =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext })
      .webkitAudioContext;
  if (!Ctor) return null;
  if (!audioCtx) {
    audioCtx = new Ctor();
  }
  if (audioCtx.state === "suspended") {
    void audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

function playTone(
  ctx: AudioContext,
  freq: number,
  startOffset: number,
  duration: number,
  type: OscillatorType,
  peakGain: number
): void {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, ctx.currentTime + startOffset);

  gain.gain.setValueAtTime(0.0001, ctx.currentTime + startOffset);
  gain.gain.exponentialRampToValueAtTime(
    peakGain,
    ctx.currentTime + startOffset + 0.02
  );
  gain.gain.exponentialRampToValueAtTime(
    0.0001,
    ctx.currentTime + startOffset + duration
  );

  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start(ctx.currentTime + startOffset);
  osc.stop(ctx.currentTime + startOffset + duration + 0.02);
}

/** Energetic rising chime for a FOUR (boundary). */
export function playBoundarySfx(): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    playTone(ctx, 523.25, 0.0, 0.16, "triangle", 0.11); // C5
    playTone(ctx, 659.25, 0.09, 0.22, "triangle", 0.12); // E5
    playTone(ctx, 783.99, 0.18, 0.28, "sine", 0.11); // G5
  } catch {
    // Ignore audio errors
  }
}

/** Double-chord stadium fanfare for a SIX (maximum). */
export function playMaximumSfx(): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    // First bright chord (C5 + E5 + G5)
    playTone(ctx, 523.25, 0.0, 0.22, "triangle", 0.09);
    playTone(ctx, 659.25, 0.0, 0.22, "triangle", 0.09);
    playTone(ctx, 783.99, 0.0, 0.22, "sine", 0.09);
    // Second triumphant chord (D5 + G5 + B5 + C6)
    playTone(ctx, 587.33, 0.17, 0.36, "triangle", 0.1);
    playTone(ctx, 783.99, 0.17, 0.36, "triangle", 0.1);
    playTone(ctx, 1046.5, 0.19, 0.42, "sine", 0.11);
  } catch {
    // Ignore audio errors
  }
}

/** Dramatic low-pitch stadium horn / buzz for a WICKET. */
export function playWicketSfx(): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sawtooth";
    osc.frequency.setValueAtTime(165, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(88, ctx.currentTime + 0.42);

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(480, ctx.currentTime);

    gain.gain.setValueAtTime(0.0001, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.14, ctx.currentTime + 0.03);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.48);

    osc.connect(filter);
    filter.connect(gain);
    gain.connect(ctx.destination);
    osc.start(ctx.currentTime);
    osc.stop(ctx.currentTime + 0.5);
  } catch {
    // Ignore audio errors
  }
}

export function playBallEventSfx(ball: {
  is_wicket: boolean;
  runs_off_bat: number;
}): void {
  if (ball.is_wicket) {
    playWicketSfx();
  } else if (ball.runs_off_bat === 6) {
    playMaximumSfx();
  } else if (ball.runs_off_bat === 4) {
    playBoundarySfx();
  }
}
