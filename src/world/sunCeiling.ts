// Static sun-ceiling bake (GAME_DESIGN §1.6 "Shadows on grass").
// For every terrain texel: the height above ground below which a point is shaded by a
// static caster (wall bays, turrets, aqueducts, gates, ramps). Cliff_Basalt is never a caster.
import { SUN_DIR } from '../config/look';
import type { Course } from './Course';
import type { ShadowCaster } from './types';

const Sx = SUN_DIR[0], Sy = SUN_DIR[1], Sz = SUN_DIR[2];
const Sh = Math.hypot(Sx, Sz);

/** Cyrus–Beck: parametric interval of ray G + t*D inside a convex CCW polygon. */
function clipRay(poly: number[], gx: number, gz: number, out: [number, number]): boolean {
  let t0 = -Infinity, t1 = Infinity;
  const n = poly.length;
  for (let i = 0; i < n; i += 2) {
    const ax = poly[i], az = poly[i + 1];
    const j = (i + 2) % n;
    const ex = poly[j] - ax, ez = poly[j + 1] - az;
    const num = ex * (gz - az) - ez * (gx - ax);
    const den = ex * Sz - ez * Sx;
    if (Math.abs(den) < 1e-9) {
      if (num < 0) return false;
      continue;
    }
    const t = -num / den;
    if (den > 0) { if (t > t0) t0 = t; } else if (t < t1) t1 = t;
    if (t0 > t1) return false;
  }
  out[0] = t0; out[1] = t1;
  return true;
}

export function bakeSunCeiling(course: Course, casters: ShadowCaster[], rowLo: number, rowHi: number) {
  const hf = course.hf;
  const iv: [number, number] = [0, 0];
  for (let r = rowLo; r < rowHi; r++) for (let c = 0; c < hf.nx; c++) hf.ceil[hf.idx(c, r)] = 0;
  const zHi = hf.rowZ(rowLo), zLo = hf.rowZ(rowHi - 1);
  for (const cs of casters) {
    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
    for (let i = 0; i < cs.poly.length; i += 2) {
      minX = Math.min(minX, cs.poly[i]); maxX = Math.max(maxX, cs.poly[i]);
      minZ = Math.min(minZ, cs.poly[i + 1]); maxZ = Math.max(maxZ, cs.poly[i + 1]);
    }
    const L = ((cs.y1 - (cs.y0 - 30)) / Sy) * Sh;
    const ox = (-Sx / Sh) * L, oz = (-Sz / Sh) * L;
    const bx0 = Math.min(minX, minX + ox), bx1 = Math.max(maxX, maxX + ox);
    const bz0 = Math.min(minZ, minZ + oz), bz1 = Math.max(maxZ, maxZ + oz);
    if (bz0 > zHi || bz1 < zLo) continue;
    const c0 = Math.max(0, Math.floor(hf.xToCol(bx0))), c1 = Math.min(hf.nx - 1, Math.ceil(hf.xToCol(bx1)));
    const r0 = Math.max(rowLo, Math.floor(hf.zToRow(bz1))), r1 = Math.min(rowHi - 1, Math.ceil(hf.zToRow(bz0)));
    for (let r = r0; r <= r1; r++) {
      const gz = hf.rowZ(r);
      for (let c = c0; c <= c1; c++) {
        const gx = hf.colX(c);
        if (!clipRay(cs.poly, gx, gz, iv)) continue;
        if (iv[1] < 0) continue;
        const t0 = Math.max(iv[0], 0);
        const k = hf.idx(c, r);
        const gy = hf.h[k];
        const upper = cs.y1 - gy - t0 * Sy;
        if (upper <= 0) continue;
        const lower = cs.y0 - gy - iv[1] * Sy;
        if (lower > 2.5) continue;
        if (upper > hf.ceil[k]) hf.ceil[k] = Math.min(upper, 60);
      }
    }
  }
}
