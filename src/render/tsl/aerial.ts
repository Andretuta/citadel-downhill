// Aerial perspective: altitude-decayed valley haze + shadow-to-sky convergence (GAME_DESIGN §1.5).
import { Fn, uniform, float, exp, max, mix, smoothstep, select, abs, length, normalize, vec3, cameraPosition, clamp } from 'three/tsl';
import { AERIAL, CITADEL_PLACEMENT } from '../../config/look';
import { skyColor } from './skyColor';

/* eslint-disable @typescript-eslint/no-explicit-any */
type N = any;

export const aerialUniforms = {
  h0: uniform(CITADEL_PLACEMENT.pos[1] + AERIAL.hazeH0Offset),
  /** 0 in Descent, 1 in Endless: smoothly dissolves streamed world geometry into sky mist before the 640 m load edge. */
  endlessMist: uniform(0),
};

/** 0..1 Endless distance veil (0 in Descent): dissolves streamed geometry into horizon sky mist by ~560 m. */
export const endlessVeil = Fn(([p]: [N]) => {
  const dist = length(p.sub(cameraPosition));
  const t = smoothstep(float(250), float(565), dist);
  return aerialUniforms.endlessMist.mul(t.mul(t));
});

/** Haze colour for a view direction: the sky directly behind, elevation floored at 0.5 deg. */
export const hazeColor = Fn(([dir]: [N]) => {
  const floorY = Math.sin((0.5 * Math.PI) / 180);
  const d = normalize(vec3(dir.x, max(dir.y, floorY), dir.z));
  return skyColor(d);
});

/** Transmittance through the exponential height fog along the camera ray to p. */
export const hazeTransmit = Fn(([p]: [N]) => {
  const cam = cameraPosition;
  const dist = length(p.sub(cam));
  const H0 = aerialUniforms.h0;
  const Hs = float(AERIAL.hazeHs);
  const camY = cam.y, fy = p.y;
  const dy = fy.sub(camY);
  const ec = exp(camY.sub(H0).negate().div(Hs));
  const ef = exp(fy.sub(H0).negate().div(Hs));
  // mean of exp(-(y-H0)/Hs) along the ray = Hs*(ec-ef)/dy; guard the near-horizontal case
  const safeDy = select(abs(dy).greaterThan(0.5), dy, float(0.5));
  const integ = select(abs(dy).greaterThan(0.5), Hs.mul(ec.sub(ef)).div(safeDy), ec);
  let tau = float(AERIAL.hazeBeta).mul(dist).mul(max(integ, 0));
  tau = tau.mul(smoothstep(AERIAL.hazeNear, AERIAL.hazeFar, dist));
  return max(exp(tau.negate()), AERIAL.hazeMinTransmit);
});

/**
 * Apply both aerial terms. bandWeight = bandC*1 + bandB*0.4 + bandA*0.1 (how much of the lighting
 * converges toward the sky with distance).
 */
export const applyAerial = Fn(([colIn, p, bandWeight]: [N, N, N]) => {
  const v = p.sub(cameraPosition);
  const dist = length(v);
  const dir = v.div(max(dist, 0.001));
  const sky = skyColor(dir);
  const conv = float(1).sub(exp(dist.negate().div(AERIAL.convergeDist)));
  const c1 = mix(colIn, sky, clamp(conv.mul(bandWeight), 0, 1));
  const T = hazeTransmit(p);
  return mix(hazeColor(dir), c1, T);
});

/** Aerial perspective for streamed world objects (fortress, moss, birds): applies the Endless valley mist veil. */
export const applyWorldAerial = Fn(([colIn, p, bandWeight]: [N, N, N]) => {
  const base = applyAerial(colIn, p, bandWeight);
  const dir = normalize(p.sub(cameraPosition));
  const veil = endlessVeil(p);
  return mix(base, hazeColor(dir), veil);
});

/** Aerial perspective for tall cliffs: low-lying valley mist dissolves the cliff foot without turning upper rock into sky cutouts over the Citadel. */
export const applyCliffAerial = Fn(([colIn, p, bandWeight, heightAboveFoot]: [N, N, N, N]) => {
  const base = applyAerial(colIn, p, bandWeight);
  const dir = normalize(p.sub(cameraPosition));
  const valleyBand = exp(max(heightAboveFoot, 0).negate().div(75));
  const veil = endlessVeil(p).mul(mix(float(0.35), float(1.0), valleyBand));
  return mix(base, hazeColor(dir), veil);
});
