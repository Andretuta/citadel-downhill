// Allocation-free scalar and small-vector helpers shared by sim, world and render.
export const clamp = (v: number, a: number, b: number) => (v < a ? a : v > b ? b : v);
export const saturate = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v);
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
export const invLerp = (a: number, b: number, v: number) => saturate((v - a) / (b - a));
export const smoothstep = (a: number, b: number, v: number) => {
  const t = saturate((v - a) / (b - a));
  return t * t * (3 - 2 * t);
};
/** Frame-rate independent exponential approach with time constant tau (s). */
export const damp = (cur: number, target: number, tau: number, dt: number) =>
  tau <= 0 ? target : target + (cur - target) * Math.exp(-dt / tau);
/** Same but parameterised by rate (1/s). */
export const dampRate = (cur: number, target: number, rate: number, dt: number) =>
  target + (cur - target) * Math.exp(-rate * dt);
export const wrapAngle = (a: number) => {
  a = (a + Math.PI) % (Math.PI * 2);
  if (a < 0) a += Math.PI * 2;
  return a - Math.PI;
};
export const dampAngle = (cur: number, target: number, rate: number, dt: number) =>
  cur + wrapAngle(target - cur) * (1 - Math.exp(-rate * dt));
export const sign = (v: number) => (v < 0 ? -1 : 1);
export const len2 = (x: number, y: number) => Math.sqrt(x * x + y * y);
export const len3 = (x: number, y: number, z: number) => Math.sqrt(x * x + y * y + z * z);

export type V3 = { x: number; y: number; z: number };
export const v3 = (x = 0, y = 0, z = 0): V3 => ({ x, y, z });
export const v3set = (o: V3, x: number, y: number, z: number) => {
  o.x = x; o.y = y; o.z = z;
  return o;
};
export const v3copy = (o: V3, a: V3) => {
  o.x = a.x; o.y = a.y; o.z = a.z;
  return o;
};
export const v3dot = (a: V3, b: V3) => a.x * b.x + a.y * b.y + a.z * b.z;
export const v3len = (a: V3) => Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z);
export const v3norm = (a: V3) => {
  const l = Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z) || 1;
  a.x /= l; a.y /= l; a.z /= l;
  return a;
};

/** Monotone cubic (Fritsch–Carlson) interpolant over sorted xs. */
export function monotoneCubic(xs: number[], ys: number[]) {
  const n = xs.length;
  const d: number[] = [], m: number[] = new Array(n);
  for (let i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  m[0] = d[0];
  m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i];
    const s = a * a + b * b;
    if (s > 9) {
      const t = 3 / Math.sqrt(s);
      m[i] = t * a * d[i];
      m[i + 1] = t * b * d[i];
    }
  }
  return (x: number) => {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1];
    let i = 0;
    while (i < n - 2 && x > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i];
    const t = (x - xs[i]) / h;
    const t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h * m[i] + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h * m[i + 1];
  };
}

/** sRGB hex -> [r,g,b] in 0..1 display space. */
export const hexToRgb = (hex: number): [number, number, number] => [((hex >> 16) & 255) / 255, ((hex >> 8) & 255) / 255, (hex & 255) / 255];
export const srgbToLinear = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
