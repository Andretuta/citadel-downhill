// Personal-best ghost: state samples at 30 Hz (GAME_DESIGN §2.9). Pure data.
export interface GhostSample { t: number; x: number; y: number; z: number; h: number }

export class GhostTrack {
  samples: GhostSample[] = [];
  private acc = 0;

  record(t: number, x: number, y: number, z: number, h: number, dt: number) {
    this.acc += dt;
    if (this.acc < 1 / 30 && this.samples.length) return;
    this.acc = 0;
    this.samples.push({ t, x, y, z, h });
  }

  at(t: number, out: { x: number; y: number; z: number }): { heading: number } | null {
    const s = this.samples;
    if (s.length < 2 || t < s[0].t || t > s[s.length - 1].t) return null;
    let lo = 0, hi = s.length - 1;
    while (hi - lo > 1) {
      const m = (lo + hi) >> 1;
      if (s[m].t <= t) lo = m; else hi = m;
    }
    const a = s[lo], b = s[hi];
    const k = (t - a.t) / Math.max(b.t - a.t, 1e-6);
    out.x = a.x + (b.x - a.x) * k;
    out.y = a.y + (b.y - a.y) * k;
    out.z = a.z + (b.z - a.z) * k;
    return { heading: a.h + (b.h - a.h) * k };
  }

  serialize(): string {
    // compact: fixed-point arrays
    return JSON.stringify(this.samples.map((s) => [Math.round(s.t * 100), Math.round(s.x * 10), Math.round(s.y * 10), Math.round(s.z * 10), Math.round(s.h * 100)]));
  }

  static parse(str: string | null): GhostTrack | null {
    if (!str) return null;
    try {
      const arr = JSON.parse(str) as number[][];
      const g = new GhostTrack();
      g.samples = arr.map(([t, x, y, z, h]) => ({ t: t / 100, x: x / 10, y: y / 10, z: z / 10, h: h / 100 }));
      return g;
    } catch {
      return null;
    }
  }
}
