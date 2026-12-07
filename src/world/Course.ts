// The rideable world: heightfield plus structures, with the spatial queries the sim needs.
// Pure TypeScript (sim/ and world/ never import three, render, audio or ui).
import { Heightfield, type SurfaceSample } from './Heightfield';
import {
  type Collider, type Deck, type Gate, type Placement, type Rail, type Ring, type Updraft,
  type WallSpan, type Zone, type CameraHint, type ShadowCaster, type NamedGap, type JumpInfo,
  WALL_X, WALKWAY_H, WALK_STONE,
} from './types';
import type { TrackSpine, SeatReport } from './spline';

export interface GroundHit extends SurfaceSample {
  stone: boolean;
  deck: Deck | null;
  walkway: boolean;
}

export interface RailHit {
  rail: Rail;
  seg: number;
  s: number;
  dist: number;
  px: number; py: number; pz: number;
  tx: number; ty: number; tz: number;
}

export interface CollideHit {
  hit: boolean;
  nx: number;
  nz: number;
  depth: number;
  collider: Collider | null;
  wall: boolean;
}

const BUCKET = 32;
/** Back edge of the walk's paving behind the wall face (the kit's ashlar runs to 5.84 m). */
const WALL_BODY = 5.84;

export class Course {
  readonly kind: 'descent' | 'endless';
  readonly hf: Heightfield;
  seed = 0;
  placements: Placement[] = [];
  rails: Rail[] = [];
  decks: Deck[] = [];
  colliders: Collider[] = [];
  gates: Gate[] = [];
  rings: Ring[] = [];
  updrafts: Updraft[] = [];
  walls: WallSpan[] = [];
  zones: Zone[] = [];
  hints: CameraHint[] = [];
  gaps: NamedGap[] = [];
  /** Every jump as laid (lip, launch, landing face and the speed band it was sized for). */
  jumps: JumpInfo[] = [];
  /** Fast meadow line centre (daisy drift) for camera/gate funnel hints. */
  lineX: (z: number) => number = () => -15;
  /** Hard lateral bounds of the rideable meadow. */
  boundsX: [number, number] = [-170, 90];
  casters: ShadowCaster[] = [];
  start = { x: -8, z: -10, heading: 0 };
  finishZ: number | null = null;
  /** World z the Citadel is anchored to (endless drags it along). */
  citadelZ = 0;
  /** Bumped when placements / features change. */
  version = 0;
  /** Meadow height at the wall face. */
  wallBase: (z: number) => number = () => 0;
  /** World X of the retaining wall's meadow face at z (constant WALL_X on Descent, 2D S-curve on Endless). */
  wallX: (z: number) => number = () => WALL_X;
  /** Horizontal slope d(wallX)/dz of the retaining wall at z (0 on Descent). */
  wallSlope: (z: number) => number = () => 0;
  /** Harmonic curve terms driving wallX(z) = WALL_X + sum(amp * sin(z * 2pi/wavelength + phase)), mirrored on the GPU. */
  wallCurve: ReadonlyArray<{ amp: number; wavelength: number; phase: number }> = [];
  /** Height used while placing features (endless: exact stamp evaluation ahead of rasterisation). */
  placeHeight: ((x: number, z: number) => number) | null = null;
  /** Endless streaming hook. */
  stream: ((riderZ: number) => void) | null = null;
  /** The parametric spine the course was assembled on (world/spline). */
  spine: TrackSpine | null = null;
  /** Terrain-adaptive seating audit of every footed kit piece (world/spline auditSeats). */
  seatReport: SeatReport | null = null;
  /** Which module laid down each stretch of the course, uphill to downhill. */
  layout: { name: string; z0: number; z1: number }[] = [];
  /**
   * Stretches of wall [zTop, zBot] where no culvert bay may stand: a bastion's run-in, kicker and
   * the face its flight meets read as one designed piece, never a ramp parked against a drain.
   */
  culvertFree: [number, number][] = [];

  private railB = new Map<number, Rail[]>();
  private deckB = new Map<number, Deck[]>();
  private colB = new Map<number, Collider[]>();
  private tmp: SurfaceSample = { h: 0, nx: 0, ny: 1, nz: 0 };

  constructor(kind: 'descent' | 'endless', hf: Heightfield) {
    this.kind = kind;
    this.hf = hf;
  }

  private static add<T>(m: Map<number, T[]>, z0: number, z1: number, v: T) {
    const a = Math.floor(-Math.max(z0, z1) / BUCKET) - 1, b = Math.floor(-Math.min(z0, z1) / BUCKET) + 1;
    for (let k = a; k <= b; k++) {
      let arr = m.get(k);
      if (!arr) m.set(k, (arr = []));
      arr.push(v);
    }
  }
  private static get<T>(m: Map<number, T[]>, z: number): T[] | undefined {
    return m.get(Math.floor(-z / BUCKET));
  }

  /** Rebuild the spatial buckets after features change. */
  reindex() {
    this.railB.clear();
    this.deckB.clear();
    this.colB.clear();
    for (const r of this.rails) Course.add(this.railB, r.minZ, r.maxZ, r);
    for (const d of this.decks) {
      const ext = d.kind === 'ramp' ? d.len + d.halfW : d.len + d.halfW;
      Course.add(this.deckB, d.z - ext, d.z + ext, d);
    }
    for (const c of this.colliders) {
      const ext = c.kind === 'cyl' ? c.r : Math.max(c.halfX, c.halfZ) * 1.5;
      Course.add(this.colB, c.z - ext, c.z + ext, c);
    }
    this.walls.sort((a, b) => b.zTop - a.zTop);
    this.version++;
  }

  wallAt(z: number): boolean {
    const w = this.walls;
    for (let i = 0; i < w.length; i++) if (z <= w[i].zTop && z >= w[i].zBot) return true;
    return false;
  }

  wallTop(z: number) { return this.wallBase(z) + WALKWAY_H; }

  /** Deck height at (x,z) or NaN. Also writes the deck normal into tmp. */
  private deckHeight(d: Deck, x: number, z: number, out: SurfaceSample): number {
    const dx = x - d.x, dz = z - d.z;
    // local: lx along right, lf along forward (-Z rotated by rotY)
    const lx = dx * d.cos - dz * d.sin;
    const lf = -(dx * d.sin + dz * d.cos);
    if (Math.abs(lx) > d.halfW) return NaN;
    if (d.kind === 'box') {
      if (Math.abs(lf) > d.len) return NaN;
      const h = d.y0 + lf * d.slope;
      // normal: gradient along forward direction
      const fx = -d.sin, fz = -d.cos;
      const g = d.slope;
      const l = Math.sqrt(1 + g * g);
      out.nx = -fx * g / l; out.ny = 1 / l; out.nz = -fz * g / l;
      return h;
    }
    if (lf < 0 || lf > d.len) return NaN;
    const t = lf / d.len;
    // `slope` on a ramp is the grade it is seated on (dy per metre of local -Z): the wedge follows
    // the hillside so its whole sole meets the ground, and the lip stays rampH above it
    const h = d.y0 + lf * d.slope + d.rampH * Math.pow(t, d.rampExp);
    const g = d.slope + (d.rampH * d.rampExp * Math.pow(Math.max(t, 1e-4), d.rampExp - 1)) / d.len;
    const fx = -d.sin, fz = -d.cos;
    const l = Math.sqrt(1 + g * g);
    out.nx = -fx * g / l; out.ny = 1 / l; out.nz = -fz * g / l;
    return h;
  }

  groundAt(x: number, z: number, yRef: number, out: GroundHit): GroundHit {
    let sx = x;
    let walkway = false;
    const wx = this.wallX(z);
    const stepOff = this.wallCurve.length ? 3.201 : 1.001;
    if (this.wallAt(z)) {
      const top = this.wallTop(z);
      if (yRef > top - 2.0 && x >= wx - 0.6) {
        if (x < wx + stepOff) sx = wx + stepOff;
        walkway = x < wx + 6.5;
      } else if (x > wx - 1.001 && x < wx + 3.5) sx = wx - 1.001;
    }
    this.hf.sample(sx, z, out);
    // on the wall-walk the wheels run on the kit's paving; the terrace under it is recessed (types WALK_RECESS)
    if (walkway && x < wx + WALL_BODY) {
      const paving = this.wallBase(z) + WALK_STONE;
      if (paving > out.h) out.h = paving;
    }
    out.stone = walkway || this.hf.mapAt(x, z, 3) > 0.5;
    out.deck = null;
    out.walkway = walkway;
    const ds = Course.get(this.deckB, z);
    if (ds) {
      const t = this.tmp;
      for (let i = 0; i < ds.length; i++) {
        const d = ds[i];
        const h = this.deckHeight(d, x, z, t);
        if (h === h && h <= yRef + 0.8 && h > out.h) {
          out.h = h; out.nx = t.nx; out.ny = t.ny; out.nz = t.nz;
          out.deck = d;
          out.stone = true;
        }
      }
    }
    return out;
  }

  /** Simple ground height for predictors / cameras (no deck logic beyond yRef). */
  heightAt(x: number, z: number, yRef = 1e9): number {
    const g = this.groundAt(x, z, yRef, scratchHit);
    return g.h;
  }

  /** Push a rider-sized cylinder out of colliders and the wall face. */
  collide(x: number, y: number, z: number, radius: number, out: CollideHit): CollideHit {
    out.hit = false; out.depth = 0; out.collider = null; out.wall = false; out.nx = 0; out.nz = 0;
    const cs = Course.get(this.colB, z);
    if (cs) {
      for (let i = 0; i < cs.length; i++) {
        const c = cs[i];
        if (y > c.y1 - 0.15 || y + 1.6 < c.y0) continue;
        if (c.kind === 'cyl') {
          const dx = x - c.x, dz = z - c.z;
          const d = Math.sqrt(dx * dx + dz * dz);
          const pen = c.r + radius - d;
          if (pen > out.depth) {
            out.hit = true; out.depth = pen; out.nx = dx / (d || 1); out.nz = dz / (d || 1); out.collider = c; out.wall = false;
          }
        } else {
          const dx = x - c.x, dz = z - c.z;
          const lx = dx * c.cos - dz * c.sin;
          const lz = dx * c.sin + dz * c.cos;
          const px = c.halfX + radius - Math.abs(lx), pz = c.halfZ + radius - Math.abs(lz);
          if (px > 0 && pz > 0) {
            let nlx = 0, nlz = 0, pen: number;
            if (px < pz) { nlx = Math.sign(lx) || 1; pen = px; } else { nlz = Math.sign(lz) || 1; pen = pz; }
            if (pen > out.depth) {
              out.hit = true; out.depth = pen;
              out.nx = nlx * c.cos + nlz * c.sin;
              out.nz = -nlx * c.sin + nlz * c.cos;
              out.collider = c; out.wall = false;
            }
          }
        }
      }
    }
    if (this.wallAt(z)) {
      const top = this.wallTop(z);
      if (y < top - 0.6) {
        const wx = this.wallX(z);
        const ws = this.wallSlope(z);
        const inv = ws === 0 ? 1 : 1 / Math.hypot(1, ws);
        const pen = (x - wx) * inv + radius;
        if (pen > 0 && pen < 4 && pen > out.depth) {
          out.hit = true; out.depth = pen; out.nx = -inv; out.nz = ws * inv; out.collider = null; out.wall = true;
        }
      }
    }
    return out;
  }

  /** Nearest rail point to p within maxDist (3D). */
  nearestRail(x: number, y: number, z: number, maxDist: number, out: RailHit): boolean {
    const rs = Course.get(this.railB, z);
    if (!rs) return false;
    let best = maxDist;
    let found = false;
    for (let i = 0; i < rs.length; i++) {
      const r = rs[i];
      if (x < r.minX - maxDist || x > r.maxX + maxDist || z < r.minZ - maxDist || z > r.maxZ + maxDist) continue;
      if (y > r.maxY + maxDist + 2) continue;
      const p = r.pts;
      for (let k = 0; k < p.length / 3 - 1; k++) {
        const ax = p[k * 3], ay = p[k * 3 + 1], az = p[k * 3 + 2];
        const bx = p[k * 3 + 3], by = p[k * 3 + 4], bz = p[k * 3 + 5];
        const ex = bx - ax, ey = by - ay, ez = bz - az;
        const el2 = ex * ex + ey * ey + ez * ez;
        let t = ((x - ax) * ex + (y - ay) * ey + (z - az) * ez) / el2;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        const qx = ax + ex * t, qy = ay + ey * t, qz = az + ez * t;
        const d = Math.sqrt((x - qx) ** 2 + (y - qy) ** 2 + (z - qz) ** 2);
        if (d < best) {
          best = d;
          found = true;
          const el = Math.sqrt(el2);
          out.rail = r; out.seg = k; out.s = r.cum[k] + t * el; out.dist = d;
          out.px = qx; out.py = qy; out.pz = qz;
          out.tx = ex / el; out.ty = ey / el; out.tz = ez / el;
        }
      }
    }
    return found;
  }

  /** Point + tangent at arc length s along a rail. */
  railPoint(r: Rail, s: number, out: RailHit): RailHit {
    const p = r.pts, c = r.cum;
    const n = p.length / 3;
    s = Math.min(Math.max(s, 0), r.length);
    let k = 0;
    while (k < n - 2 && c[k + 1] < s) k++;
    const el = c[k + 1] - c[k];
    const t = el > 0 ? (s - c[k]) / el : 0;
    const ax = p[k * 3], ay = p[k * 3 + 1], az = p[k * 3 + 2];
    const ex = p[k * 3 + 3] - ax, ey = p[k * 3 + 4] - ay, ez = p[k * 3 + 5] - az;
    out.rail = r; out.seg = k; out.s = s; out.dist = 0;
    out.px = ax + ex * t; out.py = ay + ey * t; out.pz = az + ez * t;
    const l = Math.sqrt(ex * ex + ey * ey + ez * ez) || 1;
    out.tx = ex / l; out.ty = ey / l; out.tz = ez / l;
    return out;
  }

  updraftAt(x: number, y: number, z: number): Updraft | null {
    for (const u of this.updrafts) {
      if (y < u.y0 || y > u.y1) continue;
      const dx = x - u.x, dz = z - u.z;
      if (dx * dx + dz * dz < u.r * u.r) return u;
    }
    return null;
  }

  zoneAt(z: number): number {
    for (let i = 0; i < this.zones.length; i++) if (z <= this.zones[i].z0 && z > this.zones[i].z1) return i;
    return this.zones.length - 1;
  }

  hintAt(z: number): CameraHint | null {
    for (const h of this.hints) if (z <= h.z0 && z >= h.z1) return h;
    return null;
  }
}

const scratchHit: GroundHit = { h: 0, nx: 0, ny: 1, nz: 0, stone: false, deck: null, walkway: false };

export function makeRail(id: number, name: string, pts: number[], merlon = false): Rail {
  const n = pts.length / 3;
  const cum = new Float32Array(n);
  let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity, maxY = -Infinity;
  for (let i = 0; i < n; i++) {
    const x = pts[i * 3], y = pts[i * 3 + 1], z = pts[i * 3 + 2];
    minX = Math.min(minX, x); maxX = Math.max(maxX, x);
    minZ = Math.min(minZ, z); maxZ = Math.max(maxZ, z); maxY = Math.max(maxY, y);
    if (i > 0) {
      const dx = x - pts[i * 3 - 3], dy = y - pts[i * 3 - 2], dz = z - pts[i * 3 - 1];
      cum[i] = cum[i - 1] + Math.sqrt(dx * dx + dy * dy + dz * dz);
    }
  }
  return { id, name, pts: new Float32Array(pts), cum, length: cum[n - 1], merlon, minX, maxX, minZ, maxZ, maxY };
}
