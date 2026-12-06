// Course data shared by the Descent and the Endless generator (GAME_DESIGN §2.6).
// Pure data; no three imports.

export type AssetId =
  | 'wall'
  | 'wallB'
  | 'wallC'
  | 'turretL'
  | 'turretLB'
  | 'turretS'
  | 'cliff'
  | 'cliffA'
  | 'cliffB'
  | 'cliffButtress'
  | 'aqueduct'
  | 'gate'
  | 'ramp'
  | 'parapet';

/** What stands in for an upgrade variant whose GLB is not on disk (resolved at render time). */
export const ASSET_FALLBACK: Partial<Record<AssetId, AssetId>> = {
  wallB: 'wall', wallC: 'wall', turretLB: 'turretL', cliffB: 'cliffA', cliffButtress: 'cliffA', cliffA: 'cliff',
};

/** Nominal envelopes of the cliff pieces (depth x, crown y, skirt below origin, width z). */
export const CLIFF_KIT: Partial<Record<AssetId, { depth: number; height: number; skirt: number; width: number }>> = {
  cliff: { depth: 60, height: 240, skirt: 0, width: 80 },
  cliffA: { depth: 75, height: 260, skirt: 15, width: 90 },
  cliffB: { depth: 85, height: 280, skirt: 15, width: 100 },
  cliffButtress: { depth: 45, height: 160, skirt: 15, width: 55 },
};

export interface Placement {
  asset: AssetId;
  x: number;
  y: number;
  z: number;
  rotY: number;
  sx: number;
  sy: number;
  sz: number;
  /** Vertical shear: dy per metre of local -Z (follows the slope along the wall). */
  shear: number;
  castShadow: boolean;
  /** Zone 5 alabaster re-shade of kit pieces. */
  alabaster: boolean;
}

export interface Rail {
  id: number;
  name: string;
  /** xyz triplets. */
  pts: Float32Array;
  /** Cumulative length at each point. */
  cum: Float32Array;
  length: number;
  merlon: boolean;
  /** Bounding box for quick rejection. */
  minX: number; maxX: number; minZ: number; maxZ: number; maxY: number;
}

export interface Deck {
  kind: 'box' | 'ramp';
  x: number;
  z: number;
  rotY: number;
  cos: number;
  sin: number;
  halfW: number;
  /** box: half length; ramp: length along local -Z from pivot. */
  len: number;
  y0: number;
  /** box: dy per metre of local -Z. ramp: lip height. */
  slope: number;
  rampH: number;
  rampExp: number;
  /** Ramp: length of the graded run-in apron uphill of the toe (m), kept short-cropped and clear. */
  apron?: number;
  name: string;
}

export interface Collider {
  kind: 'cyl' | 'box';
  x: number;
  z: number;
  r: number;
  halfX: number;
  halfZ: number;
  cos: number;
  sin: number;
  y0: number;
  y1: number;
  thread: boolean;
  name: string;
}

export interface Gate {
  x: number; y: number; z: number;
  halfW: number;
  index: number;
  chain: number;
  finish: boolean;
  name: string;
}

export interface Ring { x: number; y: number; z: number; r: number; index: number; chain: number }

export interface Updraft { x: number; z: number; r: number; y0: number; y1: number }

export interface WallSpan { zTop: number; zBot: number }

export interface Zone { name: string; z0: number; z1: number }

export interface NamedGap { name: string; x: number; halfW: number; zTop: number; zBot: number; points: number }

/**
 * A jump as its module sized it (world/modules): where the lip is, how it launches, and the
 * landing face laid for a band of approach speeds. Verification data; the sim reads the ground.
 */
export interface JumpInfo {
  name: string;
  lipX: number; lipY: number; lipZ: number;
  /** Launch angle off the lip (rad, above horizontal). */
  angle: number;
  /** Flight direction: x per metre down-course. */
  dirX?: number;
  /** Approach speeds (m/s) the landing was sized for, and the flight time (s) / reach (m) at each end. */
  band?: [number, number];
  hang?: [number, number];
  reach?: [number, number];
  /** Landing face angle (deg) and its stretch, in metres past the lip. */
  landAngle?: number;
  face?: [number, number];
  /** Where the concave transition below the face ends (m past the lip), and the deepest cut (m). */
  trans?: number;
  dig?: number;
}

export interface CameraHint { z0: number; z1: number; kind: 'grandeur' | 'raise'; amount: number }

export interface ShadowCaster {
  /** Convex footprint polygon (x,z pairs, CCW when viewed from above). */
  poly: number[];
  y0: number;
  y1: number;
}

export const WALL_X = 30;
export const WALL_THICK = 6;
export const WALKWAY_H = 12.69;
/** Top of the wall-walk's paving inside the wall body (the kit's ashlar floor, below the coping trim). */
export const WALK_STONE = 12.43;
/**
 * The terrace heightfield behind the coping is held this far below the walk's paving inside the wall
 * footprint, so terrain triangles never lie coplanar with (and z-fight against) the wall crest.
 */
export const WALK_RECESS = 0.18;
/** Ground height of the terrace floor above the wall base (the plain walk level the bank grows from). */
export const TERRACE_FLOOR = WALK_STONE - WALK_RECESS;
export const MERLON_H = 14;
export const BENCH_RISE = 0.35;
/** Cross slope of the open hillside uphill of the wall line, where no wall stands. */
export const HILL_SLOPE = 0.3;
/**
 * Nominal cliff foot: 30 m uphill of the wall's back face. The wall stands well clear of the rock,
 * with a steep sunlit grass embankment climbing between the parapet and the cliff (reference 0:01).
 */
export const CLIFF_X = WALL_X + 36;
/** Flat wall-walk behind the merlons before the grass terrace starts to climb. */
export const WALKWAY_W = 7;
export const TERRACE_SLOPE = 0.82;
/** The plain bench a wall end starts from, before the terrace has grown in. */
export const benchRise = (d: number) => Math.max(0, d - 6) * BENCH_RISE;

/**
 * Sunlit grass terrace between the wall-walk and the cliff foot (frame 01 / 06): height above the
 * walkway `d` metres uphill of the wall face. Eases out of the flat walk into a steady bank steep
 * enough to read as an emerald ribbon over the merlons from the meadow below.
 */
export function terraceRise(d: number): number {
  const e = d - WALKWAY_W;
  if (e <= 0) return 0;
  const k = 2.5;
  const bank = (v: number) => TERRACE_SLOPE * (v - k * (1 - Math.exp(-v / k)));
  // past the cliff foot the ground levels into a gentle shoulder (hidden under the rock, and a
  // plain grassy rise where the escarpment ends)
  return e <= TERRACE_RUN ? bank(e) : bank(TERRACE_RUN) + (e - TERRACE_RUN) * 0.14;
}
/** Run of the steep bank behind the wall-walk (m): it reaches the nominal cliff foot. */
export const TERRACE_RUN = 29;
