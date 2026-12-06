// Volumetric wall moss: the living cover of the rampart as real 3D instanced geometry (VISUAL_BIBLE §7).
//
// Three instanced draws for the whole fortress, in both the Descent and the Endless:
//   1. bryophyte cushions: multi-lobed pillowed domes, 5-16 cm of relief, grown into the stone;
//   2. hanging moss curtains: layered, scalloped, V-section strands spilling off the cornice lip and
//      the turrets' machicolation rims, and short runoff plumes down the face, swaying in the wind;
//   3. sedge tufts: arching blades along the wall-foot seam, the cornice lip and the turret ledges.
//
// Placement is biological, not stamped. Every rampart piece is sampled once on its real masonry
// (the merged Fortress_Stone + trim geometry, so cushions sit on the very stones the player sees,
// never in a lancet or the culvert bore), and each sample is then grown or left bare per placement
// in world space: capillary wick out of the meadow, runoff under the cornice and its merlon gaps,
// the damp seam where a drum meets the curtain, the shaded flanks, all gated by sun desiccation and
// the world-space moisture provinces (MOSS_PROVINCE) that the stone shader's damp bed shares.
import {
  Group, InstancedMesh, BufferGeometry, BufferAttribute, InstancedBufferAttribute, Matrix3, Matrix4, Vector3,
  type Material,
} from 'three/webgpu';
import type { Course } from '../../world/Course';
import { type AssetId, type Placement, WALL_X } from '../../world/types';
import { mulberry32, vnoise, hash2 } from '../../core/rng';
import { SUN_DIR } from '../../config/look';
import { WALL_MOSS as W, MOSS_PROVINCE } from '../../config/fortressLook';
import { makeWallMoss, type StoneCtx } from '../materials/StoneMaterial';
import { tweak } from '../../debug/tweak';
import { type BankSpec, type BankProfile, BANK_SPECS, DRAIN, TURRET, bankArgs, bankSettled } from '../../world/wallBank';

// ---------------------------------------------------------------------------------------------
// Shared field: the same moisture provinces the stone shader lays its damp bed from.

const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

/** World-space moisture province, 0 (bare, dry stretch) .. 1 (heavily draped). Mirrors `mossProvince` in StoneMaterial. */
export function mossProvince(x: number, y: number, z: number) {
  const along = z + 0.37 * x;
  let v = 0.5;
  for (const [a, ka, ky, ph] of MOSS_PROVINCE.terms) v += a * Math.sin(along * ka + y * ky + ph);
  return smooth(MOSS_PROVINCE.contrast[0], MOSS_PROVINCE.contrast[1], v);
}

// ---------------------------------------------------------------------------------------------
// Kit facts (Blender metres -> three: x = x, y = z_up, z = -y_along). See blender/fortress/fortress_v7_geometry.py.

type Spec = BankSpec;
const SPECS = BANK_SPECS;
/** Lancet sockets per curtain variant (along, m) and their opening heights. */
const SOCKETS = [[5.37, 18.15], [3.78, 16.31], [19.28]];
const LANCET_H = [4.75, 7.7] as const;
/** Curtain: battered meadow face, cornice lip, merlon rhythm. */
const footing = (h: number) => 1.045 - 0.53 * Math.max(0, 1 - Math.max(0, h) / 4.5) ** 1.36;
const LIP = { x: 0.455, y: 12.41, trimY: [12.42, 12.69] as const, trimX: 0.47 };
const MERLON_PITCH = 24 / 28;

// ---------------------------------------------------------------------------------------------
// The sediment bank. The kit authors it as a steep mound whose crest swells by over a metre every
// few metres (build_fortress.py `talus`), which reads as a row of molehills. Real sediment piled
// against a wall settles into one continuous ramp: a crest that barely wanders, a concave slope
// steepest at the stone, easing tangentially into the meadow. `reshapeBank` re-lays the authored
// mantle onto that ramp at load (same topology, so its baked AO and UVs still apply) and carries the
// fallen stones resting on it along.


/** The authored mantle at `s`: crest height and flare (m). */
function bankAuthored(spec: Spec, s: number): BankProfile {
  const { radius, a, blend, ph } = bankArgs(spec, s);
  const swell = 0.5 * Math.sin(2 * a + ph) + 0.3 * Math.cos(3 * a - 1.1 * ph) + 0.2 * Math.sin(5 * a + 0.6);
  let h = 1.83 + blend * ((spec.variant === 1 ? 0.53 : 0.2) + 1.15 * swell);
  if (spec.variant === 2 && !radius) h = Math.max(1.32, h - 0.88 * Math.exp(-(((s - DRAIN.along) / 2.05) ** 2)));
  const flare = 2.57 + blend * (0.68 * Math.cos(2 * a + ph) + 0.27 * Math.sin(5 * a - ph));
  return { h: Math.max(1.21, Math.min(3.2, h)), w: Math.max(radius ? 1.86 : 1.81, Math.min(3.5, flare)) };
}


/** Authored mantle height `d` metres out from the stone (its piecewise section, flutter aside). */
function authoredAt(p: BankProfile, d: number) {
  const u = d / p.w;
  const D = [-0.08 / p.w, 0.12, 0.41, 0.68, 0.86, 1], Hh = [1, 0.95, 0.61, 0.25, 0.095, 0];
  if (u <= D[0]) return p.h;
  for (let i = 1; i < D.length; i++) if (u <= D[i]) return p.h * (Hh[i - 1] + ((Hh[i] - Hh[i - 1]) * (u - D[i - 1])) / (D[i] - D[i - 1]));
  return 0;
}

/** Settled ramp height `d` metres out from the stone: concave, tangent to the meadow at its toe. */
function settledAt(p: BankProfile, d: number) {
  const u = Math.max(0, d / p.w);
  return u >= 1 ? 0 : p.h * (1 - u) ** W.bank.curve;
}

/** Crest height (piece frame) of the settled bank where it meets the masonry. Moss grows from here up. */
function talusCrest(spec: Spec, s: number) { return bankSettled(spec, s).h; }

/** Where a piece-frame point sits relative to the bank: its `s` and its distance out from the stone. */
function bankCoords(spec: Spec, x: number, z: number) {
  if (spec.kind === 'bay') return { s: -z, d: 0.87 - x, ox: -1, oz: 0, r: 0 };
  const r = Math.hypot(x, z) || 1e-6;
  const T = spec.large ? TURRET.large : TURRET.small;
  return { s: Math.atan2(-z, x), d: r - T.base, ox: x / r, oz: z / r, r };
}

/**
 * Re-lay a rampart piece's soil mantle (`bank`, its Fortress_Moss primitive) onto the settled ramp,
 * and move the loose stones lying on it (masonry outside the wall face, low down) with it.
 */
export function reshapeBank(asset: AssetId, bank: BufferGeometry, masonry: BufferGeometry | null) {
  const spec = SPECS[asset];
  if (!spec) return;
  const pos = bank.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const c = bankCoords(spec, x, z);
    const A = bankAuthored(spec, c.s), N = bankSettled(spec, c.s);
    let d = c.d, ny = y;
    if (y < -0.6) {
      // the buried toe: run on out under the meadow at a gentle grade (never a step where the
      // meadow falls away from the wall), then down to the skirt
      if (d > A.w) {
        const far = y < -2;
        d = N.w + (far ? 5.5 : 2.6);
        ny = far ? -2.8 : -0.85;
      }
    } else if (d <= 0.02) {
      ny = y - A.h + N.h;
    } else {
      const u = d / A.w;
      d = u * N.w;
      ny = u >= 1 ? y : settledAt(N, d);
    }
    const dd = d - c.d;
    if (spec.kind === 'bay') pos.setXYZ(i, x - dd, ny, z);
    else pos.setXYZ(i, x + c.ox * dd, ny, z + c.oz * dd);
  }
  pos.needsUpdate = true;
  bank.computeVertexNormals();
  bank.computeBoundingSphere();
  if (!masonry) return;
  // fallen flakes resting on the bank: lifted or lowered with the ground under them
  const mp = masonry.getAttribute('position');
  for (let i = 0; i < mp.count; i++) {
    const x = mp.getX(i), y = mp.getY(i), z = mp.getZ(i);
    if (y > 3.6 || y < -0.5) continue;
    const c = bankCoords(spec, x, z);
    const T = spec.large ? TURRET.large : TURRET.small;
    const face = spec.kind === 'bay' ? 0.87 - footing(y) : T.neck + (T.base - T.neck) * (1 - Math.min(1, Math.max(0, y) / T.spring)) ** 1.4 - T.base;
    if (c.d < face + 0.12) continue; // the wall itself
    const A = bankAuthored(spec, c.s), N = bankSettled(spec, c.s);
    if (c.d > Math.max(A.w, N.w) + 0.4) continue;
    mp.setY(i, y + settledAt(N, c.d) - authoredAt(A, c.d));
  }
  mp.needsUpdate = true;
  masonry.computeBoundingSphere();
}

/**
 * A curtain bay's lancet embrasures and wallC's culvert, with a working margin (piece frame: `s`
 * metres along the bay, `h` height). Nothing grows there: not a sampled root, and not a clump lobe
 * scattered off one.
 */
function inOpening(spec: Spec, s: number, h: number) {
  if (spec.kind !== 'bay') return false;
  if ((SOCKETS[spec.variant] ?? []).some((y) => Math.abs(s - y) < 0.62 && h > LANCET_H[0] && h < LANCET_H[1])) return true;
  return spec.variant === 2 && ((Math.abs(s - DRAIN.along) < DRAIN.r + 0.5 && h < DRAIN.spring + DRAIN.r + 0.55) || (Math.abs(s - DRAIN.along) < 2.7 && h < 1.8));
}

// ---------------------------------------------------------------------------------------------
// Geometry archetypes.

interface Built { geo: BufferGeometry; tris: number }

function finish(pos: number[], nrm: number[] | null, col: number[], wind: number[], idx: number[]): Built {
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
  g.setAttribute('color', new BufferAttribute(new Float32Array(col), 4));
  g.setAttribute('_wind', new BufferAttribute(new Float32Array(wind), 1));
  g.setIndex(idx);
  if (nrm) g.setAttribute('normal', new BufferAttribute(new Float32Array(nrm), 3));
  else g.computeVertexNormals();
  g.computeBoundingSphere();
  return { geo: g, tris: idx.length / 3 };
}

/**
 * A bryophyte cushion in a unit frame: footprint radius ~1 in x/y (y up the wall), relief 0..1 out
 * along +z (the stone's normal). Five pillows of differing girth, each a flattened cap with a
 * scalloped, ruffled edge, unioned with a hard max so deep creases run between them; a knobbled
 * surface of tiny frond clumps; and a skirt that tucks under into the masonry so no edge floats.
 * COLOR_0 = (crevice AO, tip height, 0, 1).
 */
function cushionGeometry(RINGS: number, SEGS: number): Built {
  const rnd = mulberry32(9127);
  const lobes = [
    [0.02, 0.04, 0.6, 1.0], [0.47, 0.2, 0.44, 0.78], [-0.43, 0.27, 0.43, 0.72],
    [0.14, -0.47, 0.42, 0.66], [-0.34, -0.38, 0.37, 0.58], [0.5, -0.3, 0.3, 0.5],
  ].map(([x, y, r, h]) => ({ x, y, r, h, ph: rnd() * 6.28 }));
  const height = (x: number, y: number) => {
    let best = 0;
    for (const l of lobes) {
      const dx = x - l.x, dy = y - l.y;
      const a = Math.atan2(dy, dx);
      const rr = l.r * (1 + 0.1 * Math.sin(7 * a + l.ph) + 0.05 * Math.sin(13 * a + 2 * l.ph));
      const q = 1 - (dx * dx + dy * dy) / (rr * rr);
      if (q > 0) best = Math.max(best, l.h * q ** 1.05);
    }
    return best;
  };
  const pos: number[] = [], col: number[] = [], wind: number[] = [], idx: number[] = [];
  const hs: number[] = [];
  const push = (x0: number, y0: number) => {
    let x = x0, y = y0;
    let h = height(x, y);
    if (h > 0.015) {
      // frond clumps: a fine knobble over the dome, stronger on the crown
      const k = 0.06 * Math.sin(x * 23 + y * 7) * Math.sin(y * 19 - x * 5) + (rnd() - 0.5) * 0.1;
      h = Math.max(0.02, h * (1 + k));
    }
    hs.push(h);
    if (h <= 0.015 && (x || y)) {
      const rho = Math.hypot(x, y);
      let rb = rho;
      while (rb > 0.02 && height((x / rho) * rb, (y / rho) * rb) <= 0.015) rb -= 0.01;
      const k = Math.min(rho, rb + 0.035) / rho;
      x *= k; y *= k;
    }
    pos.push(x, y, h > 0.015 ? h : -0.4);
    wind.push(0);
  };
  push(0, 0);
  for (let i = 1; i <= RINGS; i++) {
    const rho = (i / RINGS) ** 0.92 * 1.08;
    for (let j = 0; j < SEGS; j++) {
      const a = ((j + (i % 2) * 0.5) / SEGS) * Math.PI * 2;
      push(rho * Math.cos(a), rho * Math.sin(a));
    }
  }
  for (let j = 0; j < SEGS; j++) idx.push(0, 1 + j, 1 + ((j + 1) % SEGS));
  for (let i = 1; i < RINGS; i++) {
    const a0 = 1 + (i - 1) * SEGS, b0 = 1 + i * SEGS;
    for (let j = 0; j < SEGS; j++) {
      const j1 = (j + 1) % SEGS;
      if (i % 2) { idx.push(a0 + j, b0 + j, b0 + j1, a0 + j, b0 + j1, a0 + j1); }
      else { idx.push(a0 + j, b0 + j, a0 + j1, a0 + j1, b0 + j, b0 + j1); }
    }
  }
  // crevice AO: low in the root skirt and in the creases (a vertex well below its neighbours' mean)
  const n = hs.length;
  const sum = new Float32Array(n), cnt = new Float32Array(n);
  for (let t = 0; t < idx.length; t += 3) {
    for (let e = 0; e < 3; e++) {
      const a = idx[t + e], b = idx[t + ((e + 1) % 3)];
      sum[a] += Math.max(0, hs[b]); cnt[a]++; sum[b] += Math.max(0, hs[a]); cnt[b]++;
    }
  }
  for (let i = 0; i < n; i++) {
    const h = Math.max(0, hs[i]);
    const crease = Math.max(0, sum[i] / Math.max(1, cnt[i]) - h);
    const ao = h <= 0.015 ? 0.04 : Math.min(1, Math.max(0.06, 0.2 + 0.85 * Math.sqrt(h) - crease * 3.2));
    col.push(ao, Math.min(1, h), 0, 1);
  }
  return finish(pos, null, col, wind, idx);
}

/**
 * A hanging moss curtain in a unit frame: anchored along y = 0, hanging down -y to at most 1, about
 * 1 wide in x, standing out of the stone along +z (metres; the instance scales x and y only).
 * Seven strands in three depth layers, each a V-section ribbon (a raised spine between two
 * scalloped frond edges) that tapers into a ragged tip. COLOR_0 = (AO, reach, layer, 1); `_wind`
 * is the reach, 0 at the anchor and 1 at the longest tip.
 */
function drapeGeometry(): Built {
  const rnd = mulberry32(4242);
  const K = 7, M = 12;
  const pos: number[] = [], col: number[] = [], wind: number[] = [], idx: number[] = [];
  for (let k = 0; k < K; k++) {
    const x0 = -0.44 + (0.88 * k) / (K - 1) + (rnd() - 0.5) * 0.08;
    const centre = 1 - Math.abs(x0) * 0.9;
    const len = Math.min(1, (0.42 + 0.58 * centre) * (0.75 + rnd() * 0.35));
    const w = 0.15 + rnd() * 0.12;
    const layer = k % 3 === 1 ? 0 : k % 3 === 0 ? 1 : 2;
    const z0 = 0.012 + layer * 0.028 + rnd() * 0.012;
    const ph = rnd() * 6.28, wander = (rnd() - 0.5) * 0.12;
    const base = pos.length / 3;
    for (let m = 0; m <= M; m++) {
      const t = m / M;
      const y = -len * t;
      // scalloped frond edge, narrowing to a ragged tip
      const width = w * (1 - 0.86 * t ** 1.5) * (0.8 + 0.2 * Math.sin(t * 17 + ph)) + (m === M ? 0.004 : 0);
      const xc = x0 + wander * t * t + 0.025 * Math.sin(t * 6 + ph) * t;
      const z = z0 + 0.06 * Math.sin(Math.PI * Math.min(1, t * 1.25)) * (0.6 + 0.4 * centre);
      const spine = z + width * 0.5;
      pos.push(xc - width / 2, y, z, xc, y, spine, xc + width / 2, y, z);
      const ao = (0.22 + 0.5 * Math.min(1, t * 2.2)) * (0.55 + 0.22 * layer);
      col.push(ao * 0.8, t * len, layer / 2, 1, Math.min(1, ao * 1.25), t * len, layer / 2, 1, ao * 0.8, t * len, layer / 2, 1);
      wind.push(t * len, t * len, t * len);
    }
    for (let m = 0; m < M; m++) {
      const a = base + m * 3, b = a + 3;
      idx.push(a, b, a + 1, a + 1, b, b + 1, a + 1, b + 1, a + 2, a + 2, b + 1, b + 2);
    }
  }
  return finish(pos, null, col, wind, idx);
}

/**
 * A sedge / moss-sprig tuft in a unit frame: rooted at the origin, growing up +y about 1 high.
 * Thirteen arching blades that lean out and droop under their own weight. COLOR_0 = (AO, reach,
 * 0, 1); `_wind` = reach.
 */
function tuftGeometry(): Built {
  const rnd = mulberry32(777);
  const B = 13, S = 4;
  const pos: number[] = [], col: number[] = [], wind: number[] = [], idx: number[] = [];
  for (let b = 0; b < B; b++) {
    const phi = (b / B) * Math.PI * 2 + (rnd() - 0.5) * 0.5;
    const tilt = 0.12 + rnd() * 0.85, droop = 0.35 + rnd() * 0.9;
    const len = 0.5 + rnd() * 0.5, w = 0.03 + rnd() * 0.035;
    const cx = Math.cos(phi), cz = Math.sin(phi);
    const side = [-cz, 0, cx];
    let px = (rnd() - 0.5) * 0.06, py = 0, pz = (rnd() - 0.5) * 0.06;
    const base = pos.length / 3;
    for (let s = 0; s <= S; s++) {
      const t = s / S;
      const half = (w * (1 - t) ** 0.8 + 0.002) / 2;
      pos.push(px - side[0] * half, py, pz - side[2] * half, px + side[0] * half, py, pz + side[2] * half);
      const ao = 0.18 + 0.82 * t;
      col.push(ao, t, 0, 1, ao, t, 0, 1);
      wind.push(t * len, t * len);
      const a = tilt + droop * t * t;
      const step = len / S;
      px += Math.sin(a) * cx * step; py += Math.cos(a) * step; pz += Math.sin(a) * cz * step;
    }
    for (let s = 0; s < S; s++) {
      const a = base + s * 2;
      idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
    }
  }
  return finish(pos, null, col, wind, idx);
}

/** Curtain and tuft in one geometry (attribute `sprigKind` 0 / 1): one draw for both, picked per instance. */
function sprigGeometry(): Built {
  const a = drapeGeometry(), b = tuftGeometry();
  const ga = a.geo, gb = b.geo;
  const na = ga.getAttribute('position').count, nb = gb.getAttribute('position').count;
  const g = new BufferGeometry();
  for (const name of ['position', 'normal', 'color', '_wind']) {
    const A = ga.getAttribute(name), B = gb.getAttribute(name);
    const arr = new Float32Array((na + nb) * A.itemSize);
    arr.set(A.array as Float32Array, 0); arr.set(B.array as Float32Array, na * A.itemSize);
    g.setAttribute(name, new BufferAttribute(arr, A.itemSize));
  }
  const kind = new Float32Array(na + nb); kind.fill(1, na);
  g.setAttribute('sprigKind', new BufferAttribute(kind, 1));
  const ia = ga.getIndex()!, ib = gb.getIndex()!;
  const idx: number[] = [];
  for (let i = 0; i < ia.count; i++) idx.push(ia.getX(i));
  for (let i = 0; i < ib.count; i++) idx.push(ib.getX(i) + na);
  g.setIndex(idx);
  g.computeBoundingSphere();
  return { geo: g, tris: a.tris };
}

// ---------------------------------------------------------------------------------------------
// Surface samples on the real masonry.

interface Samples {
  n: number;
  /** Piece-frame position and normal, xyz each. */
  p: Float32Array;
  nrm: Float32Array;
  ao: Float32Array;
  /** 1 block face, 0 mortar / bed. */
  face: Float32Array;
  /** 1: an up-facing ledge (tufts), 0: a face (cushions). */
  ledge: Uint8Array;
}

function sampleMasonry(geo: BufferGeometry, spec: Spec): Samples {
  const pos = geo.getAttribute('position'), nor = geo.getAttribute('normal'), colr = geo.getAttribute('color');
  const index = geo.getIndex();
  const triCount = index ? index.count / 3 : pos.count / 3;
  const vi = (t: number, k: number) => (index ? index.getX(t * 3 + k) : t * 3 + k);
  const T = spec.large ? TURRET.large : TURRET.small;
  const keep: number[] = [], kind: number[] = [], area: number[] = [];
  const a = new Vector3(), b = new Vector3(), c = new Vector3(), e1 = new Vector3(), e2 = new Vector3(), cn = new Vector3();
  for (let t = 0; t < triCount; t++) {
    a.fromBufferAttribute(pos, vi(t, 0)); b.fromBufferAttribute(pos, vi(t, 1)); c.fromBufferAttribute(pos, vi(t, 2));
    e1.subVectors(b, a); e2.subVectors(c, a); cn.crossVectors(e1, e2);
    const ar = cn.length() / 2;
    if (ar < 1e-6) continue;
    cn.normalize();
    // the stored normals say which way the face looks (winding is not trusted on merged kit pieces)
    const sn = new Vector3().fromBufferAttribute(nor, vi(t, 0)).add(new Vector3().fromBufferAttribute(nor, vi(t, 1))).add(new Vector3().fromBufferAttribute(nor, vi(t, 2))).normalize();
    const cx = (a.x + b.x + c.x) / 3, cy = (a.y + b.y + c.y) / 3, cz = (a.z + b.z + c.z) / 3;
    let k = -1;
    if (spec.kind === 'bay') {
      const s = -cz;
      if (s < 0.05 || s > 23.95 || cy < -1 || cy > 14.1 || cx > 1.3) continue;
      if (inOpening(spec, s, cy)) continue;
      if (sn.x < -0.3) k = 0;
      else if (sn.y > 0.7 && cy > 11 && cx < 1.2) k = 1;
    } else {
      const r = Math.hypot(cx, cz);
      if (cy < -1 || cy > T.spring + 0.25 || r > T.base + 0.3) continue;
      const out = (sn.x * cx + sn.z * cz) / Math.max(r, 1e-3);
      if (out > 0.55 && Math.abs(sn.y) < 0.62) k = 0;
      else if (sn.y > 0.7 && cy > T.spring - 0.3 && r > T.neck - 0.25) k = 1;
    }
    if (k < 0) continue;
    keep.push(t); kind.push(k); area.push(ar);
  }
  let total = 0;
  for (const x of area) total += x;
  const n = Math.max(0, Math.round(total * W.sampleDensity));
  const cum = new Float64Array(area.length);
  let acc = 0;
  for (let i = 0; i < area.length; i++) { acc += area[i]; cum[i] = acc; }
  const rnd = mulberry32(3301 + spec.variant * 17 + (spec.kind === 'turret' ? (spec.large ? 500 : 900) : 0));
  const out: Samples = {
    n, p: new Float32Array(n * 3), nrm: new Float32Array(n * 3), ao: new Float32Array(n), face: new Float32Array(n), ledge: new Uint8Array(n),
  };
  const na = new Vector3(), nb = new Vector3(), nc = new Vector3();
  for (let i = 0; i < n; i++) {
    const r = rnd() * total;
    let lo = 0, hi = cum.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (cum[mid] < r) lo = mid + 1; else hi = mid; }
    const t = keep[lo];
    let u = rnd(), v = rnd();
    if (u + v > 1) { u = 1 - u; v = 1 - v; }
    const w0 = 1 - u - v;
    const i0 = vi(t, 0), i1 = vi(t, 1), i2 = vi(t, 2);
    a.fromBufferAttribute(pos, i0); b.fromBufferAttribute(pos, i1); c.fromBufferAttribute(pos, i2);
    na.fromBufferAttribute(nor, i0); nb.fromBufferAttribute(nor, i1); nc.fromBufferAttribute(nor, i2);
    const P = a.multiplyScalar(w0).add(b.multiplyScalar(u)).add(c.multiplyScalar(v));
    const Nn = na.multiplyScalar(w0).add(nb.multiplyScalar(u)).add(nc.multiplyScalar(v)).normalize();
    out.p.set([P.x, P.y, P.z], i * 3);
    out.nrm.set([Nn.x, Nn.y, Nn.z], i * 3);
    out.ao[i] = colr.getX(i0) * w0 + colr.getX(i1) * u + colr.getX(i2) * v;
    out.face[i] = colr.getY(i0) * w0 + colr.getY(i1) * u + colr.getY(i2) * v;
    out.ledge[i] = kind[lo];
  }
  return out;
}

/**
 * Samples over the kit's soil bank (the sediment banked against the foot): up-facing turf only.
 * `face` carries the horizontal distance from the masonry (m), so growth can hug the contact line.
 */
function sampleTurf(geo: BufferGeometry, spec: Spec): Samples {
  const pos = geo.getAttribute('position'), nor = geo.getAttribute('normal'), colr = geo.getAttribute('color');
  const index = geo.getIndex();
  const triCount = index ? index.count / 3 : pos.count / 3;
  const vi = (t: number, k: number) => (index ? index.getX(t * 3 + k) : t * 3 + k);
  const T = spec.large ? TURRET.large : TURRET.small;
  const keep: number[] = [], area: number[] = [];
  const a = new Vector3(), b = new Vector3(), c = new Vector3(), e1 = new Vector3(), e2 = new Vector3();
  for (let t = 0; t < triCount; t++) {
    a.fromBufferAttribute(pos, vi(t, 0)); b.fromBufferAttribute(pos, vi(t, 1)); c.fromBufferAttribute(pos, vi(t, 2));
    const ny = nor.getY(vi(t, 0)) + nor.getY(vi(t, 1)) + nor.getY(vi(t, 2));
    if (ny < 0.25 * 3) continue;
    const cy = (a.y + b.y + c.y) / 3, cx = (a.x + b.x + c.x) / 3, cz = (a.z + b.z + c.z) / 3;
    if (cy < 0.05) continue;
    if (spec.kind === 'bay' && cx > 1.2) continue; // the back (cliffward) bank lies under the terrace
    if (spec.kind === 'bay' && spec.variant === 2 && Math.abs(-cz - DRAIN.along) < DRAIN.r + 0.3) continue;
    e1.subVectors(b, a); e2.subVectors(c, a);
    const ar = e1.cross(e2).length() / 2;
    if (ar < 1e-6) continue;
    keep.push(t); area.push(ar);
  }
  let total = 0;
  for (const x of area) total += x;
  const n = Math.round(total * W.turfDensity);
  const cum = new Float64Array(area.length);
  let acc = 0;
  for (let i = 0; i < area.length; i++) { acc += area[i]; cum[i] = acc; }
  const rnd = mulberry32(8101 + spec.variant * 31 + (spec.kind === 'turret' ? (spec.large ? 300 : 700) : 0));
  const out: Samples = { n, p: new Float32Array(n * 3), nrm: new Float32Array(n * 3), ao: new Float32Array(n), face: new Float32Array(n), ledge: new Uint8Array(n) };
  for (let i = 0; i < n; i++) {
    const r = rnd() * total;
    let lo = 0, hi = cum.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (cum[mid] < r) lo = mid + 1; else hi = mid; }
    const t = keep[lo];
    let u = rnd(), v = rnd();
    if (u + v > 1) { u = 1 - u; v = 1 - v; }
    const w0 = 1 - u - v;
    const i0 = vi(t, 0), i1 = vi(t, 1), i2 = vi(t, 2);
    for (let k = 0; k < 3; k++) {
      out.p[i * 3 + k] = pos.getComponent(i0, k) * w0 + pos.getComponent(i1, k) * u + pos.getComponent(i2, k) * v;
      out.nrm[i * 3 + k] = nor.getComponent(i0, k) * w0 + nor.getComponent(i1, k) * u + nor.getComponent(i2, k) * v;
    }
    out.ao[i] = colr ? colr.getX(i0) * w0 + colr.getX(i1) * u + colr.getX(i2) * v : 1;
    const px = out.p[i * 3], py = out.p[i * 3 + 1], pz = out.p[i * 3 + 2];
    out.face[i] = spec.kind === 'bay' ? Math.max(0, footing(py) - px) : Math.max(0, Math.hypot(px, pz) - (T.neck + (T.base - T.neck) * (1 - Math.min(1, py / T.spring)) ** 1.4));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------

/** Look-dev: ?debug=1&t.wallMoss=0 grows no wall moss (frame-cost A/B). */
const MOSS_ON = tweak('wallMoss', 1) > 0;

export interface MossItem { asset: AssetId; p: Placement; m: Matrix4 }

const FORMS = ['cushion', 'drape', 'tuft'] as const;
type Form = typeof FORMS[number];
/** One placement's grown cover: 16 matrix floats + 4 `mossInst` floats per instance, per form. */
/** `main`: how many leading instances to draw from afar (the rest are the clump lobes that fill colony hearts up close). */
type Grown = Record<Form, { mats: Float32Array; inst: Float32Array; main: number }>;

const SUN = new Vector3(SUN_DIR[0], SUN_DIR[1], SUN_DIR[2]);
const UP = new Vector3(0, 1, 0);
const along = (x: number, z: number) => z + 0.37 * x;

/** The three draws: lobes near the eye (fine), lobes past `nearLod` (coarse), and curtains + sedge. */
const MESHES = ['near', 'far', 'sprig'] as const;
type MeshId = typeof MESHES[number];
const meshOf = (form: Form, near: boolean): MeshId => (form === 'cushion' ? (near ? 'near' : 'far') : 'sprig');

export class WallMoss {
  readonly group = new Group();
  private samples = new Map<AssetId, Samples>();
  private turf = new Map<AssetId, Samples>();
  private geos: Record<MeshId, Built>;
  private mats: Record<MeshId, Material>;
  private meshes: Partial<Record<MeshId, InstancedMesh>> = {};
  /** Instance capacity per mesh (grown, never shrunk, when the live window needs more). */
  private cap: Record<MeshId, number> = { near: 0, far: 0, sprig: 0 };
  /** Free slot ranges per mesh, and the high-water mark drawn up to. */
  private free: Record<MeshId, [number, number][]> = { near: [], far: [], sprig: [] };
  private top: Record<MeshId, number> = { near: 0, far: 0, sprig: 0 };
  /** The rampart pieces of the current course, sorted along it, each grown and uploaded only while near the eye. */
  private entries: Entry[] = [];
  private byKey = new Map<string, Entry>();
  private env: Env | null = null;
  private course: Course | null = null;
  private eye = new Vector3(NaN, NaN, NaN);
  /** The eye at the last update: a jump of more than 50 m (a new course, a posed shot) fills the window at once. */
  private lastEye = new Vector3(NaN, NaN, NaN);
  /** Instance counts currently grown and on the GPU (telemetry). */
  stats = { cushions: 0, drapes: 0, tufts: 0, tris: 0, ms: 0, grown: 0, live: 0, pieces: 0 };

  constructor(masonry: Partial<Record<AssetId, BufferGeometry>>, banks: Partial<Record<AssetId, BufferGeometry>>, ctx: StoneCtx) {
    this.group.name = 'WallMoss';
    for (const [id, geo] of Object.entries(masonry) as [AssetId, BufferGeometry][]) {
      const spec = SPECS[id];
      if (spec && geo) this.samples.set(id, sampleMasonry(geo, spec));
    }
    for (const [id, geo] of Object.entries(banks) as [AssetId, BufferGeometry][]) {
      const spec = SPECS[id];
      if (spec && geo) this.turf.set(id, sampleTurf(geo, spec));
    }
    this.geos = { near: cushionGeometry(W.lobeNear[0], W.lobeNear[1]), far: cushionGeometry(W.lobeFar[0], W.lobeFar[1]), sprig: sprigGeometry() };
    this.mats = { near: makeWallMoss(ctx, 'cushion'), far: makeWallMoss(ctx, 'cushion'), sprig: makeWallMoss(ctx, 'sprig') };
    for (const id of MESHES) this.realloc(id, W.initialCap[id]);
  }

  get drawables() { return MESHES.filter((f) => this.meshes[f]).length; }

  /** (Re)create a mesh with room for `cap` instances, keeping what is uploaded. */
  private realloc(form: MeshId, cap: number) {
    const old = this.meshes[form];
    const geo = this.geos[form].geo.clone();
    const inst = new InstancedBufferAttribute(new Float32Array(cap * 4), 4);
    const at = new InstancedBufferAttribute(new Float32Array(cap * 3), 3);
    geo.setAttribute('mossInst', inst);
    geo.setAttribute('mossAt', at);
    const mesh = new InstancedMesh(geo, this.mats[form], cap);
    mesh.name = `WallMoss:${form}`;
    // the window moves with the eye and the bounds would be stale: never cull, draw up to the high-water mark
    mesh.frustumCulled = false;
    if (old) {
      const n = this.top[form];
      (mesh.instanceMatrix.array as Float32Array).set((old.instanceMatrix.array as Float32Array).subarray(0, n * 16));
      (inst.array as Float32Array).set((old.geometry.getAttribute('mossInst').array as Float32Array).subarray(0, n * 4));
      (at.array as Float32Array).set((old.geometry.getAttribute('mossAt').array as Float32Array).subarray(0, n * 3));
      this.group.remove(old);
      old.geometry.dispose();
      old.dispose();
    }
    if (this.free[form].length === 0 && cap > this.top[form]) this.free[form].push([this.top[form], cap]);
    else if (cap > this.cap[form]) this.free[form].push([this.cap[form], cap]);
    this.cap[form] = cap;
    mesh.count = Math.max(1, this.top[form]);
    mesh.instanceMatrix.needsUpdate = true;
    // the eye of the frame about to be drawn (main camera; the moss never enters a shadow pass)
    mesh.onBeforeRender = (_r, _s, camera) => { this.eye.copy(camera.position); };
    this.meshes[form] = mesh;
    this.group.add(mesh);
  }

  /** First-fit a contiguous run of `n` slots, growing the buffers when none is free. */
  private alloc(form: MeshId, n: number): number {
    const fl = this.free[form];
    for (let i = 0; i < fl.length; i++) {
      const [a, b] = fl[i];
      if (b - a >= n) {
        if (b - a === n) fl.splice(i, 1); else fl[i] = [a + n, b];
        this.top[form] = Math.max(this.top[form], a + n);
        return a;
      }
    }
    this.realloc(form, Math.ceil(Math.max(this.cap[form] * 1.5, this.cap[form] + n * 2)));
    return this.alloc(form, n);
  }

  private release(form: MeshId, a: number, n: number) {
    if (!n) return;
    const mesh = this.meshes[form]!;
    // collapse the slots (a zero matrix draws nothing) and hand the run back
    (mesh.instanceMatrix.array as Float32Array).fill(0, a * 16, (a + n) * 16);
    mesh.instanceMatrix.addUpdateRange(a * 16, n * 16);
    mesh.instanceMatrix.needsUpdate = true;
    const fl = this.free[form];
    fl.push([a, a + n]);
    fl.sort((x, y) => x[0] - y[0]);
    for (let i = fl.length - 2; i >= 0; i--) if (fl[i][1] >= fl[i + 1][0]) { fl[i][1] = Math.max(fl[i][1], fl[i + 1][1]); fl.splice(i + 1, 1); }
    // trim the high-water mark back over a freed tail
    const last = fl[fl.length - 1];
    if (last && last[1] >= this.top[form] && last[0] < this.top[form]) this.top[form] = last[0];
  }

  private upload(e: Entry) {
    const g = e.grown!;
    for (const form of FORMS) {
      const src = g[form];
      const n = e.near ? src.inst.length / 4 : src.main;
      e.count[form] = n;
      if (!n) continue;
      const id = meshOf(form, e.near);
      const a = this.alloc(id, n);
      e.slot[form] = a;
      const mesh = this.meshes[id]!;
      (mesh.instanceMatrix.array as Float32Array).set(src.mats.subarray(0, n * 16), a * 16);
      mesh.instanceMatrix.addUpdateRange(a * 16, n * 16);
      mesh.instanceMatrix.needsUpdate = true;
      const ia = mesh.geometry.getAttribute('mossInst') as InstancedBufferAttribute;
      const iarr = ia.array as Float32Array;
      iarr.set(src.inst.subarray(0, n * 4), a * 4);
      // tufts share the sprig draw with the curtains: flag them in mossInst.w
      if (form === 'tuft') for (let i = 0; i < n; i++) iarr[(a + i) * 4 + 3] += 10;
      ia.addUpdateRange(a * 4, n * 4);
      ia.needsUpdate = true;
      const aa = mesh.geometry.getAttribute('mossAt') as InstancedBufferAttribute;
      const arr = aa.array as Float32Array;
      for (let i = 0; i < n; i++) { arr[(a + i) * 3] = src.mats[i * 16 + 12]; arr[(a + i) * 3 + 1] = src.mats[i * 16 + 13]; arr[(a + i) * 3 + 2] = src.mats[i * 16 + 14]; }
      aa.addUpdateRange(a * 3, n * 3);
      aa.needsUpdate = true;
    }
    e.uploadedNear = e.near;
    e.live = true;
  }

  private evict(e: Entry) {
    if (!e.live || !e.grown) return;
    for (const form of FORMS) this.release(meshOf(form, e.uploadedNear), e.slot[form], e.count[form]);
    e.live = false;
  }

  /**
   * Per frame, from Fortress.sync (before the render). Pieces within `window` of the eye are grown
   * (nearest first, inside a per-frame time budget once the first window is filled) and uploaded
   * into their own slot runs; pieces that fall out of reach are released, and their growth kept
   * (or freed, far behind) so riding back never regrows them.
   */
  update() {
    if (!MOSS_ON) return;
    const env = this.env;
    if (!env || !this.entries.length) return;
    let e = this.eye;
    // before the first frame has been drawn, fill the window round the course's camera hint: the start
    if (!Number.isFinite(e.x)) e = new Vector3(this.entries[0].p.x, 0, this.course!.start.z);
    const R = W.window.cushion, keep = R + W.windowKeep;
    const want: Entry[] = [];
    for (const en of this.entries) {
      const d = Math.hypot(en.p.x - e.x, en.p.z - e.z);
      en.dist = d;
      const near = d < W.nearLod;
      // crossing the near ring: hand the piece's run back and upload it again with or without its clumps
      if (en.live && near !== en.near && Math.abs(d - W.nearLod) > 8) this.evict(en);
      if (d < R) { if (!en.live) { en.near = near; want.push(en); } }
      else if (en.live && d > R + 30) this.evict(en);
      if (en.grown && !en.live && d > keep * 2) en.grown = null;
    }
    const jumped = this.lastEye;
    if (!want.length) { jumped.copy(e); return; }
    want.sort((a, b) => a.dist - b.dist);
    // the eye has jumped (a new course, a posed shot): fill round it at once instead of over many frames
    const first = this.stats.grown === 0 || !Number.isFinite(this.lastEye.x) || this.lastEye.distanceTo(e) > 50;
    const t0 = performance.now();
    for (const en of want) {
      if (!first && performance.now() - t0 > W.growBudgetMs) break;
      if (!en.grown) {
        // resume (or start) this piece's growth; stop at the frame's budget and pick it up next frame
        en.job ??= grow(en.spec, en.S, en.B, en.item, env);
        let r = en.job.next();
        while (!r.done && (first || performance.now() - t0 < W.growBudgetMs)) r = en.job.next();
        if (!r.done) break;
        en.grown = r.value;
        en.job = null;
        this.stats.grown++;
      }
      this.upload(en);
    }
    for (const id of MESHES) this.meshes[id]!.count = Math.max(1, this.top[id]);
    jumped.copy(e);
    this.tally(performance.now() - t0);
  }

  private tally(ms: number) {
    const s = this.stats;
    s.cushions = 0; s.drapes = 0; s.tufts = 0; s.live = 0; s.tris = 0;
    for (const en of this.entries) {
      if (!en.live || !en.grown) continue;
      s.live++;
      s.cushions += en.count.cushion;
      s.drapes += en.count.drape;
      s.tufts += en.count.tuft;
    }
    s.tris = 0;
    for (const en of this.entries) if (en.live) s.tris += en.count.cushion * this.geos[en.uploadedNear ? 'near' : 'far'].tris + (en.count.drape + en.count.tuft) * this.geos.sprig.tris;
    s.ms = Math.max(s.ms, Math.round(ms));
    s.pieces = this.entries.length;
    (globalThis as unknown as { __wallMoss?: unknown }).__wallMoss = { ...s };
  }

  sync(course: Course, items: MossItem[]) {
    if (!MOSS_ON) return;
    if (course !== this.course) {
      for (const en of this.entries) this.evict(en);
      this.byKey.clear();
      this.course = course;
    }
    // turrets by 32 m slab of z, for the wall-to-drum seam
    const slabs = new Map<number, { x: number; z: number; r: number }[]>();
    for (const it of items) {
      const s = SPECS[it.asset];
      if (s?.kind !== 'turret') continue;
      const t = { x: it.p.x, z: it.p.z, r: (s.large ? TURRET.large.base : TURRET.small.base) * Math.max(it.p.sx, it.p.sz) };
      const k0 = Math.floor(t.z / 32);
      for (const k of [k0 - 1, k0, k0 + 1]) {
        let a = slabs.get(k);
        if (!a) slabs.set(k, (a = []));
        a.push(t);
      }
    }
    this.env = {
      course,
      nearTurret: (x, z) => {
        let d = Infinity;
        for (const t of slabs.get(Math.floor(z / 32)) ?? []) d = Math.min(d, Math.hypot(x - t.x, z - t.z) - t.r);
        return d;
      },
      ground: groundSampler(course),
    };
    const next: Entry[] = [];
    const seen = new Set<string>();
    for (const it of items) {
      const spec = SPECS[it.asset];
      const S = this.samples.get(it.asset);
      if (!spec || !S || it.p.alabaster) continue;
      const p = it.p;
      const key = [it.asset, p.x.toFixed(2), p.y.toFixed(2), p.z.toFixed(2), p.rotY.toFixed(4), p.sx.toFixed(3), p.sy.toFixed(3), p.sz.toFixed(3), p.shear.toFixed(5)].join('|');
      seen.add(key);
      let en = this.byKey.get(key);
      if (!en) {
        en = { key, p, item: it, spec, S, B: this.turf.get(it.asset) ?? null, grown: null, job: null, live: false, near: false, uploadedNear: false, slot: { cushion: 0, drape: 0, tuft: 0 }, count: { cushion: 0, drape: 0, tuft: 0 }, dist: 0 };
        this.byKey.set(key, en);
      } else en.item = it;
      next.push(en);
    }
    // pieces the course has dropped (Endless chunks behind the rider)
    for (const [k, en] of [...this.byKey]) if (!seen.has(k)) { this.evict(en); this.byKey.delete(k); }
    this.entries = next;
    this.update();
  }
}

interface Entry {
  key: string;
  p: Placement;
  item: MossItem;
  spec: Spec;
  S: Samples;
  B: Samples | null;
  grown: Grown | null;
  /** Growth in progress, resumed each frame inside the budget. */
  job: Generator<void, Grown, void> | null;
  live: boolean;
  /** Uploaded with its clump lobes (inside `nearLod`). */
  near: boolean;
  /** Which cushion mesh its run went to when it was uploaded. */
  uploadedNear: boolean;
  slot: Record<Form, number>;
  count: Record<Form, number>;
  dist: number;
}

/** Growable float buffer (grow writes straight into typed arrays). */
class FBuf {
  a = new Float32Array(1024);
  n = 0;
  push4(x: number, y: number, z: number, w: number) {
    if (this.n + 4 > this.a.length) this.more();
    const a = this.a, n = this.n;
    a[n] = x; a[n + 1] = y; a[n + 2] = z; a[n + 3] = w;
    this.n += 4;
  }
  push16(m: ArrayLike<number>) {
    if (this.n + 16 > this.a.length) this.more();
    this.a.set(m as Float32Array, this.n);
    this.n += 16;
  }
  private more() { const b = new Float32Array(this.a.length * 2); b.set(this.a); this.a = b; }
  done() { return this.a.slice(0, this.n); }
}

interface Env {
  course: Course;
  nearTurret: (x: number, z: number) => number;
  ground: (x: number, z: number, yRef: number) => number;
}

function groundSampler(course: Course) {
  const cache = new Map<number, number>();
  return (x: number, z: number, yRef: number) => {
    const key = Math.round(x * 2) * 100003 + Math.round(z * 2);
    let g = cache.get(key);
    if (g === undefined) { g = course.heightAt(x, z, yRef); cache.set(key, g); }
    return g;
  };
}

/** Deterministic per-placement seed (world position, not build order: Endless chunks regrow identically). */
const seedOf = (p: Placement) => (Math.imul(Math.round(p.z * 8) | 0, 0x9e3779b1) ^ Math.imul(Math.round(p.x * 8) | 0, 0x85ebca6b) ^ 0x5bd1e995) >>> 0;

/** Ragged-edged threshold of a growth value: colony-scale and cushion-scale breakup. */
function colonyEdge(G: number, a: number, y: number) {
  const coarse = vnoise(a / W.colonyScale[0], y / W.colonyScale[1], 71);
  const fine = vnoise(a / 0.55, y / 0.45, 13);
  const e = G + (coarse - 0.5) * 0.42 + (fine - 0.5) * 0.24;
  return { e, mask: smooth(W.colonyEdge[0], W.colonyEdge[1], e) };
}

/**
 * How much higher (m) the capillary front climbs on a drum here: one or two asymmetric runs from
 * the foot up the shaded flank, several metres tall, broken by the stone between them.
 */
function climbOf(S: Samples, i: number, pl: Placement, tR: number, wet: number, Nw: Vector3) {
  // the flank the climb favours: the meadow side, swung up- or down-course per turret
  const sw = (hash2(Math.round(pl.z), 3, 271) - 0.5) * 1.3;
  const flank = smooth(0.35, 0.9, -Nw.x * Math.cos(sw) + Nw.z * Math.sin(sw));
  const arc = Math.atan2(-S.p[i * 3 + 2], S.p[i * 3]) * tR + (seedOf(pl) % 113);
  const lh = S.p[i * 3 + 1];
  const run = Math.max(smooth(0.4, 0.7, vnoise(arc / 2.6, 1.7, 53)) * 0.6, flank * (0.55 + 0.45 * smooth(0.3, 0.6, vnoise(arc / 1.3, lh / 2.5, 71))));
  // the branch: a narrow wandering stem (0.6-1 m wide) that leans as it climbs
  const stem = 1 - smooth(0.12, 0.3, Math.abs(vnoise((arc + lh * 0.35) / 1.4, 0.5, 61) - 0.5));
  // short lateral runs along the beds, breaking off the stem every course or two
  const bed = smooth(0.6, 0.85, vnoise(arc / 0.7, lh / 0.45, 67));
  return run * (2.2 + 3.5 * Math.max(wet, 0.4)) + stem * run * (5 + 3 * wet) + bed * run * 1.2;
}

/** Is the merlon gap `gid` (world-stable id) shedding water, and how far does its plume run? */
function gapRun(gid: number, wetTop: number) {
  const on = hash2(gid, 3, 911) < 0.3 + 0.55 * wetTop;
  const L = (0.8 + 4.2 * wetTop) * (0.3 + 0.7 * hash2(gid, 5, 911));
  const w = 0.2 + 0.32 * hash2(gid, 7, 911);
  return { on, L, w };
}

/**
 * Grow one rampart piece's cover. A generator so the work can be spread over frames: it yields every
 * `W.growSlice` samples and returns the finished instance arrays.
 */
function* grow(spec: Spec, S: Samples, B: Samples | null, it: MossItem, env: Env): Generator<void, Grown, void> {
  const acc: Record<Form, { mats: FBuf; inst: FBuf }> = { cushion: { mats: new FBuf(), inst: new FBuf() }, drape: { mats: new FBuf(), inst: new FBuf() }, tuft: { mats: new FBuf(), inst: new FBuf() } };
  const { course, ground } = env;
  const M = it.m, pl = it.p;
  const nm = new Matrix3().getNormalMatrix(M);
  const Minv = M.clone().invert();
  const lq = new Vector3();
  const rnd = mulberry32(seedOf(pl) ^ (spec.kind === 'turret' ? 0x2545f491 : 0));
  const T = spec.large ? TURRET.large : TURRET.small;
  const onWall = (x: number, z: number) => course.wallAt(z) && x > WALL_X + 0.35;
  const mat = new Matrix4();
  const eX = new Vector3(), eY = new Vector3(), eZ = new Vector3(), eT = new Vector3();
  const kidAcc = { mats: new FBuf(), inst: new FBuf() };
  let kidMode = false;
  const put = (form: Form, at: Vector3, sx: number, sy: number, sz: number, Z: Vector3, wet: number, zone: number) => {
    mat.set(
      eX.x * sx, eY.x * sy, Z.x * sz, at.x,
      eX.y * sx, eY.y * sy, Z.y * sz, at.y,
      eX.z * sx, eY.z * sy, Z.z * sz, at.z,
      0, 0, 0, 1,
    );
    const b = form === 'cushion' && kidMode ? kidAcc : acc[form];
    b.mats.push16(mat.elements);
    b.inst.push4(rnd(), wet, Math.max(Math.abs(sx), Math.abs(sy)), zone);
  };
  /** A surface instance (cushion, curtain): geometry z along the normal `n`, y up the wall rolled by `roll`. */
  const emit = (form: Form, at: Vector3, n: Vector3, roll: number, sx: number, sy: number, sz: number, wet: number, zone: number) => {
    eY.copy(UP).addScaledVector(n, -UP.dot(n));
    if (eY.lengthSq() < 1e-4) eY.set(1, 0, 0).addScaledVector(n, -n.x);
    eY.normalize();
    eX.crossVectors(eY, n).normalize();
    if (roll) {
      const c = Math.cos(roll), s = Math.sin(roll);
      eT.copy(eX).multiplyScalar(c).addScaledVector(eY, s);
      eY.multiplyScalar(c).addScaledVector(eX, -s);
      eX.copy(eT);
    }
    put(form, at, sx, sy, sz, n, wet, zone);
  };
  /** A tuft: geometry y along the growth axis, spun about it. */
  const emitTuft = (at: Vector3, growAxis: Vector3, h: number, wet: number, zone: number) => {
    eY.copy(growAxis).normalize();
    eX.set(0, 0, 1).addScaledVector(eY, -eY.z);
    if (eX.lengthSq() < 1e-4) eX.set(1, 0, 0).addScaledVector(eY, -eY.x);
    eX.normalize();
    eZ.crossVectors(eX, eY).normalize();
    const spin = rnd() * 6.283, c = Math.cos(spin), s = Math.sin(spin);
    eT.copy(eX).multiplyScalar(c).addScaledVector(eZ, -s);
    eZ.multiplyScalar(c).addScaledVector(eX, s);
    eX.copy(eT);
    put('tuft', at, h, h * (0.8 + rnd() * 0.45), h, eZ, wet, zone);
  };

  const P = new Vector3(), Nw = new Vector3();
  const lipWorld = new Vector3();
  const tR = spec.kind === 'turret' ? T.base : 0;

  // ---- cushions on the sampled masonry, wherever the growth field and its ragged colony edge say so
  for (let i = 0; i < S.n; i++) {
    if (i % W.growSlice === W.growSlice - 1) yield;
    const r0 = rnd();
    const lh = S.p[i * 3 + 1];
    P.set(S.p[i * 3], lh, S.p[i * 3 + 2]).applyMatrix4(M);
    Nw.set(S.nrm[i * 3], S.nrm[i * 3 + 1], S.nrm[i * 3 + 2]).applyMatrix3(nm).normalize();
    if (spec.kind === 'turret' && onWall(P.x, P.z)) continue;
    const g = ground(P.x + Nw.x * 1.1, P.z + Nw.z * 1.1, P.y + 3);
    const crest = talusCrest(spec, spec.kind === 'bay' ? -S.p[i * 3 + 2] : Math.atan2(-S.p[i * 3 + 2], S.p[i * 3]));
    // height above whichever is higher here: the meadow, or the soil bank banked against the foot
    const hg = Math.min(P.y - g, lh - crest);
    if (hg < -0.12) continue;
    const a = along(P.x, P.z);
    // drums stand proud in the meadow's damp air: never as dry as the stretch of curtain beside them
    const wet = spec.kind === 'turret' ? Math.max(0.5, mossProvince(P.x, P.y, P.z)) : mossProvince(P.x, P.y, P.z);
    const sun = Nw.dot(SUN);
    const shade = 1 - smooth(0.06, 0.34, sun);
    const mortar = 1 - S.face[i];
    const crev = 1 - smooth(0.1, 0.6, S.ao[i]);

    if (S.ledge[i]) {
      // up-facing ledges: the cornice lip, parapet notch floors, the turret's corbel-table lip
      const { mask } = colonyEdge(0.25 + 0.55 * wet, a, P.y);
      if (r0 < W.gain.ledge * mask * (0.4 + 0.6 * shade) * 0.6) {
        const h = W.tuftH[0] + (W.tuftH[1] - W.tuftH[0]) * rnd() * 0.6;
        emitTuft(P.clone(), UP, h, wet, 1);
        if (rnd() < 0.7) {
          const r = 0.1 + rnd() * 0.18;
          emit('cushion', P.clone().addScaledVector(UP, -0.012), UP, rnd() * 6.28, r * (1 + rnd() * 0.7), r, 0.05 + rnd() * 0.06, wet, 1);
        }
      }
      continue;
    }

    // (2) capillary surge: a ragged front, carried higher up the vertical mortar channels
    const chan = smooth(0.58, 0.86, vnoise(a / 1.6, 3.7, 5));
    const front = 0.6 + 2 * wet + 1.1 * (vnoise(a / 2.4, 1.3, 17) - 0.5) + chan * (0.8 + 2.2 * wet) + (spec.kind === 'turret' ? climbOf(S, i, pl, tR, wet, Nw) : 0);
    const base = 1 - smooth(front - 1.2, front + 0.15, hg);
    let drip = 0, band = 0, seam = 0, flank = 0;
    let vertical = chan * smooth(0.6, 1.6, hg);
    if (spec.kind === 'bay') {
      // (3) drip plumes under the merlon gaps that shed water: broad under the lip, thinning downward
      const s = -S.p[i * 3 + 2];
      const d = LIP.y - lh;
      const k0 = Math.round(s / MERLON_PITCH);
      for (let k = k0 - 1; k <= k0 + 1; k++) {
        const gs = k * MERLON_PITCH;
        lipWorld.set(LIP.x, LIP.y, -gs).applyMatrix4(M);
        const gid = Math.round(along(lipWorld.x, lipWorld.z) / MERLON_PITCH);
        const run = gapRun(gid, mossProvince(lipWorld.x, lipWorld.y, lipWorld.z));
        if (!run.on || d < -0.25) continue;
        const half = run.w * (1 - 0.6 * smooth(0, run.L, d)) + 0.12 * (vnoise(a * 2.3, P.y * 0.8, 23) - 0.5);
        const v = (1 - smooth(half * 0.55, half, Math.abs(s - gs))) * (1 - smooth(run.L * 0.5, run.L, d));
        if (v > drip) drip = v;
      }
      vertical = Math.max(vertical, drip);
      band = smooth(10.75, 11.5, lh) * (1 - smooth(12.38, 12.6, lh)) * (0.2 + 0.8 * wet);
      seam = (1 - smooth(0.2, 1.6 + 1.8 * wet, env.nearTurret(P.x, P.z))) * (1 - smooth(4 + 5 * wet, 11, hg));
    } else {
      // the drum: streaks run down from the corbel table, mottled cover creeps over the shaded courses
      const lx = S.p[i * 3], lz = S.p[i * 3 + 2];
      const arc = Math.atan2(-lz, lx) * tR + (seedOf(pl) % 97);
      const streak = smooth(0.5, 0.76, vnoise(arc / 1.15, 0.5, 29));
      const Ls = 2.5 + 7.5 * wet;
      drip = streak * (1 - smooth(Ls * 0.45, Ls, T.spring - lh)) * (0.5 + 0.5 * shade);
      vertical = Math.max(vertical, drip);
      band = smooth(T.spring - 1.3, T.spring - 0.5, lh) * (1 - smooth(T.spring - 0.05, T.spring + 0.2, lh)) * (0.25 + 0.75 * wet);
      const dWall = course.wallAt(P.z) ? WALL_X + 0.85 - P.x : Infinity;
      seam = (1 - smooth(0.2, 1.6 + 1.8 * wet, dWall)) * (1 - smooth(4 + 5 * wet, 12, hg));
      flank = shade * (0.3 + 0.5 * wet) * smooth(0.35, 0.8, vnoise(arc / 1.1, lh / 0.9, 31)) * (0.5 + 0.5 * mortar) * (1 - smooth(5, 10, hg));
    }
    let G = Math.max(base * (0.5 + 0.5 * wet), drip * (0.45 + 0.55 * wet), band * 0.8, seam * (0.45 + 0.55 * wet), flank);
    G *= 0.3 + 0.7 * shade;
    G += (crev * 0.06 + mortar * 0.05) * G;
    const { e, mask } = colonyEdge(G, a, P.y);
    const core0 = smooth(W.colonyEdge[0] + 0.05, W.colonyEdge[1] + 0.3, e);
    if (r0 >= mask * (0.85 + 0.15 * core0)) continue;

    // core of a colony: big pillows; its margin: small scattered ones
    const core = smooth(W.colonyEdge[0] + 0.05, W.colonyEdge[1] + 0.3, e);
    const high = smooth(3, 11, hg);
    const r = (W.cushionR[0] * (0.55 + 0.45 * core) + (W.cushionR[1] - W.cushionR[0]) * core ** 1.3 * (0.55 + 0.6 * rnd())) * (1 - 0.3 * high);
    let sx = r * (0.8 + rnd() * 0.45), sy = r, roll = rnd() * 6.28;
    let ratio = 0.3 + rnd() * 0.2;
    if (core > 0.7 && rnd() < 0.35 * core) {
      // the heart of a colony: a low carpet the lobes sit on, so it reads as one mass from afar
      const c = (0.09 + 0.09 * rnd()) * (1 - 0.3 * high);
      sx = c * (1 + rnd() * 0.5); sy = c * (vertical > 0.35 ? 1.3 + rnd() * 0.5 : 0.8 + rnd() * 0.4); roll = (rnd() - 0.5) * 0.5;
      ratio = 0.08 + rnd() * 0.04;
    } else if (mortar > 0.5 && rnd() < 0.8) { sx = r * (1.8 + rnd() * 1.4); sy = r * (0.38 + rnd() * 0.18); roll = (rnd() - 0.5) * 0.1; ratio *= 0.8; }
    else if (vertical > 0.35 && hg > 0.6) { sy = r * (1.25 + rnd() * 1.1); sx = r * (0.6 + rnd() * 0.3); roll = (rnd() - 0.5) * 0.5; }
    else if (band > 0.4 && band > base) { sx = r * (1.3 + rnd() * 0.8); sy = r * (0.6 + rnd() * 0.25); roll = (rnd() - 0.5) * 0.4; }
    const relief = Math.min(W.cushionRelief[1], Math.max(W.cushionRelief[0], Math.min(sx, sy) * ratio * (0.75 + 0.5 * core) + mortar * 0.01));
    const at = P.clone().addScaledVector(Nw, -W.embed * (1 - mortar * 0.8));
    const zone = drip > Math.max(base, seam) ? 1 : seam > base ? 2 : 0;
    emit('cushion', at, Nw.clone(), roll, sx, sy, relief, wet, zone);
    // the wettest hearts lie on a low, continuous mat under their lobes: no stone opens inside them
    if (core > 0.72) {
      const m = (0.16 + 0.14 * rnd()) * (1 - 0.25 * high) * (0.6 + 0.4 * core);
      const mx = m * (1 + rnd() * 0.5), my = m * (vertical > 0.35 ? 1.3 + rnd() * 0.4 : 0.8 + rnd() * 0.4);
      emit('cushion', at.clone().addScaledVector(Nw, -0.004), Nw.clone(), rnd() * 6.28, mx, my, Math.max(W.cushionRelief[0], Math.min(mx, my) * 0.09), wet, zone);
    }
    // toward a colony's heart each rooting point is a clump of overlapping lobes, so the heart reads
    // as one continuous mat (thickest in the middle) that opens into single lobes and flecks at its edge
    const kids = Math.round(core ** 1.5 * (4 + 5 * rnd()));
    if (kids) {
      const tU = UP.clone().addScaledVector(Nw, -UP.dot(Nw));
      if (tU.lengthSq() < 1e-4) tU.set(1, 0, 0);
      tU.normalize();
      const tV = new Vector3().crossVectors(Nw, tU);
      const spread = Math.max(sx, sy) * (1.3 + 0.5 * core);
      for (let k = 0; k < kids; k++) {
        const ang = rnd() * 6.283, rr = spread * Math.sqrt(rnd());
        // the clump follows its run: along the bed for joint growth, down the wall for plumes
        const ox = Math.cos(ang) * rr * (sx >= sy ? 1.4 : 0.6), oy = Math.sin(ang) * rr * (sy > sx ? 1.4 : 0.6);
        const q = at.clone().addScaledVector(tV, ox).addScaledVector(tU, oy);
        lq.copy(q).applyMatrix4(Minv);
        if (inOpening(spec, -lq.z, lq.y)) continue;
        const kr = r * (0.55 + 0.5 * rnd());
        const kx = kr * (0.8 + rnd() * 0.5), ky = kr * (0.8 + rnd() * 0.5);
        kidMode = true;
        emit('cushion', q, Nw.clone(), rnd() * 6.28, kx, ky, Math.min(W.cushionRelief[1], Math.max(W.cushionRelief[0], Math.min(kx, ky) * (0.3 + rnd() * 0.2) * (0.7 + 0.6 * core))), wet, zone);
        kidMode = false;
      }
    }
    // sedge and fern sprigs rooted in the lushest colonies, leaning out of the stone and up
    if (rnd() < 0.12 * core && hg < 4) {
      const h = W.tuftH[0] + (W.tuftH[1] - W.tuftH[0]) * rnd();
      emitTuft(P.clone().addScaledVector(Nw, relief * 0.4), Nw.clone().multiplyScalar(0.75).addScaledVector(UP, 0.65), h, wet, 0);
    }
  }

  if (spec.kind === 'bay') {
    // ---- curtains off the cornice lip: under every gap that sheds water, and a few between
    for (let k = 1; k < 28; k++) {
      for (const off of [0, 0.5]) {
        const s = (k - off) * MERLON_PITCH + (rnd() - 0.5) * 0.16;
        if (s < 0.3 || s > 23.7) continue;
        P.set(LIP.x, LIP.y, -s).applyMatrix4(M);
        const wet = mossProvince(P.x, P.y, P.z);
        const gid = Math.round(along(P.x, P.z) / MERLON_PITCH);
        const run = off ? { on: false, L: 0, w: 0 } : gapRun(gid, wet);
        const pocket = colonyEdge(0.3 + 0.6 * wet, along(P.x, P.z), 40).mask;
        const chance = run.on ? pocket * (0.5 + 0.5 * wet) : 0.1 * pocket * wet;
        if (rnd() > chance) continue;
        Nw.set(-1, 0, 0).applyMatrix3(nm).normalize();
        const [L0, L1] = W.drapeLen.cornice;
        const len = rnd() < 0.12 + 0.2 * wet ? 0.5 + (L1 - 0.5) * rnd() : 0.2 + 0.25 * rnd();
        const wid = W.drapeWidth[0] + (W.drapeWidth[1] - W.drapeWidth[0]) * rnd() ** 1.5;
        emit('drape', P.clone(), Nw.clone(), (rnd() - 0.5) * 0.08, wid, len, 1, wet, 1);
        // the same seep runs on down the corbel table and spills from its foot onto the open face,
        // where a short tapered drop reads against the blue stone instead of in the corbels' shade
        if (rnd() < 0.75) {
          const foot = new Vector3(footing(11.62) - 0.012, 11.66, -s - (rnd() - 0.5) * 0.2).applyMatrix4(M);
          const fl = rnd() < 0.15 + 0.2 * wet ? 0.45 + 0.6 * rnd() : 0.12 + 0.22 * rnd();
          emit('drape', foot, Nw.clone(), (rnd() - 0.5) * 0.1, wid * (0.6 + 0.4 * rnd()), fl, 1, wet, 1);
          const fr = 0.035 + rnd() * 0.03;
          emit('cushion', foot.clone().addScaledVector(UP, 0.03), Nw.clone(), rnd() * 6.28, fr * (1.4 + rnd()), fr, 0.015 + rnd() * 0.012, wet, 1);
        }
        // where it folds over the lip: low lobes on the trim's face and the corbel heel below it
        {
          const lip = new Vector3(LIP.trimX - 0.01, LIP.trimY[0] + 0.05 + rnd() * 0.15, -s - (rnd() - 0.5) * wid * 0.5).applyMatrix4(M);
          const r = 0.035 + rnd() * 0.035;
          emit('cushion', lip, Nw.clone(), rnd() * 6.28, r * (1.3 + rnd()), r, 0.015 + rnd() * 0.015, wet, 1);
        }
        if (rnd() < 0.3) {
          const heel = new Vector3(0.6, 12.24, -s - (rnd() - 0.5) * 0.25).applyMatrix4(M);
          const hn = new Vector3(-0.84, -0.54, 0).applyMatrix3(nm).normalize();
          const r = 0.035 + rnd() * 0.035;
          emit('cushion', heel, hn, rnd() * 6.28, r * (1.3 + rnd()), r, 0.015 + rnd() * 0.015, wet, 1);
        }
      }
    }
  } else {
    // ---- curtains pouring from the machicolation rim's lower edge, in front of the corbel arches
    const R = T.R - 0.02;
    const step = W.drapeStep / R;
    for (let th = rnd() * step; th < Math.PI * 2; th += step * (0.6 + rnd() * 0.7)) {
      const cx = Math.cos(th), cz = -Math.sin(th);
      P.set(R * cx, T.soffit - 0.01, R * cz).applyMatrix4(M);
      if (onWall(P.x, P.z)) continue;
      Nw.set(cx, 0, cz).applyMatrix3(nm).normalize();
      if (Nw.x > 0.6) continue;
      const wet = mossProvince(P.x, P.y, P.z);
      const shade = 1 - smooth(0.05, 0.4, Nw.dot(SUN));
      const { mask } = colonyEdge(0.2 + 0.7 * wet, th * T.R + (seedOf(pl) % 97), 3);
      if (rnd() > mask * mask * (0.2 + 0.5 * shade)) continue;
      const [L0, L1] = W.drapeLen.turret;
      const len = Math.min(T.soffit - T.spring + 0.3, rnd() < 0.2 * wet ? 0.5 + (L1 - 0.5) * rnd() : 0.16 + 0.24 * rnd());
      const wid = W.drapeWidth[0] + (W.drapeWidth[1] - W.drapeWidth[0]) * rnd() ** 1.5;
      emit('drape', P.clone(), Nw.clone(), (rnd() - 0.5) * 0.08, wid, len, 1, wet, 1);
      {
        const lip = new Vector3((T.R + 0.006) * cx, T.soffit + 0.05 + rnd() * 0.1, (T.R + 0.006) * cz).applyMatrix4(M);
        const r = 0.035 + rnd() * 0.035;
        emit('cushion', lip, Nw.clone(), rnd() * 6.28, r * (1.3 + rnd()), r, 0.015 + rnd() * 0.015, wet, 1);
      }
    }
  }

  // ---- the sediment bank: grass rooted over its slope, a fringe along the stone, and the moss
  //      creeping down off the masonry onto its upper lip
  if (B) {
    for (let i = 0; i < B.n; i++) {
      if (i % W.growSlice === W.growSlice - 1) yield;
      const r0 = rnd();
      P.set(B.p[i * 3], B.p[i * 3 + 1], B.p[i * 3 + 2]).applyMatrix4(M);
      if (spec.kind === 'turret' && onWall(P.x, P.z)) continue;
      // the bank is the meadow's own ground now (world/wallBank): the crease moss sits on it
      P.y = ground(P.x, P.z, P.y + 3);
      Nw.set(B.nrm[i * 3], B.nrm[i * 3 + 1], B.nrm[i * 3 + 2]).applyMatrix3(nm).normalize();
      const wet = mossProvince(P.x, P.y, P.z);
      // the bank is grass; the wall's moss reaches only a hand's breadth onto it, in the contact crease
      const contact = 1 - smooth(0.05, 0.35, B.face[i]);
      const { mask } = colonyEdge(0.2 + 0.45 * wet + 0.2 * contact, along(P.x, P.z), P.y);
      if (contact > 0.05 && r0 < contact * mask * 0.3) {
        const r = 0.1 + rnd() * 0.18 * (0.5 + 0.5 * mask);
        emit('cushion', P.clone().addScaledVector(Nw, -0.015), Nw.clone(), rnd() * 6.28, r * (1 + rnd() * 0.6), r, Math.min(W.cushionRelief[1], r * 0.42), wet, 0);
        continue;
      }
    }
  }

  const res = {} as Grown;
  for (const f of FORMS) res[f] = { mats: acc[f].mats.done(), inst: acc[f].inst.done(), main: acc[f].inst.n / 4 };
  // the clump lobes go after the main ones, so a far piece uploads only its leading run
  const c = res.cushion, km = kidAcc.mats.done(), ki = kidAcc.inst.done();
  const mats = new Float32Array(c.mats.length + km.length), inst = new Float32Array(c.inst.length + ki.length);
  mats.set(c.mats); mats.set(km, c.mats.length); inst.set(c.inst); inst.set(ki, c.inst.length);
  res.cushion = { mats, inst, main: c.main };
  return res;
}
