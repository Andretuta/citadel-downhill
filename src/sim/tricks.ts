// Tricks and the manual (GAME_DESIGN §2.3 "Tricks", "Manual").
// Two channels run side by side in the air, so moves combine instead of queueing:
//  - rotations (F + a direction): spins and flips that are flown, with a spin-up, a rate and an
//    in-air correction that squares the last of the turn up; each press commits one whole turn and
//    holding on rolls into the next (360 -> 720 -> 1080, backflip -> double);
//  - the trick in hand (E + a direction: shove-it, kickflip, method, shifty; the sim still calls them by the bike's fork / frame / roll channels) or the Banner (F alone).
// Nothing is banked until the wheels are down.
import { TRICK, SCORE, FLOW } from '../config/tuning';
import type { EventBus } from '../core/events';
import type { InputFrame, RiderState, TrickName, TrickState } from './RiderState';
import { addFlow, lineAction, lineTick } from './flow';

const TAU = Math.PI * 2;

const BASE: Record<TrickName, number> = {
  'Shove-it': SCORE.barspin, Kickflip: SCORE.tailwhip, Method: SCORE.tabletop, Shifty: SCORE.xup,
  '360': SCORE.spin360, '720': SCORE.spin720, '1080': SCORE.spin1080,
  Backflip: SCORE.backflip, Frontflip: SCORE.frontflip,
  'Double Backflip': SCORE.doubleFlip, 'Double Frontflip': SCORE.doubleFlip * 1.15,
  Banner: SCORE.banner, Manual: 0,
};

/** Fraction of a turn's nominal seconds spent at full rate (the rest is spin-up and squaring up). */
const CRUISE = 0.74;
const SPIN_RATE = TAU / (TRICK.spin * CRUISE);
const BACK_RATE = TAU / (TRICK.backflip * CRUISE);
const FRONT_RATE = TAU / (TRICK.frontflip * CRUISE);

const lrOf = (inp: InputFrame) => (Math.abs(inp.steer) > 0.4 ? Math.sign(inp.steer) : 0);
/** +1 leaning back (nose up), -1 forward. */
const udOf = (inp: InputFrame) => (Math.abs(inp.pitch) > 0.4 ? Math.sign(inp.pitch) : 0);

function start(s: RiderState, name: TrickName, dur: number, dir: number) {
  const k = s.trick;
  k.name = name; k.t = 0; k.dur = dur; k.dir = dir;
}

/** A rotation axis can take another turn: at rest, or close enough to the end of the one in hand. */
const free = (angle: number, goal: number) => Math.abs(goal - angle) < TRICK.rotChain;

/** Air and rail: read the buttons. Presses are buffered so one that lands mid-trick is not lost. */
export function trickInput(s: RiderState, inp: InputFrame) {
  const k = s.trick;
  if (inp.trickPressed) { k.queued = 1; k.queuedT = TRICK.buffer; }
  else if (inp.stylePressed) { k.queued = 2; k.queuedT = TRICK.buffer; }
  if (!k.queued) return;
  const lr = lrOf(inp), ud = udOf(inp);
  if (k.queued === 2) {
    // F + a direction flies a rotation (air only); F alone unfurls the Banner. The press stays live
    // for its buffer, so F then a direction a moment later is still the rotation.
    let rotated = false;
    if (s.mode === 'air' && !s.gliding) {
      if (lr && free(k.yaw, k.yawGoal)) { k.yawGoal -= lr * TAU; rotated = true; } // + yaw turns left
      if (ud && free(k.pitch, k.pitchGoal)) { k.pitchGoal += ud * TAU; rotated = true; }
    }
    if (rotated) {
      k.queued = 0;
      if (k.name === 'Banner') { k.name = null; k.arms = 0; }
    } else if (!lr && !ud && !k.name && k.yaw === k.yawGoal && k.pitch === k.pitchGoal) {
      start(s, 'Banner', 0, 1);
    }
    return;
  }
  // E: the trick in hand
  if (k.name && k.name !== 'Banner') return;
  if (k.name === 'Banner') k.name = null;
  k.queued = 0;
  if (lr) start(s, 'Shove-it', TRICK.barspin, lr);
  else if (ud < 0) start(s, 'Kickflip', TRICK.tailwhip, 1);
  else if (ud > 0) start(s, 'Method', 0, 1);
  else start(s, 'Shifty', 0, 1);
}

function award(s: RiderState, name: TrickName, value: number) {
  s.trick.pending.push({ name, score: value });
}

/**
 * Fly one rotation axis toward the turn it is committed to: spin up at TRICK.rotAccel, hold `rate`,
 * and ease the last of it in (the in-air correction). `held` (-1, 0, +1 in the axis's own sense)
 * is the direction still asked for: held through the end of a turn it commits the next.
 */
function rotate(angle: number, vel: number, goal: number, rate: number, held: number, dt: number): [number, number, number] {
  let rem = goal - angle;
  if (rem === 0 && vel === 0) return [angle, vel, goal];
  const dir = Math.sign(rem) || Math.sign(vel);
  if (held === dir && Math.abs(rem) < TRICK.rotChain) { goal += dir * TAU; rem = goal - angle; }
  const want = dir * Math.min(rate, Math.max(1.5, Math.abs(rem) * TRICK.rotEase));
  const dv = want - vel, lim = TRICK.rotAccel * dt;
  vel += dv > lim ? lim : dv < -lim ? -lim : dv;
  angle += vel * dt;
  if ((goal - angle) * dir <= 0.002) return [goal, 0, goal];
  return [angle, vel, goal];
}

/** Advance the rotations, the trick in hand and the rig's body english. */
export function updateTrick(s: RiderState, inp: InputFrame, dt: number, ev: EventBus) {
  const k = s.trick;
  void ev;
  if (k.queuedT > 0) { k.queuedT -= dt; if (k.queuedT <= 0) { k.queuedT = 0; k.queued = 0; } }
  const ease = (x: number) => x * x * (3 - 2 * x);

  // rotations
  const air = s.mode === 'air';
  const style = air && inp.style;
  const spinning = k.yaw !== k.yawGoal, flipping = k.pitch !== k.pitchGoal;
  if (spinning || k.yawV !== 0) [k.yaw, k.yawV, k.yawGoal] = rotate(k.yaw, k.yawV, k.yawGoal, SPIN_RATE, style ? -lrOf(inp) : 0, dt);
  if (flipping || k.pitchV !== 0) {
    const rate = k.pitchGoal >= k.pitch ? BACK_RATE : FRONT_RATE;
    [k.pitch, k.pitchV, k.pitchGoal] = rotate(k.pitch, k.pitchV, k.pitchGoal, rate, style ? udOf(inp) : 0, dt);
  }

  // the trick in hand
  let hands = 0, feet = 0;
  if (!k.name) {
    k.roll *= Math.exp(-dt * 10); k.fork *= Math.exp(-dt * 14); k.frame *= Math.exp(-dt * 18); k.arms *= Math.exp(-dt * 8);
  } else {
    k.t += dt;
    const p = k.dur > 0 ? Math.min(1, k.t / k.dur) : 1;
    switch (k.name) {
      case 'Shove-it': k.fork = ease(p) * TAU * k.dir; hands = p > 0.05 && p < 0.86 ? 1 : 0; break;
      case 'Kickflip': k.frame = ease(p) * TAU; feet = p > 0.03 && p < 0.88 ? 1 : 0; break;
      case 'Method': k.roll += ((inp.trick ? 1.3 : 0) - k.roll) * Math.min(1, dt * 11); break;
      case 'Shifty': k.fork += ((inp.trick ? TRICK.xup : 0) - k.fork) * Math.min(1, dt * 13); break;
      case 'Banner': k.arms += ((inp.style ? 1 : 0) - k.arms) * Math.min(1, dt * 8); break;
    }
    const hold = k.dur === 0;
    if (!hold && p >= 1) finish(s);
    else if (hold) {
      const held = k.name === 'Banner' ? inp.style : inp.trick;
      if (!held && k.t > 0.12) finish(s);
    }
  }
  // body english: hands leave the bars as they spin, feet leave the pedals as the frame whips, and
  // the rider curls in to turn a flip faster
  const curl = flipping ? 1 : spinning ? 0.45 : k.name === 'Method' ? 0.35 : 0;
  k.hands += (hands - k.hands) * Math.min(1, dt * 26);
  k.feet += (feet - k.feet) * Math.min(1, dt * 22);
  k.curl += (curl - k.curl) * Math.min(1, dt * 12);
}

function finish(s: RiderState) {
  const k = s.trick;
  const name = k.name!;
  let value = BASE[name];
  if (name === 'Method') value += SCORE.tabletopPerS * k.t;
  if (name === 'Banner') value += SCORE.bannerPerS * k.t;
  award(s, name, value);
  k.name = null;
  k.frame = 0;
  if (name === 'Shove-it') k.fork = 0;
}

/** Drop everything in hand without banking it (bail, respawn). */
export function resetTricks(k: TrickState) {
  k.name = null;
  k.pending.length = 0;
  k.yaw = k.yawV = k.yawGoal = 0;
  k.pitch = k.pitchV = k.pitchGoal = 0;
  k.fork = k.frame = k.roll = k.arms = 0;
  k.hands = k.feet = k.curl = 0;
  k.queued = 0; k.queuedT = 0;
}

/**
 * Touchdown (or a latch onto a rail or the wall). A rotation within TRICK.snapAngle of square is
 * landed and its whole turns banked; past TRICK.crashAngle the bike comes down sideways or on its
 * back; between the two it is Sketchy and everything in the air is lost. A timed trick still
 * turning counts the same way.
 */
export function landTricks(s: RiderState, ev: EventBus): 'ok' | 'sketchy' | 'crash' {
  const k = s.trick;
  let result: 'ok' | 'sketchy' | 'crash' = 'ok';
  const off = (a: number) => Math.abs(a - Math.round(a / TAU) * TAU);
  const worst = Math.max(off(k.yaw), off(k.pitch));
  if (worst > TRICK.crashAngle) result = 'crash';
  else if (worst > TRICK.snapAngle) result = 'sketchy';
  if (k.name) {
    const hold = k.dur === 0;
    const remaining = hold ? 0 : k.dur - k.t;
    const rotLeft = remaining > 0 ? (remaining / k.dur) * TAU : 0;
    if (hold || remaining <= TRICK.completeWindow || rotLeft <= TRICK.snapAngle) finish(s);
    else { k.name = null; if (result === 'ok') result = 'sketchy'; }
  }
  if (result === 'ok') {
    const spins = Math.abs(Math.round(k.yaw / TAU)), flips = Math.round(k.pitch / TAU);
    if (flips) {
      const two = Math.abs(flips) >= 2;
      const name: TrickName = flips > 0 ? (two ? 'Double Backflip' : 'Backflip') : two ? 'Double Frontflip' : 'Frontflip';
      award(s, name, BASE[name] * (two ? Math.abs(flips) - 1 : 1));
    }
    if (spins) {
      const name: TrickName = spins >= 3 ? '1080' : spins === 2 ? '720' : '360';
      award(s, name, BASE[name] * (spins > 3 ? spins / 3 : 1));
    }
    for (const p of k.pending) {
      lineAction(s, 'trick:' + p.name, p.score, ev, false);
      addFlow(s, Math.min(FLOW.gain.trickMax, FLOW.gain.trickMin + p.score / 120), ev);
      ev.emit({ type: 'trick', name: p.name, score: p.score });
      k.done.push(p.name);
      if (k.done.length > 64) k.done.shift();
    }
  }
  k.pending.length = 0;
  k.yaw = k.yawV = k.yawGoal = 0;
  k.pitch = k.pitchV = k.pitchGoal = 0;
  k.frame = 0; k.fork = 0; k.roll = 0;
  return result;
}

/** Ground: manual while E held above 6 m/s. Returns true while manualling. */
export function updateManual(s: RiderState, inp: InputFrame, dt: number, pitchChange: number, ev: EventBus): boolean {
  if (inp.trick && s.speed > TRICK.manualMinSpeed) {
    if (Math.abs(pitchChange) > TRICK.manualLoopPitch) {
      s.manual = false;
      addFlow(s, FLOW.sketchy, ev);
      ev.emit({ type: 'land', grade: 'sketchy', impact: 0, stomp: false });
      return false;
    }
    if (!s.manual) ev.emit({ type: 'callout', text: 'MANUAL' });
    s.manual = true;
    lineTick(s, 'manual', SCORE.manualPerS, dt);
    return true;
  }
  s.manual = false;
  return false;
}
