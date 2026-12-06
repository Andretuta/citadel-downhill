// Aerial perspective: altitude-decayed valley haze + shadow-to-sky convergence (GAME_DESIGN §1.5).
import { Fn, uniform, float, exp, max, mix, smoothstep, select, abs, length, normalize, vec3, cameraPosition, clamp } from 'three/tsl';
import { AERIAL, CITADEL_PLACEMENT } from '../../config/look';
import { skyColor } from './skyColor';

/* eslint-disable @typescript-eslint/no-explicit-any */
type N = any;

export const aerialUniforms = {
  h0: uniform(CITADEL_PLACEMENT.pos[1] + AERIAL.hazeH0Offset),
};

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
