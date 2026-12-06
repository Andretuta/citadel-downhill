// Endless phrases (GAME_DESIGN §2.8): seeded recipes over the module catalog (world/modules), and a
// phrase grammar that strings them into a flowing, speed-aware run. A phrase is one module or a
// short combination; it starts where the last one ended and returns the length it used.
import { type LevelCtx, rollerRhythm, pumpTrack, bermChain, tabletopJump, stepDownJump, citadelKicker, gapJump, gateSlalom, parapetGrindLine, adaptiveViaduct } from '../modules';

export type PhraseCtx = LevelCtx;
/** Lays a phrase starting at z0 (uphill end) and returns its length (m). */
export type Phrase = (p: LevelCtx, z0: number) => number;

/** Rhythm role of each phrase: the grammar alternates them so speed is built before it is spent. */
export type PhraseKind = 'flow' | 'tech' | 'air' | 'rest';

const r = (p: LevelCtx, a: number, b: number) => a + (b - a) * p.rnd();
const ri = (p: LevelCtx, a: number, b: number) => Math.floor(r(p, a, b + 1));

export const PHRASES: Record<string, Phrase> = {
  /**
   * Sweeping banked S-curves (radius 60 m and up): the line rides an 18-24 deg banked face, to rail
   * at speed or drift round.
   */
  berms(p, z0) {
    const s = bermChain(p, z0 - 8, { turns: ri(p, 2, 4), turnLen: r(p, 76, 90), amp: r(p, 7, 9), height: r(p, 3.8, 5.2), halfW: 15, bank: r(p, 18, 24) });
    return z0 - s.z1 + 8;
  },
  /** Pump rollers on the line, long and tall enough to double at speed. */
  rollers(p, z0) {
    const s = rollerRhythm(p, z0 - 10, { count: ri(p, 4, 6), wavelength: r(p, 18, 23), amp: r(p, 1.0, 1.5), halfW: 24 });
    return z0 - s.z1 + 10;
  },
  /** Banked berms that hand into a pump track: carve the speed in, pump it on. */
  carveAndPump(p, z0) {
    const a = bermChain(p, z0 - 6, { turns: 2, turnLen: r(p, 74, 84), amp: r(p, 7, 9), height: r(p, 3.8, 4.8), halfW: 14, bank: r(p, 18, 22) });
    const b = pumpTrack(p, a.z1 - 6, { count: ri(p, 4, 6), wavelength: r(p, 20, 24), amp: r(p, 0.4, 0.55), halfW: 20 });
    return z0 - b.z1 + 6;
  },
  /**
   * Tabletop (or, half the time, a double) onto a 27 deg landing, sized for the speed the run carries
   * into it (a rider tucking down the Endless grade arrives at ~30-37 m/s).
   */
  tabletop(p, z0) {
    const v = r(p, 31, 34);
    const s = tabletopJump(p, z0 - 12, { lip: r(p, 2.4, 3.0), ramp: r(p, 12, 14), speed: v, band: [v - 2.5, v + 2.5], halfW: 7, offset: r(p, -6, 6), double: p.rnd() < 0.5 ? r(p, 1.2, 1.9) : 0, maxDrop: 7 });
    return z0 - s.z1 + 16;
  },
  /** Step-down off a kicker onto a 27 deg landing that falls below the slope. */
  stepDown(p, z0) {
    const v = r(p, 31, 34);
    const s = stepDownJump(p, z0 - 12, { lip: r(p, 2.2, 2.8), ramp: r(p, 11, 13), speed: v, band: [v - 2.5, v + 2.5], halfW: 7, drop: r(p, 1.6, 2.8), maxDrop: 7 });
    return z0 - s.z1 + 14;
  },
  /**
   * Citadel Drop: the dressed-stone kicker straight down the fall line, two-plus seconds of air over
   * the meadow onto a sculpted 27 deg landing hill. The big air of the run.
   */
  citadelDrop(p, z0) {
    const v = r(p, 33, 36);
    const s = citadelKicker(p, z0 - 10, { band: [v - 2.5, v + 2.5], maxDrop: 9 });
    return z0 - s.z1 + 16;
  },
  /** A long pump track: low, even rollers to pump for speed. */
  pumpTrack(p, z0) {
    const s = pumpTrack(p, z0 - 8, { count: ri(p, 6, 9), wavelength: r(p, 20, 26), amp: r(p, 0.35, 0.55), halfW: 18 });
    return z0 - s.z1 + 8;
  },
  /** Kicker over a ravine: a plain bike gap (the updraft only carries the birds). */
  gapJump(p, z0) {
    const s = gapJump(p, z0 - 10, { lip: 3.4, ramp: 12, gap: r(p, 18, 26), depth: r(p, 7, 10), halfW: 8, points: 400 });
    return z0 - s.z1 + 10;
  },
  /** A run of aqueduct spans over a ravine, sometimes with a broken span to jump. */
  viaduct(p, z0) {
    const n = ri(p, 5, 7);
    const broken = p.difficulty > 0.4 && p.rnd() < 0.7;
    const s = adaptiveViaduct(p, z0 - 24, {
      spans: n, depth: r(p, 9, 13), halfW: 18, bankSoft: 16,
      gaps: broken ? [{ after: 2, len: r(p, 10, 16), name: 'Broken Span', points: 300, updraft: true }] : [],
    });
    return z0 - s.z1 + 50;
  },
  /** Gates set square to a weaving line. */
  slalom(p, z0) {
    const turns = ri(p, 3, 5);
    const turnLen = r(p, 60, 70);
    const w = bermChain(p, z0 - 10, { turns, turnLen, amp: r(p, 4.5, 5.5), height: 2.2, halfW: 15, bank: 15, name: 'Slalom Berms' });
    gateSlalom(p, z0 - 10, { count: turns - 1, spacing: turnLen, swing: 0, lead: turnLen, name: 'Slalom' });
    return z0 - w.z1 + 10;
  },
  /** A parapet grind with a roller set after it. */
  parapet(p, z0) {
    const a = parapetGrindLine(p, z0, { len: r(p, 28, 44), offset: r(p, 12, 20) });
    const b = rollerRhythm(p, a.z1 - 4, { count: 4, wavelength: 16, amp: 0.7, halfW: 30 });
    return z0 - b.z1 + 6;
  },
  /** Open meadow: let the view breathe (the cliff's wander opens vista bays on its own). */
  vista(p, z0) {
    void z0;
    return r(p, 70, 120);
  },
};

export const PHRASE_KIND: Record<string, PhraseKind> = {
  berms: 'flow', rollers: 'flow', carveAndPump: 'flow',
  slalom: 'tech', pumpTrack: 'tech', parapet: 'tech',
  tabletop: 'air', stepDown: 'air', citadelDrop: 'air', gapJump: 'air', viaduct: 'air',
  vista: 'rest',
};

/** Kept for callers that list the catalog. */
export const PHRASE_ORDER = Object.keys(PHRASES).filter((k) => k !== 'vista');

/**
 * The phrase grammar. A bar is flow -> tech|flow -> flow -> air, with a rest every few bars: air
 * is always entered with speed built by flow and left into flow or rest, never back-to-back.
 * Each kind draws from its own shuffled bag, so variety is even and nothing repeats twice running.
 */
export class PhraseComposer {
  private bags = new Map<PhraseKind, string[]>();
  private bar = 0;
  private slot = 0;
  private last = '';
  private readonly rnd: () => number;
  constructor(rnd: () => number) { this.rnd = rnd; }

  private draw(kind: PhraseKind): string {
    let bag = this.bags.get(kind);
    if (!bag || bag.length === 0) {
      bag = Object.keys(PHRASE_KIND).filter((k) => PHRASE_KIND[k] === kind);
      for (let i = bag.length - 1; i > 0; i--) { const j = Math.floor(this.rnd() * (i + 1)); [bag[i], bag[j]] = [bag[j], bag[i]]; }
      this.bags.set(kind, bag);
    }
    let pick = bag.pop()!;
    if (pick === this.last && bag.length) { const alt = bag.pop()!; bag.unshift(pick); pick = alt; }
    return pick;
  }

  next(): string {
    const bar: PhraseKind[] = ['flow', this.rnd() < 0.6 ? 'tech' : 'flow', 'flow', 'air'];
    if (this.slot >= bar.length) {
      this.slot = 0;
      this.bar++;
      if (this.bar % 3 === 0) { this.last = 'vista'; return 'vista'; }
    }
    const kind = bar[this.slot++];
    const p = this.draw(kind);
    this.last = p;
    return p;
  }
}
