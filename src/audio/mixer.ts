// Small Web Audio helpers for playing recorded samples. Nothing in this folder makes a sound
// of its own: every voice is an AudioBufferSourceNode playing a decoded recording from
// public/assets/audio/. When a recording is missing, the voice stays silent.

/** Click-free move of a parameter toward `v` (exponential approach, time constant `tau` seconds). */
export function glide(p: AudioParam, v: number, now: number, tau: number) {
  p.cancelScheduledValues(now);
  p.setTargetAtTime(v, now, Math.max(0.001, tau));
}

const clamp = (v: number, lo: number, hi: number) => (v < lo ? lo : v > hi ? hi : v);

/**
 * One looping recording with its own gain, rate and (optional) lowpass. The source runs for the
 * life of the context; "off" is just gain 0, so starting and stopping never clicks. The file
 * itself is already a seamless loop (crossfaded at the seam when it was prepared).
 */
export class LoopVoice {
  readonly gain: GainNode;
  readonly filter: BiquadFilterNode | null;
  private src: AudioBufferSourceNode | null = null;
  private lastGain = -1;
  private lastRate = -1;
  private lastCut = -1;

  constructor(private ctx: BaseAudioContext, dest: AudioNode, opts: { lowpass?: number; highpass?: number } = {}) {
    this.gain = ctx.createGain();
    this.gain.gain.value = 0;
    if (opts.lowpass || opts.highpass) {
      const f = (this.filter = ctx.createBiquadFilter());
      f.type = opts.lowpass ? 'lowpass' : 'highpass';
      f.frequency.value = opts.lowpass ?? opts.highpass!;
      f.Q.value = 0.5;
      f.connect(this.gain);
    } else this.filter = null;
    this.gain.connect(dest);
  }

  get playing() { return this.src !== null; }

  /** Attach a decoded loop. Starts at a random point so two runs never sound identical. */
  setBuffer(buf: AudioBuffer | null) {
    if (!buf || this.src) return;
    const s = (this.src = this.ctx.createBufferSource());
    s.buffer = buf;
    s.loop = true;
    s.connect(this.filter ?? this.gain);
    s.start(0, Math.random() * buf.duration);
  }

  /**
   * Steer the voice. Small changes are skipped so a per-frame call doesn't flood the
   * automation timeline. `tau` is the approach time constant in seconds.
   */
  set(gain: number, rate: number, now: number, tau = 0.08, cutoff?: number) {
    if (!this.src) return;
    gain = Math.max(0, gain);
    if (Math.abs(gain - this.lastGain) > 0.002 || (gain === 0 && this.lastGain !== 0)) {
      glide(this.gain.gain, gain, now, tau);
      this.lastGain = gain;
    }
    rate = clamp(rate, 0.25, 4);
    if (Math.abs(rate - this.lastRate) > 0.004) {
      glide(this.src.playbackRate, rate, now, Math.max(tau, 0.05));
      this.lastRate = rate;
    }
    if (cutoff !== undefined && this.filter && Math.abs(cutoff - this.lastCut) > this.lastCut * 0.01) {
      glide(this.filter.frequency, clamp(cutoff, 40, 18000), now, Math.max(tau, 0.06));
      this.lastCut = cutoff;
    }
  }

  /** Instant cut (the air hush: tyre noise must vanish within ~30 ms of take-off). */
  cut(now: number, tau = 0.01) {
    if (!this.src) return;
    glide(this.gain.gain, 0, now, tau);
    this.lastGain = 0;
  }
}

export interface ShotOpts {
  gain?: number;
  rate?: number;
  pan?: number;
  delay?: number;
  /** Lowpass cutoff in Hz (darker, more distant). */
  lowpass?: number;
  /** Fade the tail out after this many seconds (for long recordings like bells). */
  maxDur?: number;
}

/** Fire-and-forget playback of a recorded one-shot. */
export function playShot(ctx: BaseAudioContext, dest: AudioNode, buf: AudioBuffer, o: ShotOpts = {}) {
  const t = ctx.currentTime + (o.delay ?? 0);
  const s = ctx.createBufferSource();
  s.buffer = buf;
  s.playbackRate.value = clamp(o.rate ?? 1, 0.25, 4);
  const g = ctx.createGain();
  g.gain.value = o.gain ?? 1;
  let node: AudioNode = s;
  if (o.lowpass) {
    const f = ctx.createBiquadFilter();
    f.type = 'lowpass';
    f.frequency.value = o.lowpass;
    node.connect(f);
    node = f;
  }
  node.connect(g);
  let out: AudioNode = g;
  if (o.pan && 'createStereoPanner' in ctx) {
    const p = ctx.createStereoPanner();
    p.pan.value = clamp(o.pan, -1, 1);
    g.connect(p);
    out = p;
  }
  out.connect(dest);
  s.start(t);
  if (o.maxDur && o.maxDur < buf.duration / s.playbackRate.value) {
    g.gain.setValueAtTime(o.gain ?? 1, t + o.maxDur * 0.6);
    g.gain.setTargetAtTime(0, t + o.maxDur * 0.6, o.maxDur * 0.12);
    s.stop(t + o.maxDur + 0.05);
  }
  s.onended = () => { s.disconnect(); out.disconnect(); };
}
