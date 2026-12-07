// GPU view of the world Heightfield: same Float32 heights, same triangulation, ring-addressed rows.
import { DataTexture, RedFormat, FloatType, RGBAFormat, UnsignedByteType, NearestFilter, LinearFilter, ClampToEdgeWrapping, RepeatWrapping } from 'three/webgpu';
import { Fn, uniform, textureLoad, texture, ivec2, float, floor, clamp, select, vec2, vec3, normalize, min, max } from 'three/tsl';
import type { Heightfield } from '../../world/Heightfield';

/* eslint-disable @typescript-eslint/no-explicit-any */
type N = any;

export class TerrainGPU {
  readonly heightTex: DataTexture;
  readonly ceilTex: DataTexture;
  readonly mapTex: DataTexture;
  readonly u = {
    x0: uniform(0), z0: uniform(0), cell: uniform(1), nx: uniform(1), nz: uniform(1), rowLo: uniform(0), rowHi: uniform(1),
  };
  private version = -1;
  readonly hf: Heightfield;

  constructor(hf: Heightfield) {
    this.hf = hf;
    this.heightTex = new DataTexture(hf.h, hf.nx, hf.nz, RedFormat, FloatType);
    this.ceilTex = new DataTexture(hf.ceil, hf.nx, hf.nz, RedFormat, FloatType);
    this.mapTex = new DataTexture(hf.map, hf.nx, hf.nz, RGBAFormat, UnsignedByteType);
    for (const t of [this.heightTex, this.ceilTex]) {
      t.magFilter = t.minFilter = NearestFilter;
      t.generateMipmaps = false;
      t.wrapS = t.wrapT = ClampToEdgeWrapping;
    }
    this.mapTex.magFilter = this.mapTex.minFilter = LinearFilter;
    this.mapTex.generateMipmaps = false;
    this.mapTex.wrapS = ClampToEdgeWrapping;
    this.mapTex.wrapT = RepeatWrapping;
    this.u.x0.value = hf.x0; this.u.z0.value = hf.z0; this.u.cell.value = hf.cell;
    this.u.nx.value = hf.nx; this.u.nz.value = hf.nz;
    this.sync();
  }

  sync() {
    const hf = this.hf;
    this.u.rowLo.value = hf.rowLo;
    this.u.rowHi.value = hf.rowHi;
    if (hf.version !== this.version) {
      this.version = hf.version;
      this.heightTex.needsUpdate = true;
      this.ceilTex.needsUpdate = true;
      this.mapTex.needsUpdate = true;
    }
  }

  private coords = (xz: N) => {
    const u = this.u;
    const fc = clamp(xz.x.sub(u.x0).div(u.cell), 0, u.nx.sub(1.001));
    const fr = clamp(u.z0.sub(xz.y).div(u.cell), u.rowLo, u.rowHi.sub(1.001));
    return { fc, fr };
  };

  private load(tex: DataTexture, c: N, r: N) {
    const u = this.u;
    const pr = r.sub(u.nz.mul(floor(r.div(u.nz))));
    return textureLoad(tex, ivec2(c, pr)).x;
  }

  /** Height with the exact (c,r)->(c+1,r+1) triangle split; extrapolated drop beyond the left edge. */
  heightAt = (xz: N): N => {
    const { fc, fr } = this.coords(xz);
    const c = floor(fc), r = floor(fr);
    const uu = fc.sub(c), vv = fr.sub(r);
    const h00 = this.load(this.heightTex, c, r);
    const h10 = this.load(this.heightTex, c.add(1), r);
    const h01 = this.load(this.heightTex, c, r.add(1));
    const h11 = this.load(this.heightTex, c.add(1), r.add(1));
    const a = h00.add(uu.mul(h10.sub(h00))).add(vv.mul(h11.sub(h10)));
    const b = h00.add(vv.mul(h01.sub(h00))).add(uu.mul(h11.sub(h01)));
    const h = select(uu.greaterThanEqual(vv), a, b);
    const beyond = min(xz.x.sub(this.u.x0), 0);
    return h.add(beyond.mul(0.035));
  };

  /** Smooth terrain normal from central differences (lighting "the field, not the blade"). */
  normalAt = (xz: N): N => {
    const e = float(1.0);
    const hl = this.heightAt(xz.sub(vec2(e, 0)));
    const hr = this.heightAt(xz.add(vec2(e, 0)));
    const hd = this.heightAt(xz.sub(vec2(0, e)));
    const hu = this.heightAt(xz.add(vec2(0, e)));
    return normalize(vec3(hl.sub(hr), e.mul(2), hd.sub(hu)));
  };

  /** Sun ceiling (bilinear). */
  ceilingAt = (xz: N): N => {
    const { fc, fr } = this.coords(xz);
    const c = floor(fc), r = floor(fr);
    const uu = fc.sub(c), vv = fr.sub(r);
    const a = this.load(this.ceilTex, c, r), b = this.load(this.ceilTex, c.add(1), r);
    const d = this.load(this.ceilTex, c, r.add(1)), e = this.load(this.ceilTex, c.add(1), r.add(1));
    return a.mul(float(1).sub(uu)).add(b.mul(uu)).mul(float(1).sub(vv)).add(d.mul(float(1).sub(uu)).add(e.mul(uu)).mul(vv));
  };

  /** Course map RGBA (grass, flowers, hint, stone), filtered. */
  mapAt = (xz: N): N => {
    const u = this.u;
    const fc = xz.x.sub(u.x0).div(u.cell);
    const fr = clamp(u.z0.sub(xz.y).div(u.cell), u.rowLo, u.rowHi.sub(1));
    const uvx = fc.add(0.5).div(u.nx);
    const uvy = fr.add(0.5).div(u.nz);
    const m = texture(this.mapTex, vec2(uvx, uvy));
    const outside = max(float(0).sub(fc), fc.sub(u.nx)).greaterThan(0);
    return select(outside, m.mul(0).add(vec2(1, 0).xyyy), m);
  };

  dispose() {
    this.heightTex.dispose();
    this.ceilTex.dispose();
    this.mapTex.dispose();
  }
}
