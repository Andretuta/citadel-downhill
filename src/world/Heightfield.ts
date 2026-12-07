// Float32 terrain heights: the one sampler used by sim and GPU (GAME_DESIGN §1.6).
// Rows run toward -Z and are addressed modulo nz, so the Descent (no wrap) and the
// Endless window (ring buffer) share one code path on CPU and GPU.
// Triangulation: each cell splits along the (c,r)->(c+1,r+1) diagonal; the terrain
// mesh uses the same split so wheels sit exactly on the rendered ground.

export interface SurfaceSample {
  h: number;
  nx: number;
  ny: number;
  nz: number;
}

export class Heightfield {
  readonly nx: number;
  readonly nz: number;
  readonly cell: number;
  readonly x0: number;
  readonly z0: number;
  /** Heights (m). */
  readonly h: Float32Array;
  /** Course map RGBA8: R grass, G flowers, B line hint, A stone surface. */
  readonly map: Uint8Array;
  /** Sun ceiling: height above ground below which a point is shaded (m). */
  readonly ceil: Float32Array;
  /** Valid world-row window [rowLo, rowHi). */
  rowLo = 0;
  rowHi: number;
  /** Bumped whenever rows change; GPU uploads when it differs. */
  version = 0;
  /** Dirty world-row span [dirtyLo, dirtyHi) for partial GPU ring-buffer uploads (empty when dirtyHi <= dirtyLo). */
  dirtyLo = 0;
  dirtyHi = 0;

  /** Record that world rows [r0, r1) were modified and need GPU upload. */
  markDirty(r0: number, r1: number) {
    if (r1 <= r0) return;
    if (this.dirtyHi <= this.dirtyLo) {
      this.dirtyLo = r0;
      this.dirtyHi = r1;
    } else {
      if (r0 < this.dirtyLo) this.dirtyLo = r0;
      if (r1 > this.dirtyHi) this.dirtyHi = r1;
    }
  }

  constructor(nx: number, nz: number, cell: number, x0: number, z0: number) {
    this.nx = nx;
    this.nz = nz;
    this.cell = cell;
    this.x0 = x0;
    this.z0 = z0;
    this.h = new Float32Array(nx * nz);
    this.map = new Uint8Array(nx * nz * 4);
    this.ceil = new Float32Array(nx * nz);
    this.rowHi = nz;
  }

  /** Physical index of world column c, world row r. */
  idx(c: number, r: number) {
    const nz = this.nz;
    const pr = ((r % nz) + nz) % nz;
    const cc = c < 0 ? 0 : c >= this.nx ? this.nx - 1 : c;
    return pr * this.nx + cc;
  }
  colX(c: number) { return this.x0 + c * this.cell; }
  rowZ(r: number) { return this.z0 - r * this.cell; }
  xToCol(x: number) { return (x - this.x0) / this.cell; }
  zToRow(z: number) { return (this.z0 - z) / this.cell; }

  private clampRow(fr: number) {
    if (fr < this.rowLo) return this.rowLo;
    if (fr > this.rowHi - 1.001) return this.rowHi - 1.001;
    return fr;
  }

  heightAt(x: number, z: number): number {
    let fc = this.xToCol(x);
    const fr = this.clampRow(this.zToRow(z));
    let extra = 0;
    const maxC = this.nx - 1.001;
    if (fc < 0) { extra = fc * this.cell * 0.035; fc = 0; }
    else if (fc > maxC) { fc = maxC; }
    const c = Math.floor(fc), r = Math.floor(fr);
    const u = fc - c, v = fr - r;
    const h00 = this.h[this.idx(c, r)], h10 = this.h[this.idx(c + 1, r)];
    const h01 = this.h[this.idx(c, r + 1)], h11 = this.h[this.idx(c + 1, r + 1)];
    const hh = u >= v ? h00 + u * (h10 - h00) + v * (h11 - h10) : h00 + v * (h01 - h00) + u * (h11 - h01);
    return hh + extra;
  }

  /** Height plus the exact triangle normal. */
  sample(x: number, z: number, out: SurfaceSample): SurfaceSample {
    let fc = this.xToCol(x);
    const fr = this.clampRow(this.zToRow(z));
    const maxC = this.nx - 1.001;
    if (fc < 0) fc = 0;
    else if (fc > maxC) fc = maxC;
    const c = Math.floor(fc), r = Math.floor(fr);
    const u = fc - c, v = fr - r;
    const h00 = this.h[this.idx(c, r)], h10 = this.h[this.idx(c + 1, r)];
    const h01 = this.h[this.idx(c, r + 1)], h11 = this.h[this.idx(c + 1, r + 1)];
    let du: number, dv: number;
    if (u >= v) { du = h10 - h00; dv = h11 - h10; out.h = h00 + u * du + v * dv; }
    else { dv = h01 - h00; du = h11 - h01; out.h = h00 + v * dv + u * du; }
    // dh/dx = du / cell ; dh/dz = -dv / cell (rows run toward -Z)
    const gx = du / this.cell, gz = -dv / this.cell;
    const l = Math.sqrt(gx * gx + 1 + gz * gz);
    out.nx = -gx / l; out.ny = 1 / l; out.nz = -gz / l;
    return out;
  }

  ceilingAt(x: number, z: number): number {
    const fc = Math.min(Math.max(this.xToCol(x), 0), this.nx - 1.001);
    const fr = this.clampRow(this.zToRow(z));
    const c = Math.floor(fc), r = Math.floor(fr);
    const u = fc - c, v = fr - r;
    const a = this.ceil[this.idx(c, r)], b = this.ceil[this.idx(c + 1, r)];
    const d = this.ceil[this.idx(c, r + 1)], e = this.ceil[this.idx(c + 1, r + 1)];
    return (a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + e * u) * v;
  }

  mapAt(x: number, z: number, ch: number): number {
    const c = Math.round(this.xToCol(x)), r = Math.round(this.clampRow(this.zToRow(z)));
    return this.map[this.idx(c, r) * 4 + ch] / 255;
  }
}
