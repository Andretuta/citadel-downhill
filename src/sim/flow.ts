// Flow meter and line scoring (GAME_DESIGN §2.5).
import { FLOW, SCORE } from '../config/tuning';
import type { EventBus } from '../core/events';
import type { RiderState } from './RiderState';

export function tierOf(flow: number) {
  let t = 0;
  for (const th of FLOW.tiers) if (flow >= th) t++;
  return flow >= 99.5 ? 4 : t;
}

export function addFlow(s: RiderState, amount: number, ev: EventBus) {
  const before = s.tier;
  s.flow = Math.max(0, Math.min(100, s.flow + amount));
  s.tier = tierOf(s.flow);
  if (s.tier > before) ev.emit({ type: 'tierUp', tier: s.tier });
  else if (s.tier < before) ev.emit({ type: 'tierDown', tier: s.tier });
  if (amount > 0 && s.stillness > 0) {
    s.stillness = 0;
    ev.emit({ type: 'stillness', on: false });
  }
}

/** Instant action: adds value to the open line (opening it if needed). */
export function lineAction(s: RiderState, kind: string, value: number, ev: EventBus, repeatable = true) {
  const L = s.line;
  if (!L.open) {
    L.open = true; L.sum = 0; L.kinds.clear(); L.repeats.clear(); L.mult = 1;
  }
  let v = value;
  if (!repeatable) {
    const n = L.repeats.get(kind) ?? 0;
    v *= Math.pow(0.7, n);
    L.repeats.set(kind, n + 1);
  }
  L.sum += v;
  L.kinds.add(kind);
  L.mult = Math.min(SCORE.multCap, 1 + SCORE.multPerKind * L.kinds.size);
  L.idle = 0;
  L.total = Math.round(L.sum * L.mult + s.tier);
}

/** Continuous action (per-second value) this tick. */
export function lineTick(s: RiderState, kind: string, perS: number, dt: number) {
  const L = s.line;
  if (!L.open) {
    L.open = true; L.sum = 0; L.kinds.clear(); L.repeats.clear(); L.mult = 1;
  }
  L.sum += perS * dt;
  if (!L.kinds.has(kind)) {
    L.kinds.add(kind);
    L.mult = Math.min(SCORE.multCap, 1 + SCORE.multPerKind * L.kinds.size);
  }
  L.idle = 0;
  L.total = Math.round(L.sum * L.mult + s.tier);
}

export function bankLine(s: RiderState, ev: EventBus) {
  const L = s.line;
  if (!L.open) return;
  const total = Math.round(L.sum * L.mult + s.tier);
  s.score += total;
  L.open = false;
  L.total = total;
  ev.emit({ type: 'lineBank', score: total });
}

export function loseLine(s: RiderState, ev: EventBus) {
  if (!s.line.open) return;
  s.line.open = false;
  s.line.sum = 0;
  s.line.total = 0;
  ev.emit({ type: 'lineLost' });
}

/** Called every tick: idle grounded riding closes the line after 1.4 s. */
export function updateLine(s: RiderState, dt: number, plain: boolean, ev: EventBus) {
  if (!s.line.open) return;
  if (plain) {
    s.line.idle += dt;
    if (s.line.idle > SCORE.lineGap) bankLine(s, ev);
  } else s.line.idle = 0;
}
