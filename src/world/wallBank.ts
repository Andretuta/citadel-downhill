// The sediment banked against the rampart's foot, as real ground.
//
// The kit authors a soil mantle round every bay and turret drum (its Fortress_Moss primitive), but
// that mantle sits on the piece's own base line, while the meadow beside the wall lies 1.3-1.8 m
// below it: drawn on its own it stood off the meadow as a turf shelf with nothing under its toe, and
// it had no collision (the bike rode through it). Here the same settled ramp (crest height and run
// per bay and per drum, `bankSettled`) is rasterised into the height array instead, run out until
// it meets the meadow tangentially. The sim rides it, the meadow grows on it, and the renderer no
// longer draws the mantle (render/objects/Fortress).
import { WALL_MOSS } from '../config/fortressLook';
import { type AssetId, type Placement, WALL_X } from './types';
import { type Stamp, applyStamps } from './stamps';

export interface BankSpec { kind: 'bay' | 'turret'; variant: number; large?: boolean }
export const BANK_SPECS: Partial<Record<AssetId, BankSpec>> = {
  wall: { kind: 'bay', variant: 0 }, wallB: { kind: 'bay', variant: 1 }, wallC: { kind: 'bay', variant: 2 },
  turretL: { kind: 'turret', variant: 0, large: true }, turretLB: { kind: 'turret', variant: 1, large: true },
  turretS: { kind: 'turret', variant: 0, large: false },
};
/** wallC's blind culvert (piece frame: metres along the bay, spring height, radius). */
export const DRAIN = { along: 12.4, spring: 3.13, r: 1.53 };
/** Turret drums (piece frame, m): crown radius, corbel spring, soffit, foot radius at the meadow, neck. */
export const TURRET = {
  large: { R: 5.55, spring: 13.62, soffit: 15.95, base: 4.47, neck: 4.03 },
  small: { R: 2.4, spring: 11.53, soffit: 12.6, base: 2.0, neck: 1.84 },
};
/** Where the bank's crest meets a curtain bay (piece-frame x): the line its run is measured from. */
export const BAY_CREST_X = 0.87;

export interface BankProfile { h: number; w: number }

export const bankArgs = (spec: BankSpec, s: number) => {
  const radius = spec.kind === 'turret' ? (spec.large ? TURRET.large.base : TURRET.small.base) : 0;
  const a = radius ? s : (Math.PI * 2 * s) / 24;
  return { radius, a, blend: radius ? 1 : Math.sin(a * 0.5) ** 2, ph: 1.73 * spec.variant };
};

/** The settled bank at `s` (metres along a bay, or the angle round a drum): crest height and run (piece frame, m). */
export function bankSettled(spec: BankSpec, s: number): BankProfile {
  const { radius, a, blend, ph } = bankArgs(spec, s);
  const B = WALL_MOSS.bank;
  const swell = 0.62 * Math.sin(2 * a + ph) + 0.38 * Math.cos(3 * a - 1.1 * ph);
  let h = B.crest + blend * ((spec.variant === 1 ? B.lift : 0) + B.wander * swell);
  if (spec.variant === 2 && !radius) h = Math.max(1.32, h - 0.7 * Math.exp(-(((s - DRAIN.along) / 2.4) ** 2)));
  const w = B.run * (1 + blend * (0.3 * Math.sin(2 * a + ph + 1.1) + 0.16 * Math.sin(5 * a + 2 * ph))) * (radius ? B.drumRun : 1);
  return { h, w };
}

/**
 * Ground under the bank of one placed piece at world (x, z), given the meadow height `h` there:
 * from the crest at the stone (the piece's base line + the settled crest) down to the meadow,
 * concave and meeting it with no step. The run keeps the authored bank's mean grade however far
 * the meadow at the bank's own toe (`meadow`, the ground a few metres out from the stone) lies
 * below the base line, and a little gentler, so the bank is always rideable turf. Sized from the toe,
 * not from the ground under (x, z): beside a landing dug 10 m into the meadow the bank must not try
 * to fill the dig. Returns `h` wherever the piece has no bank, or the meadow already stands above it.
 */
export function bankGround(p: Placement, spec: BankSpec, x: number, z: number, h: number, meadow: (x: number, z: number) => number): number {
  const co = Math.cos(p.rotY), si = Math.sin(p.rotY);
  const dx = x - p.x, dz = z - p.z;
  // world offset into the piece frame (inverse of placementMatrix's rotation, then scale)
  const lx = (co * dx - si * dz) / p.sx, lz = (si * dx + co * dz) / p.sz;
  let s: number, d: number, toeX: number, toeZ: number;
  const scale = Math.max(p.sx, p.sz);
  if (spec.kind === 'bay') {
    s = -lz;
    if (s < 0 || s > 24) return h;
    d = (BAY_CREST_X - lx) * p.sx;
  } else {
    const T = spec.large ? TURRET.large : TURRET.small;
    s = Math.atan2(-lz, lx);
    d = (Math.hypot(lx, lz) - T.base) * scale;
  }
  const N = bankSettled(spec, s);
  // the piece's base line under this point (placementMatrix shears y by -shear * local z)
  const top = p.y + N.h * p.sy - p.shear * lz * p.sz;
  if (top <= h) return h;
  // the meadow where the authored bank would end (N.w out from the stone, along this point's ray)
  const ext = Math.max(d, 1e-3), toe = N.w * scale;
  if (spec.kind === 'bay') { toeX = x + (d - toe) * co; toeZ = z - (d - toe) * si; } else {
    const cx = p.x, cz = p.z, r = Math.hypot(x - cx, z - cz) || 1e-3;
    toeX = cx + ((x - cx) / r) * (r - ext + toe); toeZ = cz + ((z - cz) / r) * (r - ext + toe);
  }
  const rise = top - meadow(toeX, toeZ);
  if (rise <= 0) return h;
  const run = N.w * scale * Math.max(1, (WALL_MOSS.bank.meadowRun * rise) / (N.h * p.sy));
  const u = Math.max(0, d) / run;
  if (u >= 1) return h;
  return h + (top - h) * (1 - u) ** WALL_MOSS.bank.curve;
}

/**
 * Height-array stamps for the banks of a span's rampart pieces (bays, large and watch turrets).
 * `base` and `prior` are the ground the banks are laid on: the profile and the stamps already down
 * (a snapshot, so a bank never reads itself).
 */
export function bankStamps(pieces: readonly Placement[], base: (x: number, z: number) => number, prior: readonly Stamp[], wallX?: (z: number) => number): Stamp[] {
  const before = prior.slice();
  const meadow = (x: number, z: number) => applyStamps(before, x, z, base(x, z), wallX);
  const out: Stamp[] = [];
  for (const p of pieces) {
    const spec = BANK_SPECS[p.asset];
    if (!spec) continue;
    // the 90-deg return bay at a wall head runs back into the embankment: its foot is the hill itself
    if (spec.kind === 'bay' && Math.abs(p.rotY) > 1.2) continue;
    const reach = 16;
    let x0: number, x1: number, z0: number, z1: number;
    if (spec.kind === 'bay') {
      const len = 24 * p.sz;
      const co = Math.cos(p.rotY), si = Math.sin(p.rotY);
      const ex = p.x - len * si, ez = p.z - len * co;
      const minX = Math.min(p.x, ex), maxX = Math.max(p.x, ex);
      const minZ = Math.min(p.z, ez), maxZ = Math.max(p.z, ez);
      x0 = minX - reach - 6;
      x1 = maxX + 1.01 + Math.abs(si) * reach;
      z0 = maxZ + 1 + Math.abs(si) * reach;
      z1 = minZ - 1 - Math.abs(si) * reach;
    } else {
      x0 = p.x - reach - 6;
      x1 = p.x + reach;
      z0 = p.z + reach;
      z1 = p.z - reach;
    }
    out.push({
      x0, x1, z0, z1,
      fn: (x, z, h) => {
        const wx = wallX ? wallX(z) : WALL_X;
        if (x > wx + (spec.kind === 'bay' ? 1.01 : 0.5)) return h;
        return Math.max(h, bankGround(p, spec, x, z, h, meadow));
      },
      protect: 'foot',
      tag: `bank:${p.asset}`,
    });
  }
  return out;
}
