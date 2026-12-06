// The shell canopy: the sward as a volume (GAME_DESIGN §1.6).
//
// `MEADOW.shellLayers` copies of the terrain's own near lattice (1 m out to ~106 m, then the 4 m
// ring out past 200 m), stacked from the undergrowth floor to the top of the stand, drawn as ONE
// instanced call. Every layer is the exact terrain surface lifted, so the canopy can never float
// off or sink into the ground. In the fragment stage each layer cuts the cross-section of a field
// of tapering strands at its height, resolved by alpha-to-coverage on the MSAA pass:
//   - the strands lean downwind more toward their tops (wind curl ~ h^2) and bow further as a gust
//     swell rolls through;
//   - the tyre's trench lays them flat along the track and the shoulders splay them outward, so
//     the furrow is grass pressed down, not paint;
//   - colour runs from forest-black at the floor to sunlit chartreuse at the top (`canopyAt`), and
//     each 1.5-4.5 m stand is lit as a dome (`domeLight`), so the field billows.
// Strand detail is fitted to the pixel: as a cell drops under a pixel the layer turns into its
// expected coverage, so the far sward is a soft velvet with no shimmer, carried out to where the
// terrain takes over with the same colours (`shellCover`).
import { BufferGeometry, Float32BufferAttribute, Uint32BufferAttribute, InstancedBufferGeometry, Mesh, MeshBasicNodeMaterial, Vector3 } from 'three/webgpu';
import {
  Fn, uniform, attribute, instanceIndex, positionLocal, cameraPosition, vec2, vec3, vec4, float, varying, mix, max, abs, smoothstep, select, length,
  floor, fract, saturate, pow, mrt, normalize, Discard, If, dot, clamp, sin, step, floatBitsToUint, uint,
} from 'three/tsl';
import { MEADOW } from '../../config/look';
import { col } from '../tsl/palette';
import {
  WIND_DIR, windBand, meadowTone, meadowUniforms, meadowFrame, canopyAt, clumpAt, domeLight, fieldLight, fieldShadow, translucency, flowerDrift, shellCover,
  tipGlow, grazeOf, farGold, palePatch, driftPatch, tuftField, driftColor, skim, farStroke, swardGrain, hollowAt, driftHeart, nearMottle, farMass, farBloom, bloomIn,
} from '../tsl/wind';
import { hash21, vnoise2 } from '../tsl/noise';
import { sunDirNode } from '../tsl/sunVisibility';
import { farMeadowColor } from '../tsl/skyColor';
import { hazeTransmit } from '../tsl/aerial';
import { WALL_X } from '../../world/types';
import { groundVis, groundContact, type GroundShading } from './Terrain';
import { tweak } from '../../debug/tweak';

/* eslint-disable @typescript-eslint/no-explicit-any */
type N = any;

/** True where a float is NaN or +-Inf (all exponent bits set); a bit test no compiler folds away. */
const nonFinite = (x: N): N => (floatBitsToUint(x) as N).bitAnd(uint(0x7f800000)).equal(uint(0x7f800000));

/** Half-width (m) of the 1 m lattice the shells take from; beyond it the 4 m ring carries them. */
const SPLIT = 106;
const C0 = 224, S0 = 1;
const C1 = 112, S1 = 4;

function lattice() {
  const pos: number[] = [], lod: number[] = [], idx: number[] = [];
  const add = (cells: number, spacing: number, l: number, keep: (cx: number, cz: number) => boolean) => {
    const n = cells + 1;
    const base = pos.length / 3;
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      pos.push((i - cells / 2) * spacing, 0, (cells / 2 - j) * spacing);
      lod.push(l);
    }
    for (let j = 0; j < cells; j++) for (let i = 0; i < cells; i++) {
      const cx = (i + 0.5 - cells / 2) * spacing, cz = (cells / 2 - j - 0.5) * spacing;
      if (!keep(cx, cz)) continue;
      const a = base + j * n + i, b = a + 1, c = a + n, d = c + 1;
      // the terrain's own split (c,r)->(c+1,r+1), so every shell is the ground lifted exactly
      idx.push(a, b, d, a, d, c);
    }
  };
  add(C0, S0, 0, () => true);
  // the 4 m ring: everything the 1 m lattice cannot reach, with slack for the two grids' snapping
  add(C1, S1, 1, (cx, cz) => Math.max(Math.abs(cx), Math.abs(cz)) > SPLIT - 12);
  const g = new InstancedBufferGeometry();
  g.setAttribute('position', new Float32BufferAttribute(pos, 3));
  g.setAttribute('shellLod', new Float32BufferAttribute(lod, 1));
  g.setIndex(new Uint32BufferAttribute(new Uint32Array(idx), 1));
  // look-dev: ?debug=1&t.grass_shells=0 drops the canopy for frame-cost study
  g.instanceCount = MEADOW.shellLayers * tweak('grass_shells', 1);
  return g;
}

export class GrassShells {
  readonly mesh: Mesh;
  private off0 = uniform(new Vector3());
  private off1 = uniform(new Vector3());

  constructor(sh: GroundShading) {
    const geo = lattice();
    this.mesh = new Mesh(geo as unknown as BufferGeometry, this.material(sh));
    this.mesh.frustumCulled = false;
    this.mesh.name = 'meadow-shells';
    // after the terrain, before the blades
    this.mesh.renderOrder = 1;
  }

  private material(sh: GroundShading) {
    const T = sh.terrain;
    const m = new MeshBasicNodeMaterial();
    m.alphaToCoverage = true;
    const L = MEADOW.shellLayers;
    const lodA = attribute('shellLod', 'float');
    const isFar = lodA.greaterThan(0.5);
    const off: N = select(isFar, this.off1, this.off0);
    let wxz: N = positionLocal.xz.add(off.xz);
    {
      // the 4 m ring meets the retaining wall's 12.7 m step the way the terrain's coarse grids do
      const z = wxz.y;
      const lift = T.heightAt(vec2(WALL_X + 1.6, z)).sub(T.heightAt(vec2(WALL_X - 0.5, z)));
      const inStep = isFar.and(abs(wxz.x.sub(WALL_X + 1)).lessThan(S1 * 0.5 + 0.01)).and(lift.greaterThan(6));
      wxz = vec2(select(inStep, float(WALL_X - 0.02), wxz.x), z);
    }
    // layer 0 is the top of the stand (drawn first, so the layers under it are depth-rejected where it covers)
    const k = float(instanceIndex);
    const s = float(1).sub(k.div(L - 1));
    const hk = mix(float(MEADOW.shellH[0]), float(MEADOW.shellH[1]), s);
    const h = T.heightAt(wxz);
    const camD = length(vec2(wxz.x, wxz.y).sub(cameraPosition.xz));
    const cover = shellCover(camD);
    m.positionNode = vec3(wxz.x, h.add(hk.mul(cover)), wxz.y);

    // per-vertex field: tone, swell, light and contact change over metres, not centimetres
    const Nt = T.normalAt(wxz);
    const vTone: N = varying(meadowTone(wxz), 'vShellTone');
    const vGust: N = varying(windBand(wxz), 'vShellGust');
    const vLight: N = varying(fieldLight(Nt, wxz).mul(groundContact(sh, wxz)), 'vShellLight');
    const vN: N = varying(Nt, 'vShellN');
    const vS: N = varying(s, 'vShellS');
    const vH: N = varying(hk, 'vShellH');
    const vLod: N = varying(lodA, 'vShellLod');
    const vDrift: N = varying(flowerDrift(wxz), 'vShellDrift');
    const vWorld: N = varying(vec3(wxz.x, h.add(hk.mul(cover)), wxz.y), 'vShellWorld');
    const map = T.mapAt(wxz);
    // no strands grow on the stone causeway
    const grassV: N = varying(smoothstep(0.3, 0.7, map.x).mul(float(1).sub(map.w)), 'vShellGrass');

    const off0 = this.off0;
    m.colorNode = Fn(() => {
      const p: N = vWorld;
      const sL: N = vS;
      // the two lattices partition the ground exactly: the 1 m one inside SPLIT of its own centre
      const d0 = p.xz.sub(off0.xz);
      const inner = max(abs(d0.x), abs(d0.y)).lessThan(SPLIT);
      If(inner.and(vLod.greaterThan(0.5)).or(inner.not().and(vLod.lessThan(0.5))), () => { Discard(); });
      const toCam = cameraPosition.sub(p);
      const dist = length(toCam);
      If(dist.greaterThan(MEADOW.shellFade[1]).or(grassV.lessThan(0.02)), () => { Discard(); });
      const V = toCam.div(max(dist, 0.001));
      const clump: N = clumpAt(p.xz);
      const tone: N = vTone;
      const gust: N = vGust;

      // ---- the tyre's trench: strands pressed flat along the track, shoulders splayed outward
      // the walls' raggedness from the clump field already in hand (smooth, aperiodic, free)
      // (and a finer wander on top: by the stand alone the corridor's edges ran straight as a mown strip)
      const rag = clump.xz.sub(0.5).mul(MEADOW.trailRag * 2.6).add(vec2(vnoise2(p.xz.div(0.23).add(vec2(6.1, 2.7))), vnoise2(p.xz.div(0.23).add(vec2(31.4, 17.9)))).sub(0.5).mul(MEADOW.trailBite));
      const tr = sh.trail.sample(p.xz.add(rag), hash21(floor(p.xz.mul(9))).mul(6.28));
      const trench: N = tr.trench, part: N = tr.part, crease: N = tr.crease;

      // ---- the strand field this layer cuts through, sheared by wind and trail toward the top
      const sh2 = sL.mul(sL);
      const lean = float(0.1).add(gust.mul(0.34));
      const shear: N = WIND_DIR.mul(lean.mul(sh2).mul(vH).mul(1.6))
        .add(tr.push.mul(trench.mul(0.9).add(part.mul(0.35)).mul(sL).mul(0.55)));
      const q: N = p.xz.sub(shear);
      // a strand's own height: the stand's height, a tussock's spread, pressed down in the trench
      // and a little prouder on the shoulders the tyre has piled up
      // tuft-scale relief shared with the leaves: low pockets between tufts
      // A pattern lying flat in the shells foreshortens, skimmed, into horizontal bands (the tufts'
      // light and shade read as ripples on water). Standing leaves occlude one another and do not, so
      // the shells take the tufts' relief and light only where the eye looks down into the sward.
      const tuftSee = smoothstep(MEADOW.shellTuftSee[0], MEADOW.shellTuftSee[1], abs(dot(V, normalize(vN))));
      // Skimmed, near the lens, the shells are what shows in the gaps between tufts: the dark, shaded
      // interior of the sward (a mid-green bed read as flat lawn strips). Past the leaves' reach the
      // shells are the canopy itself and keep its mean.
      const gapK = float(1).sub(smoothstep(MEADOW.bedGapFar[0], MEADOW.bedGapFar[1], dist));
      const tk: N = mix(mix(float(0.72), float(MEADOW.bedGap[0]), gapK), tuftField(p.xz, dist), tuftSee);
      // the same lit flank / shaded flank the leaves take (only where tufts still resolve)
      const tuftSun = float(0.5).toVar();
      If(dist.lessThan(MEADOW.tuftFieldFar[1]), () => {
        tuftSun.assign(mix(mix(float(0.5), float(MEADOW.bedGap[1]), gapK), smoothstep(-MEADOW.tuftLitSlope, MEADOW.tuftLitSlope,
          tuftField(p.xz, dist).sub(tuftField(p.xz.add(normalize(sunDirNode.xz).mul(MEADOW.tuftLitStep)), dist))), tuftSee));
      });
      // (only a little of the tufts' relief: the leaves carry the tufts' shape; a shell stack cut to
      // tuft height showed its layer tops, edge-on near the lens, as thin horizontal strokes)
      // (read a little off the point, so the pocket's edge in the bed is ragged like the leaves' rim)
      const hol: N = hollowAt(p.xz.add(vec2(vnoise2(p.xz.div(0.11)), vnoise2(p.xz.div(0.11).add(vec2(9.3, 4.7)))).sub(0.5).mul(MEADOW.hollowRag)), dist);
      const stand = clump.y.mul(0.75).add(0.25).mul(mix(float(MEADOW.shellTuft[0]), float(MEADOW.shellTuft[1]), tk)).mul(mix(float(1), float(MEADOW.hollowBed), hol.x.mul(tuftSee)));
      // the blades carve the trench's walls; the shells only sink a little under them (pressing them
      // hard would stack each layer's edge into terraces)
      const press = float(1).sub(trench.mul(MEADOW.shellPress)).mul(part.mul(0.12).add(1));
      // pressed strands lie along the track: their cross-section stretches into a streak
      const along: N = tr.push;
      // laid strands lie along the track: their cross-section becomes a long streak of leaf
      const stretch: N = trench.mul(2.5).add(1);
      // the pixel's footprint, for fitting the strand edge to it
      const foot = dist.mul(meadowFrame.pxAngle);
      // two strand lattices at different pitches and angles, unioned: no row or grid survives
      const lattice = (pitch: number, ang: number, salt: number) => {
        const ca = Math.cos(ang), sa = Math.sin(ang);
        const g: N = vec2(q.x.mul(ca).sub(q.y.mul(sa)), q.x.mul(sa).add(q.y.mul(ca))).div(pitch);
        const id: N = floor(g);
        const f: N = fract(g);
        const r1 = hash21(id.add(salt)), r2 = hash21(id.add(vec2(17.1, 3.7 + salt))), r3 = hash21(id.add(vec2(5.3 + salt, 29.9)));
        // centres kept inside the cell so no strand is ever clipped square by its neighbour's edge
        const ctr = vec2(r1, r2).mul(0.36).add(0.32);
        const topH = stand.mul(mix(float(0.4), float(1.0), r3)).mul(press);
        const rel: N = sL.div(max(topH, 0.001));
        const dq: N = f.sub(ctr);
        const alc = vec2(along.x.mul(ca).sub(along.y.mul(sa)), along.x.mul(sa).add(along.y.mul(ca)));
        const da: N = dot(dq, alc), dcr: N = dq.x.mul(alc.y).sub(dq.y.mul(alc.x));
        const dd = length(vec2(da.div(stretch), dcr));
        const radius = float(0.3).mul(float(1).sub(pow(saturate(rel), 1.6))).mul(float(0.8).add(r1.mul(0.4)));
        const aa = clamp(foot.div(pitch), 0.03, 0.4);
        const a = smoothstep(radius.add(aa), radius.sub(aa), dd).mul(select(rel.lessThan(1), float(1), float(0)));
        return { a, rel, r2 };
      };
      const A1 = lattice(MEADOW.shellFiber, 0.52, 0);
      const A2 = lattice(MEADOW.shellFiber * 1.37, 1.93, 41.3);
      const pickB = A2.a.greaterThan(A1.a);
      const strand = max(A1.a, A2.a);
      const rel: N = select(pickB, A2.rel, A1.rel);
      const r2: N = select(pickB, A2.r2, A1.r2);
      // expected coverage of the layer when strands are sub-pixel: the share of strands still
      // standing at this height, weighted by their tapering cross-section, two lattices deep
      // each layer ends along a contour of the stand's height: eight layers, eight contour lines, which a
      // low lens sees edge-on as horizontal strokes. Jitter the layer's height by up to a layer spacing
      // per point (world-anchored, so it does not crawl) and the contours dissolve into a gradient.
      const jit = hash21(floor(p.xz.mul(MEADOW.shellJitterCells))).sub(0.5).mul(MEADOW.shellJitter / (MEADOW.shellLayers - 1));
      const sLj: N = max(sL.add(jit), 0);
      const frac = saturate(float(1).sub(sLj.div(max(stand.mul(press), 0.001))).mul(1.15));
      const one = frac.mul(frac).mul(0.5);
      const expect = float(1).sub(float(1).sub(one).mul(float(1).sub(one)));
      // discrete strands only where the eye looks down into the sward: skimming it, or once a strand
      // is under a pixel, each layer is its expected coverage, so the stack reads as velvet depth
      const graze = float(1).sub(smoothstep(0.22, 0.55, abs(dot(V, normalize(vN)))));
      const farK = max(smoothstep(MEADOW.fibreFar[0], MEADOW.fibreFar[1], dist), graze);
      // a layer is a slab of the sward, not a sheet: skimming it the eye crosses 1/|cos| as much of
      // it, so its opacity compounds (Beer-Lambert). The tips saturate the view toward the horizon.
      const mu = abs(dot(V, normalize(vN)));
      const thick = saturate(float(1).sub(pow(float(1).sub(saturate(expect)), float(1).div(max(mu, 0.06)).mul(MEADOW.shellExtinct))));
      let alpha: N = mix(strand, thick, farK);
      // near the lens the hero leaves are the canopy; the shells under them are only the dark undergrowth
      // (the upper layers come in farther out than the bed: near the lens their level tops showed between
      // the blades as flat strips, rows of leaves standing on shelves; there the blades alone are the canopy's top)
      // (not in the tyre's corridor: there the laid grass is the shells' own, and without it the furrow near
      // the lens was a smooth bare channel twice as wide as its core)
      const nearFade = smoothstep(MEADOW.shellNear[0], MEADOW.shellNear[1], dist.add(float(1).sub(sL).mul(4)).sub(sL.mul(tweak('grass_shelltop', MEADOW.shellNearTop))));
      alpha = alpha.mul(mix(nearFade, smoothstep(3, 9, dist.add(float(1).sub(sL).mul(4))), saturate(trench.add(part).mul(3))));
      // The meadow's shells hand over to the terrain's painted canopy well before their hard limit, a
      // patch at a time: run out to a crest they ended there as a darker shelf against the slope behind
      // (no brightness lift closed it; the paint and the shells' middle layers are not the same surface).
      const giveOut = dist.add(vnoise2(p.xz.div(MEADOW.fadePatch).add(vec2(9.7, 33.1))).mul(0.65).add(vnoise2(p.xz.div(MEADOW.fadePatch * 0.37).add(vec2(27.4, 5.2))).mul(0.35)).sub(0.5).mul(MEADOW.shellGiveOutJit));
      alpha = alpha.mul(float(1).sub(smoothstep(tweak('grass_give0', MEADOW.shellGiveOut[0]), tweak('grass_give1', MEADOW.shellGiveOut[1]), giveOut)));
      // the floor layer is solid undergrowth
      alpha = select(sL.lessThan(0.001), float(1), alpha.mul(grassV));
      If(alpha.lessThan(0.01), () => { Discard(); });

      // ---- colour at this height in the canopy, lit as part of its stand's dome
      const sc0 = mix(sL, sL.mul(0.6).add(rel.mul(0.4)), float(1).sub(farK));
      // (far off every layer is coloured as the canopy's upper part: seen edge-on just under a crest, the
      // lower layers' dark depth colours drew a dull line along it)
      // (and near the lens, where only the floor layer is drawn under the blades, that floor is the canopy's
      // green body, not its black roots: seen between leaves it must not read as holes)
      const sc = max(mix(sc0, max(sc0, float(MEADOW.shellFarS)), smoothstep(tweak('grass_lift0', MEADOW.shellFarLiftAt[0]), tweak('grass_lift1', MEADOW.shellFarLiftAt[1]), dist)),
        float(MEADOW.shellNearFloorS).mul(float(1).sub(smoothstep(MEADOW.shellNear[0], MEADOW.shellNear[1], dist))));
      let c: N = canopyAt(sc, tone);
      // tussocks differ: each stand and each strand a touch lighter or darker
      c = c.mul(mix(float(MEADOW.tuftVary[0]), float(MEADOW.tuftVary[1]), clump.w)).mul(mix(float(0.9), float(1.08), r2.mul(float(1).sub(farK)))).mul(mix(float(MEADOW.tuftPocketShade), float(1.04), tk))
        // the bed under a tuft's shaded flank is the dark interior the eye looks into; its lit flank only a little lifted
        .mul(mix(float(MEADOW.tuftLit[0]), mix(float(1), float(MEADOW.tuftLit[1]), 0.4), tuftSun))
        // (skimmed, the shells take only part of the hollow's shade and none of its drop: a pattern lying
        // flat in the layers showed as ruler-straight strips; the standing leaves carry the hollows)
        .mul(mix(float(1), float(MEADOW.hollowShade), hol.x.mul(mix(float(0.45), float(1), tuftSee))));
      c = c.mul(domeLight(clump, pow(sL, 1.3)));
      // gust swells and the light through thin leaves gather on the upper strands
      const up = smoothstep(0.45, 1.0, sc);
      const Vin = V.negate();
      c = c.add(col(MEADOW.gust).mul(MEADOW.gustGain).mul(gust).mul(up));
      c = c.add(translucency(Vin, gust).mul(up).mul(c.g.mul(1.6).add(0.2)));
      c = c.add(tipGlow(V, normalize(vN)).mul(up).mul(grazeOf(V, normalize(vN))).mul(0.4));
      // wildflower drifts: where the heads are too small to draw they tint the tips cream
      // near, the warmth sits on the tips; far, the heads cover whatever of the canopy the eye still sees
      const farD = smoothstep(MEADOW.driftPatchAt[0], MEADOW.driftPatchAt[1], dist);
      const sk = skim(abs(dot(V, normalize(vN))));
      const dpv: N = driftPatch(p.xz, vDrift, dist, sk);
      // near, the little warmth there is sits on the tips; far, on whatever of the canopy the eye still sees
      // (spread over every layer near the lens it washed the whole sward pale under each flower patch)
      const dp: N = dpv.x.mul(mix(up, smoothstep(0.12, 0.45, sc), farD.mul(sk)));
      // (the bed under a flowering patch's heart stands in the same warm light as its leaves)
      const patchK: N = max(max(driftHeart(p.xz, vDrift), smoothstep(MEADOW.patchLitDrift[0], MEADOW.patchLitDrift[1], vDrift).mul(MEADOW.patchLitRound)), bloomIn(p.xz, mix(float(MEADOW.flowerScatter), float(MEADOW.flowerDrift), vDrift).mul(0.86)).mul(MEADOW.bloomLit)).mul(MEADOW.heartGlow).mul(smoothstep(0.1, 0.5, sc)).mul(0.85);
      c = c.mul(mix(vec3(1, 1, 1), vec3(...MEADOW.patchLift), patchK));
      c = mix(c, max(c, col(MEADOW.patchFloor)), patchK.mul(MEADOW.patchFloorAmt).mul(smoothstep(MEADOW.patchFloorAt[0], MEADOW.patchFloorAt[1], dist)));
      c = mix(c, driftColor(dist, sk, dpv.y), dp);
      // pressed strands lie face-up in the corridor: lit, streaked along the track, with the
      // shaded undergrowth showing between them
      // laid grass lies face-up to the sky: lit green, a shade under the standing canopy
      // laid grass: lit, but a shade under the standing canopy, so the whole corridor reads as one depression
      const pressedLit = canopyAt(float(0.58).add(rel.mul(0.2)), tone).mul(mix(float(0.62), float(0.82), r2));
      // everything in the corridor, floor to brim, is laid grass (the leaves are crushed there, so the
      // shells are all that is seen: left in their own colours, their forest-black undergrowth showed as
      // a dark slot beside the track); only the tyre's own line darkens, and only to `trail`
      // only the tyre's own line is laid flat; along the shoulder the laid grass comes in irregular bites
      // with standing grass between (laid the whole shoulder's width, it read as a second, pale track)
      const bite = smoothstep(0.42, 0.7, vnoise2(p.xz.div(0.33).add(vec2(15.2, 4.1))).mul(0.65).add(vnoise2(p.xz.div(0.12).add(vec2(2.8, 11.6))).mul(0.35)));
      const laidK = smoothstep(0.04, 0.35, trench.add(part.mul(MEADOW.shoulderLaid).mul(bite)));
      c = mix(c, mix(pressedLit.mul(mix(float(0.85), float(1), smoothstep(0.0, 0.3, sL))), col(MEADOW.trail), crease.mul(MEADOW.trailDark)), laidK);
      // on the corridor floor the pressed leaves lie in streaks along the track over the dark undergrowth
      const streak = smoothstep(0.35, 0.75, vnoise2(vec2(dot(p.xz, along).mul(1.7), (p.x.mul(along.y).sub(p.z.mul(along.x))).mul(4.5))));
      const floorK = float(1).sub(smoothstep(0.0, 0.3, sL));
      c = c.mul(float(1).sub(streak.mul(0.12).mul(laidK).mul(floorK)));
      // the parted channel lies in its own walls' shade, floor to brim
      // the channel's shade lies over the laid grass beside the line; the line's own floor is already `trail`
      c = c.mul(float(1).sub(crease.mul(MEADOW.trenchShade).mul(smoothstep(0.0, 0.3, sL))));
      // the crease's lips: grass parted off the line leans away from it, so the lip leaning toward
      // the sun takes a bright rim and the one leaning away a dark one (the reference's lit band
      // beside a dark hairline)
      const lip = saturate(trench.sub(crease).mul(1.6).add(part));
      const sunSide = dot(tr.push, normalize(sunDirNode.xz));
      c = c.mul(lip.mul(sunSide).mul(MEADOW.lipLight).add(1));
      // shouldered strands catch a bright rim against the dark trench
      c = c.mul(float(1).sub(part.mul(MEADOW.shoulderShade)));
      c = farGold(c.mul(vLight), dist, sk);
      // pale patches on the tops, where the eye no longer resolves the heads and crowns they are made of
      // (far off the top layers are nearly transparent: gated to the canopy's top, the flecks never showed)
      // (the same on every layer: weighted by layer height, the flecks drew the layers' contours round each rise)
      const farK2 = smoothstep(MEADOW.patchNear[0], MEADOW.patchNear[1], dist);
      // the sward's grain where no strand is drawn any more: lit tips and the shade between stands
      const grain = swardGrain(p.xz, dist.mul(meadowFrame.pxAngle)).mul(smoothstep(MEADOW.grainFrom[0], MEADOW.grainFrom[1], dist));
      c = c.mul(float(1).add(grain.mul(MEADOW.grainAmt))).mul(farMass(p.xz, dist));
      c = mix(c, col(MEADOW.farStroke).mul(vLight), farStroke(p.xz).mul(farK2).mul(MEADOW.farStrokeAmt));
      c = mix(c, col(MEADOW.farBloom).mul(vLight), farBloom(p.xz, vDrift, dist).mul(MEADOW.farBloomAmt));
      const pp = palePatch(p.xz, vDrift).mul(farK2);
      c = mix(c, col(MEADOW.patch).mul(vLight), pow(pp, 1.5).mul(MEADOW.patchAmt));
      // sun visibility: the embankment's own shade only exists uphill of the wall line, and the
      // dynamic map only near the rider; meadow-side fragments skip what cannot touch them
      const vis = float(1).toVar();
      If(p.x.greaterThan(WALL_X + 8), () => {
        vis.assign(groundVis(sh, p, vH.add(0.02), 1));
      }).Else(() => {
        const ceil = sh.terrain.ceilingAt(p.xz);
        // (Far off the upper layers are all but clear and the eye lands on the lowest ones, which this
        // test half-shades as lying under the canopy: the middle distance went a fifth darker than the
        // painted terrain, and where it ended at a crest that showed as a shelf. There the sward is one
        // lit surface, so the layers' heights are lifted clear of the test with distance.)
        const ceilVis = smoothstep(ceil.sub(0.09), ceil.add(0.09), vH.add(0.02).add(smoothstep(tweak('grass_lift0', MEADOW.shellFarLiftAt[0]), tweak('grass_lift1', MEADOW.shellFarLiftAt[1]), dist).mul(tweak('grass_farvis', MEADOW.shellFarVis))));
        const d = p.xz.sub(sh.dyn.center.xz);
        const farD = smoothstep(sh.dyn.halfWidth * 0.62, sh.dyn.halfWidth * 0.74, max(abs(d.x), abs(d.y)));
        vis.assign(ceilVis);
        If(farD.lessThan(0.999), () => {
          vis.assign(mix(sh.dyn.visibilitySmooth(p, 1).mul(ceilVis), ceilVis, farD));
        });
      });
      // in a cast shadow the sward keeps its form, lit by the sky alone: the tops of the strands and
      // the stands' crowns see more of it than the roots and the creases
      const skyK = mix(float(MEADOW.shadeVary[0]), float(MEADOW.shadeVary[1]), clump.w.mul(0.4).add(r2.mul(0.35)).add(clump.z.mul(0.25)));
      let shade: N = fieldShadow(sL).mul(vLight.mul(0.4).add(0.6)).mul(skyK).mul(sL.mul(0.35).add(0.85)).mul(float(1).sub(crease.mul(MEADOW.trailShadeDark)));
      // here and there a tuft-top in shade catches the blue sky: sparse cool marks keep the shaded slope legible
      // small, soft-edged: a group of tips with a brighter core fading into the grass, never a flat dash
      // a flower patch in cast shadow: its white heads lit by the sky alone, one soft navy accent with a
      // brighter core (frame 08), the shaded counterpart of the cream patch in the sun
      // (only a patch's heart, and only near: far off the shaded slope stays quiet)
      // (its own measure of the heart: tied to the sunlit tint's strength it vanished when that was turned down)
      shade = mix(shade, col(MEADOW.flowerShade), vDrift.mul(smoothstep(0.12, 0.45, sc)).mul(smoothstep(MEADOW.flowerShadePool[0], MEADOW.flowerShadePool[1], vnoise2(p.xz.div(0.8).add(vec2(7.1, 2.9))).mul(0.7).add(vnoise2(p.xz.div(0.27).add(vec2(3.3, 9.6))).mul(0.3)))).mul(MEADOW.flowerShadePatch).mul(tuftSee).mul(float(1).sub(smoothstep(14, 34, dist)))
        // (never in the tyre's corridor: no flowers stand there, and under the rider's own shadow it drew blue scribbles on the track)
        .mul(float(1).sub(saturate(trench.add(part).mul(4)))));
      // Far off the shells show their middle layers (the top ones are all but clear by then), which
      // are darker than the terrain's painted canopy top: where they ended at a crest the slope beyond
      // stood a third brighter, a seam hundreds of pixels long. They ease up to the paint's value.
      const farLift = mix(float(1), float(tweak('grass_farlift', MEADOW.shellFarLift)), smoothstep(tweak('grass_lift0', MEADOW.shellFarLiftAt[0]), tweak('grass_lift1', MEADOW.shellFarLiftAt[1]), dist));
      // (and near the lens the bed under the blades is the deep green body, as the leaves' lower parts are)
      const nearBody = mix(vec3(...MEADOW.nearBodyTint).mul(mix(float(MEADOW.nearBodyClose), float(tweak('grass_nearbody', MEADOW.nearBody)), smoothstep(MEADOW.nearBodyCloseAt[0], MEADOW.nearBodyCloseAt[1], dist))), vec3(1, 1, 1), smoothstep(tweak('grass_nb0', MEADOW.nearBodyAt[0]), tweak('grass_nb1', MEADOW.nearBodyAt[1]), dist)).mul(nearMottle(p.xz, dist));
      let out: N = mix(shade, c.mul(farLift).mul(nearBody), vis);
      out = mix(farMeadowColor(Vin), out, hazeTransmit(p));
      // A non-finite colour or coverage never reaches the screen: it resolves to black. On D3D the
      // clamps in this graph swallow a NaN as 0, but Metal keeps it, and a playtest on a Mac showed a
      // black, coverage-dithered band along a far grazing crest that no D3D capture reproduces (a
      // bit-level NaN/Inf probe of every term here read clean on Windows). Such a fragment is
      // dropped, so the terrain's painted canopy under it shows instead. Two ALU ops per fragment.
      If(nonFinite(out.x).or(nonFinite(out.y)).or(nonFinite(out.z)).or(nonFinite(alpha)), () => { Discard(); });
      return vec4(out, alpha);
    })();
    m.mrtNode = mrt({ gbuf: vec4(vWorld.sub(cameraPosition), 1) });
    return m;
  }

  update(cam: Vector3) {
    (this.off0.value as Vector3).set(Math.round(cam.x / (2 * S0)) * 2 * S0, 0, Math.round(cam.z / (2 * S0)) * 2 * S0);
    (this.off1.value as Vector3).set(Math.round(cam.x / (2 * S1)) * 2 * S1, 0, Math.round(cam.z / (2 * S1)) * 2 * S1);
  }
}

