// Wildflower meadow: GPU-instanced leaves and flowers with toroidal world-stable wrap (GAME_DESIGN §1.6).
//
// Every instanced layer is fed by a compute pass. Once per frame, per tuft, a kernel does all the
// work that belongs to the tuft: where it stands (toroidal wrap round the camera, world-stable),
// whether the lens can see it at all, the ground under it, its stand in the clump field, the gust
// swell, the trail and the bike's wake, its light and its sun-shadow at root and at tip. It writes
// six vec4s. The vertex stage then only bends a leaf: a cubic Bezier spine laid over by wind, wake
// and speed, tapered to a needle, with a rounded cross-section (each half's normal turned
// `MEADOW.bladeRound` degrees about the spine) so a leaf catches a soft cylindrical highlight
// instead of reading as card. Nothing per tuft is computed more than once.
//
// Layers: `hero` (five-segment silk leaves, densest round the lens and the bike), `blade` (the mid
// sward), `far` (single strokes over the shells out to ~150 m), and `flower` (soft five-petal
// cream and buttercup heads, gathered into wind-laid drifts). Under them all the shell canopy
// (objects/GrassShells) is the volume, so wherever leaves thin the sward is still deep.
import {
  InstancedBufferGeometry, BufferGeometry, Float32BufferAttribute, Mesh, MeshBasicNodeMaterial, Group, Vector3, DoubleSide, IndirectStorageBufferAttribute,
  type WebGPURenderer,
} from 'three/webgpu';
import {
  Fn, attribute, instanceIndex, hash, float, vec2, vec3, vec4, floor, mix, smoothstep, max, abs, normalize, cos, sin, clamp,
  varying, cameraPosition, mrt, length, dot, select, step, min, pow, sqrt, saturate, instancedArray, If, cross, sign, storage, atomicAdd, atomicStore, uint,
} from 'three/tsl';
import { MEADOW, SHADOW } from '../../config/look';
import { col } from '../tsl/palette';
import {
  fieldShadow, windBand, WIND_DIR, meadowUniforms, meadowFrame, meadowTone, fieldLight, riderCapsule, clumpAt, domeLight, canopyAt,
  translucency, flowerDrift, farGold, palePatch, driftPatch, tuftField, skim, driftHeart, hollowAt, nearMottle, farMass, farBloom, bloomIn,
} from '../tsl/wind';
import { vnoise2 } from '../tsl/noise';
import { sunDirNode } from '../tsl/sunVisibility';
import { groundVis, groundContact, type GroundShading } from './Terrain';
import { tweak } from '../../debug/tweak';

/* eslint-disable @typescript-eslint/no-explicit-any */
type N = any;

export { meadowFrame };

const fmod = (a: N, b: N) => a.sub(b.mul(floor(a.div(b))));

/**
 * `leaves` leaves sharing a root, each `segs` rows of two verts and a needle tip.
 * bladeUV = (side -1..1, t 0..1, which leaf of the fan): one attribute, so the six per-tuft
 * streams still fit WebGPU's eight vertex buffers.
 */
function leafGeometry(leaves: number, segs: number) {
  const pos: number[] = [], uvs: number[] = [], idx: number[] = [];
  for (let b = 0; b < leaves; b++) {
    const o = pos.length / 3;
    for (let i = 0; i < segs; i++) {
      const t = i / segs;
      pos.push(-1, t, 0, 1, t, 0);
      uvs.push(-1, t, b, 1, t, b);
    }
    pos.push(0, 1, 0);
    uvs.push(0, 1, b);
    for (let i = 0; i < segs - 1; i++) {
      const a = o + i * 2;
      idx.push(a, a + 1, a + 3, a, a + 3, a + 2);
    }
    const top = o + (segs - 1) * 2;
    idx.push(top, top + 1, top + 2);
  }
  const g = new InstancedBufferGeometry();
  g.setAttribute('position', new Float32BufferAttribute(pos, 3));
  g.setAttribute('bladeUV', new Float32BufferAttribute(uvs, 3));
  g.setIndex(idx);
  return g;
}

/** A five-petal head: a centre and ten rim verts, petal tips at radius 1 and the notches between them in. */
function flowerGeometry() {
  const P = 5;
  const verts: number[] = [0, 0, 0];
  const uvs: number[] = [0, 0];
  for (let i = 0; i < P * 2; i++) {
    const a = (i / (P * 2)) * Math.PI * 2;
    const r = i % 2 === 0 ? 1 : 0.84;
    verts.push(Math.cos(a) * r, Math.sin(a) * r, 1);
    uvs.push(Math.cos(a) * r, Math.sin(a) * r);
  }
  const idx: number[] = [];
  for (let i = 0; i < P * 2; i++) idx.push(0, 1 + i, 1 + ((i + 1) % (P * 2)));
  const g = new InstancedBufferGeometry();
  g.setAttribute('position', new Float32BufferAttribute(verts, 3));
  g.setAttribute('bladeUV', new Float32BufferAttribute(uvs, 2));
  g.setIndex(idx);
  return g;
}

type Kind = 'hero' | 'blade' | 'far' | 'ridge' | 'flower';
interface LayerSpec {
  kind: Kind;
  count: number;
  patch: number;
  ahead: number;
  leaves: number;
  segs: number;
  salt: number;
}

interface Layer {
  spec: LayerSpec;
  mesh: Mesh;
  compute: N;
  reset: N;
}

export class Meadow {
  readonly group = new Group();
  readonly meshes: Mesh[] = [];
  private layers: Layer[] = [];

  constructor(sh: GroundShading) {
    const specs: LayerSpec[] = [
      // the ridge ring: sparse wide tussocks from where the far strokes end out to ~190 m. They stand
      // above the shell canopy, so a distant slope carries standing grass and a hill's crest meets the
      // sky as a ragged fringe, not a ruled line. Compute-culled like every layer: only tussocks in
      // the lens are drawn.
      { kind: 'ridge', count: MEADOW.ridgeCount, patch: MEADOW.ridgePatch, ahead: MEADOW.ridgeAhead, leaves: MEADOW.ridgeBlades, segs: 2, salt: 503 },
      { kind: 'far', count: MEADOW.tuftCount, patch: MEADOW.tuftPatch, ahead: MEADOW.tuftAhead, leaves: MEADOW.farBlades, segs: 2, salt: 101 },
      { kind: 'blade', count: MEADOW.bladeCount, patch: MEADOW.bladePatch, ahead: MEADOW.bladeAhead, leaves: MEADOW.tuftBlades, segs: 3, salt: 0 },
      { kind: 'hero', count: MEADOW.heroCount, patch: MEADOW.heroPatch, ahead: MEADOW.heroAhead, leaves: MEADOW.heroBlades, segs: 5, salt: 307 },
      { kind: 'flower', count: MEADOW.flowerCount, patch: MEADOW.flowerPatch, ahead: MEADOW.flowerAhead, leaves: 1, segs: 1, salt: 211 },
    ];
    for (const L of specs) {
      // look-dev: ?debug=1&t.grass_<kind>=0..1 scales a layer's count (0 drops it) for frame-cost study
      L.count = Math.round(L.count * tweak(`grass_${L.kind}`, 1));
      if (L.count === 0) continue;
      const bufs = Array.from({ length: 6 }, () => instancedArray(L.count, 'vec4'));
      const geo = L.kind === 'flower' ? flowerGeometry() : leafGeometry(L.leaves, L.segs);
      geo.instanceCount = L.count;
      // GPU-driven draw: the pass appends only the tufts the lens can see into the front of the
      // buffers and counts them straight into this draw's indirect arguments
      // [indexCount, instanceCount, firstIndex, baseVertex, firstInstance]
      const args = new IndirectStorageBufferAttribute(new Uint32Array([geo.index!.count, 0, 0, 0, 0]), 5);
      geo.setIndirect(args);
      const argsNode: N = storage(args, 'uint', 5).toAtomic();
      const reset = Fn(() => { atomicStore(argsNode.element(1), uint(0)); })().compute(1);
      const compute = this.kernel(sh, L, bufs, argsNode).compute(L.count);
      const mat = L.kind === 'flower' ? this.flowerMaterial(L, bufs) : this.leafMaterial(L, bufs);
      const mesh = new Mesh(geo as unknown as BufferGeometry, mat);
      mesh.frustumCulled = false;
      mesh.name = `meadow-${L.kind}`;
      mesh.renderOrder = 2;
      this.group.add(mesh);
      this.meshes.push(mesh);
      this.layers.push({ spec: L, mesh, compute, reset });
    }
  }

  /**
   * The per-tuft pass. Writes, per instance:
   *  A (root.xyz, height; 0 = not drawn)   B (wake push + speed streak .xy, base lean angle, lean)
   *  C (to-camera dir .xy, half-width, tuft id)   D (tone.xyz, tuft value)
   *  E (shadow vis at root, at tip, light, gust)   F (dome, stand crease, furrow crease line, shoulder)
   * Flowers: A (head.xyz, radius)  B (drift offset .xy, centre mix, coverage)  C (to-camera .xy, -, vis)  D (colour.rgb, -).
   */
  private kernel(sh: GroundShading, L: LayerSpec, bufs: N[], argsNode: N) {
    const T = sh.terrain;
    const [bA, bB, bC, bD, bE, bF] = bufs;
    const flower = L.kind === 'flower';
    const ridge = L.kind === 'ridge';
    const far = L.kind === 'far' || ridge;
    const salt = L.salt;
    return Fn(() => {
      const i = instanceIndex;
      const fi = float(i);
      // flowers gather: every `flowerCluster` instances share one site and scatter round it
      const site = flower ? floor(fi.div(MEADOW.flowerCluster)) : fi;
      const s1 = hash(site.add(salt)), s2 = hash(site.add(salt + 7919)), s3 = hash(site.add(salt + 15731)), s4 = hash(site.add(salt + 26699));
      const h1 = hash(fi.add(salt + 3)), h2 = hash(fi.add(salt + 7922)), h3 = hash(fi.add(salt + 15737)), h4 = hash(fi.add(salt + 26711));
      const h5 = hash(fi.add(salt + 40507));
      const Lp = float(L.patch);
      const cam: N = meadowFrame.camPos;
      const c = meadowFrame.camXZ.add(meadowFrame.fwdXZ.mul(L.ahead));
      const cell = vec2(s1, s2).mul(Lp);
      let pxz: N = c.add(fmod(cell.sub(c).add(Lp.mul(0.5)), Lp)).sub(Lp.mul(0.5));
      const siteXZ = pxz;
      const edge = max(abs(pxz.x.sub(c.x)), abs(pxz.y.sub(c.y)));
      // the hero patch thins smoothly from its heart, the others only at their rim
      let fade: N = float(1).sub(smoothstep(Lp.mul(L.kind === 'hero' ? 0.3 : 0.42), Lp.mul(0.5), edge));
      if (flower) {
        // a cluster: a tight knot of heads with a few strays, never an even sprinkle
        const ang = h1.mul(Math.PI * 2);
        const rad = mix(float(MEADOW.clusterR[0]), float(MEADOW.clusterR[1]), s3).mul(sqrt(h2).mul(0.75).add(pow(h3, 5).mul(1.6)));
        pxz = pxz.add(vec2(cos(ang), sin(ang)).mul(rad));
      }
      const toCam = pxz.sub(cam.xz);
      const camDist = length(toCam);
      // (they come in one by one over a long stretch: at full number from one distance on, the ring
      // showed as a belt with an edge)
      // (and they give out at different depths in neighbouring stretches, one by one: ending together at
      // one distance, or all the way to a crest, their upper edge drew a shelf across the slope)
      const depthJit: N = vnoise2(pxz.div(MEADOW.fadePatch).add(vec2(9.7, 33.1))).mul(0.65).add(vnoise2(pxz.div(MEADOW.fadePatch * 0.37).add(vec2(27.4, 5.2))).mul(0.35)).sub(0.5);
      if (ridge) fade = fade.mul(step(h5, smoothstep(MEADOW.ridgeFade[0], MEADOW.ridgeFade[1], camDist).mul(MEADOW.ridgeDensity)))
        .mul(step(hash(fi.add(salt + 71993)), float(1).sub(smoothstep(MEADOW.ridgeFade[2], MEADOW.ridgeFade[3], camDist.add(depthJit.mul(MEADOW.ridgeFadeJit))))))
        // in stands a few metres across, with open sward between
        .mul(smoothstep(MEADOW.ridgeStand[0], MEADOW.ridgeStand[1], vnoise2(pxz.div(MEADOW.ridgeStandSize).add(vec2(18.4, 7.7))).mul(0.62).add(vnoise2(pxz.div(MEADOW.ridgeStandSize * 0.34).add(vec2(3.3, 22.1))).mul(0.38))));
      else if (far) fade = fade.mul(smoothstep(MEADOW.bladeFade[0] - 5, MEADOW.bladeFade[1] + 2, camDist.add(depthJit.mul(MEADOW.bladeFadeJit)))).mul(float(1).sub(smoothstep(MEADOW.farFade[0], MEADOW.farFade[1], camDist.add(depthJit.mul(MEADOW.farFadeJit)))));
      // (the tall blades give out a patch at a time: ending along one line 35 m out, the canopy's far edge
      // showed as a dark sward stopping against a smooth bright one)
      if (L.kind === 'blade') fade = fade.mul(float(1).sub(smoothstep(MEADOW.bladeFade[0], MEADOW.bladeFade[1], camDist.add(depthJit.mul(MEADOW.bladeFadeJit)))));
      // nothing grows into the lens: leaves within arm's reach of the camera lie down
      if (!far) fade = fade.mul(smoothstep(0.5, 1.9, camDist));
      // (flower heads keep farther off still: a head a metre from a low lens is a disc a hundred pixels
      // across, and at speed one long pale swipe)
      if (flower) fade = fade.mul(smoothstep(MEADOW.flowerLensClear[0], MEADOW.flowerLensClear[1], camDist));
      // can the lens see this tuft at all? (a cone round the view axis, generous for tall leaves near)
      const baseY = T.heightAt(pxz);
      const toP = normalize(vec3(pxz.x.sub(cam.x), baseY.add(0.2).sub(cam.y), pxz.y.sub(cam.z)));
      const inView = dot(toP, meadowFrame.camFwd).greaterThan(meadowFrame.cullCos).or(camDist.lessThan(3));
      // look-dev: ?debug=1&t.grass_nocull=1 draws every tuft regardless of the view cone
      const live = (tweak('grass_nocull', 0) ? fade.greaterThan(0.002) : inView.and(fade.greaterThan(0.002)));
      If(live, () => {
        const map = T.mapAt(pxz);
        const grass = smoothstep(0.3, 0.7, map.x).mul(float(1).sub(map.w));
        // forward-difference terrain normal: one field normal for the whole tuft
        const Nt = normalize(vec3(baseY.sub(T.heightAt(pxz.add(vec2(1, 0)))), 1, baseY.sub(T.heightAt(pxz.add(vec2(0, 1))))));
        const clump: N = clumpAt(pxz);
        const gust = windBand(pxz);
        const tone = meadowTone(pxz);
        const flutter = sin(meadowUniforms.time.mul(7).add(h1.mul(6.28))).mul(0.03);
        // the trail map: furrow behind the rear wheel (lying flat in the core, parted on the shoulders,
        // springing back over 2.9 s) and the disc a landing throws flat. Each tuft reads it a few
        // centimetres off its root so the furrow's walls are ragged, not ruled.
        const rag = vec2(vnoise2(pxz.mul(3.1)), vnoise2(pxz.mul(3.1).add(vec2(5.2, 1.3)))).sub(0.5).mul(MEADOW.trailRag * 2);
        const tr = sh.trail.sample(pxz.add(rag), h5.mul(6.28));
        const furrow = tr.trench, part = tr.part, landed = tr.landed;
        // the bike itself, this instant: blades lean radially out from the wheelbase and are swept back
        const cap = riderCapsule(pxz);
        const push = meadowFrame.riderPush.mul(float(1).sub(meadowUniforms.riderAir));
        const wake = float(1).sub(smoothstep(0.1, mix(float(0.75), float(1.35), saturate(push)), cap.dist)).mul(push);
        const wakeDir = normalize(cap.dir.sub(meadowUniforms.riderFwd.mul(0.45)));
        // between the crease's pockets the laid grass has half sprung back and arches over the line
        const laid = furrow.mul(mix(float(0.35), float(1), tr.pocket));
        // most shoulder tufts are parted outward; some lean back in across the cut and break its edge
        let pushVec: N = tr.push.mul(laid.mul(2.2).add(part.mul(0.85).mul(select(h5.greaterThan(MEADOW.shoulderInward), float(-0.9), float(1)))).add(landed.mul(1.3))).add(wakeDir.mul(wake.mul(1.1)));
        const flat = saturate(furrow.add(landed.mul(0.7)).add(wake.mul(0.3)));
        // velocity streak: tips in the lower foreground lean with the ground rushing past
        const sp = length(meadowFrame.camVel);
        const streakDir = meadowFrame.camVel.div(max(sp, 0.01)).negate();
        const fwd = meadowFrame.fwdXZ;
        const lateral = abs(toCam.x.mul(fwd.y).sub(toCam.y.mul(fwd.x)));
        const edgeW = smoothstep(2.5, 8, lateral).mul(0.6).add(0.4).mul(float(1).sub(smoothstep(12, 32, camDist)));
        const streakLen = clamp(sp.sub(10).mul(0.014).mul(meadowUniforms.flowGain), 0, 0.3).mul(edgeW);
        pushVec = pushVec.add(streakDir.mul(streakLen.mul(2.2)));
        // the crease's lips: grass parted off the line leans away from it, lit on the sun's side
        const lip = saturate(furrow.sub(tr.crease).mul(1.6).add(part));
        const sunSide = dot(tr.push, normalize(sunDirNode.xz));
        const light: N = fieldLight(Nt, pxz).mul(groundContact(sh, pxz)).mul(lip.mul(sunSide).mul(MEADOW.lipLight).add(1));
        const dc: N = normalize(toCam.negate().add(vec2(0.0001, 0)));
        const rootP: N = vec3(pxz.x, baseY, pxz.y);
        const tall = MEADOW.bladeH[1];

        if (flower) {
          // heads sit just under the top of the local stand, tucked in among the tips
          const stand = clump.y.mul(0.45).add(0.55);
          // A patch flowers from its heart: there the heads stand up through the tips and show whole, many
          // together; toward its margins they sit down among the leaves, half hidden. (All low, a patch
          // lost its light as a whole; all high, the heads hovered in a row.)
          const heartH = driftHeart(siteXZ, flowerDrift(siteXZ));
          const height: N = float(tall).mul(stand).mul(mix(float(MEADOW.flowerStand[0]), float(MEADOW.flowerStand[1]), pow(h3, mix(float(MEADOW.flowerStandSkew), float(MEADOW.flowerStandHeart), heartH)))).mul(float(1).sub(flat.mul(0.75)));
          // drifts: clusters stand only where the wind has laid seed (a third of the slope), thinner
          // where the course map says flowers are scarce
          const drift = flowerDrift(siteXZ);
          const dens = clamp(map.y.mul(1.5), 0, 1);
          // a thin scatter everywhere, thick in the drifts
          // beyond arm's reach a cluster stops resolving into heads and reads as one island of bloom
          const island = smoothstep(MEADOW.flowerIsland[0], MEADOW.flowerIsland[1], camDist);
          // the stray scatter between drifts thins out with distance, opening green gaps between islands
          // heads crowd a patch's heart and thin toward its edges
          const keepSite = step(s4, bloomIn(siteXZ, mix(float(MEADOW.flowerScatter).mul(float(1).sub(island.mul(0.45))), float(MEADOW.flowerDrift), drift).mul(dens.mul(0.35).add(0.65))).mul(MEADOW.bloomFill)
            .mul(mix(float(MEADOW.heartDensity[0]), float(MEADOW.heartDensity[1]), driftHeart(siteXZ, drift))));
          // within a cluster not every stem flowers
          // (fewer, broader heads: the reference's flowers are soft cream dabs, not a scatter of small discs)
          const keepHead = step(h5, mix(float(0.5), float(0.95), s3).mul(MEADOW.flowerKeep));
          const f2 = fade.mul(keepSite).mul(keepHead).mul(grass).mul(float(1).sub(furrow));
          const distV = length(cam.sub(rootP));
          const pxR = distV.mul(meadowFrame.pxAngle).mul(MEADOW.flowerMinPx);
          // ...its heads swell into soft florets that overlap into one mark
          // a clump has a hierarchy: a few large bright heads at its heart, smaller dimmer ones round them
          const rim = smoothstep(0.5, 0.9, sqrt(h2).mul(0.75).add(pow(h3, 5).mul(1.6)));
          const heartK = driftHeart(siteXZ, drift);
          // (at a patch's heart the heads are larger and stand closer: they overlap into a cream concentration)
          // (heads within a few metres of the lens are drawn smaller: at true size they filled twenty pixels
          // and the blur drew each into a long cream slash)
          const r = mix(float(MEADOW.flowerR[0]), float(MEADOW.flowerR[1]), pow(h4, 1.4)).mul(mix(float(MEADOW.flowerNearSize), float(1), smoothstep(2.5, 8, camDist))).mul(mix(float(1), float(MEADOW.flowerIslandGrow), island)).mul(mix(float(1.2), float(0.68), rim))
            .mul(mix(float(1), float(MEADOW.heartHead), heartK));
          // a head never shrinks below its pixel floor: it fades into the tips instead (no salt)
          // past arm's reach one head of each cluster (its lead) becomes the cluster's cushion: a soft
          // disc of florets the size of the whole cluster, drawn in the fragment stage; the rest fade
          // the first few heads of each cluster become its knots: small ragged floret discs of unequal
          // size that stay where their heads were, so a receding cluster keeps several adjacent highlights
          // with grass between them (one disc per cluster foreshortened into a smooth oval)
          // A patch is uneven: clusters at its heart keep all their knots, clusters toward its edge one or
          // two small ones, and far off only some clusters keep any (every cluster carrying the same full
          // set at the same distance ran together into one cotton belt across the meadow).
          const knotIdx = fi.sub(site.mul(MEADOW.flowerCluster));
          const knotN = mix(float(MEADOW.cushionKnotEdge), float(MEADOW.cushionKnotCount), heartK)
            .mul(mix(float(1), float(MEADOW.cushionFarKeep), smoothstep(MEADOW.cushionFarAt[0], MEADOW.cushionFarAt[1], camDist)))
            .mul(mix(float(0.5), float(1.5), s1));
          const isLead = knotIdx.lessThan(knotN.sub(0.5));
          const cushionR = mix(float(MEADOW.clusterR[0]), float(MEADOW.clusterR[1]), s3).mul(MEADOW.cushionScale).mul(mix(float(0.45), float(1), pow(h4, 1.5)))
            // far off the knots of a cluster run together, as the eye stops separating them
            .mul(mix(float(1), float(MEADOW.cushionFarGrow), smoothstep(MEADOW.cushionFarAt[0], MEADOW.cushionFarAt[1], camDist)))
            // at a patch's heart the knots are fuller and stand from a few metres out: the cream
            // centre the eye finds first, made of florets and not of paint
            .mul(mix(float(1), float(MEADOW.heartKnot), heartK));
          const leadK = select(isLead, island, float(0));
          // heads thin out one by one with distance, to none at the layer's end (kept at full number with a
          // pixel floor, they stacked at a grazing angle into a bright line where the flowers stopped)
          const farThin = step(hash(fi.add(salt + 55511)), float(1).sub(smoothstep(tweak('grass_thin0', MEADOW.flowerFarThin[0]), tweak('grass_thin1', MEADOW.flowerFarThin[1]), camDist)));
          const f2c = select(isLead, fade.mul(keepSite).mul(grass).mul(float(1).sub(furrow)).mul(farThin), f2.mul(float(1).sub(island)));
          // Past arm's reach a cluster is its few leading heads, drawn as plain solid heads: unequal (a
          // couple large, the rest small), never under a pixel or two, and standing close enough to
          // overlap. Their union is the patch: an irregular cream shape with outliers and green through
          // its edge. (One stippled disc per knot read, at every size tried, as a round cotton stamp.)
          // (a patch's heart is a metre of bloom, not one cluster: there the heads grow and spread out
          // until neighbouring clusters touch into one irregular cream centre; elsewhere the field stays sparse)
          // (very far off a heart eases back to ordinary heads: seen at a grazing angle, full hearts all merge)
          const heartFarK = heartK.mul(float(1).sub(smoothstep(MEADOW.heartFarEase[0], MEADOW.heartFarEase[1], camDist).mul(0.75)));
          const farPx = pxR.mul(mix(float(MEADOW.farHeadPx[0]), float(MEADOW.farHeadPx[1]), pow(h4, 3.2))).mul(mix(float(1), float(MEADOW.heartFarHead), heartFarK));
          const width: N = mix(max(r, pxR), max(r, farPx), leadK).mul(f2c);
          // a head a couple of pixels across is already only a speck of light: hand it to the drift's
          // cream tint on the tips well before it reaches the pixel floor (no salt)
          // (an island's florets overlap: together they stay solid, never a grey haze of half-covered specks)
          const fadeOut: N = max(smoothstep(0.8, 2.8, r.div(max(pxR, 1e-4))), island.mul(MEADOW.flowerIslandCover));
          const bend = float(0.1).add(gust.mul(0.3)).add(flutter);
          const off: N = WIND_DIR.mul(bend.mul(0.5)).add(pushVec.mul(0.3));
          // ...and gather in toward the cluster's heart
          const gxz: N = mix(pxz, siteXZ, mix(heartK.mul(MEADOW.heartPull),
            select(isLead, mix(float(MEADOW.farHeadPull), float(MEADOW.heartFarSpread), heartFarK), float(MEADOW.flowerIslandPull)), island));
          // (a knot's heads stand a little proud of the tips)
          const head: N = vec3(gxz.x.add(off.x), baseY.add(height).add(leadK.mul(farPx).mul(0.6)), gxz.y.add(off.y));
          // cream daisies; whole clusters of pale buttercup; the odd cream-gold fleck (and the pump-face line hint)
          const isCup = select(s3.lessThan(MEADOW.buttercupShare).or(h4.lessThan(0.04)), float(1), float(0));
          const isFleck = select(map.z.greaterThan(h2.mul(0.8).add(0.35)), float(1), float(0));
          let fc: N = mix(col(MEADOW.daisy), col(MEADOW.buttercup), isCup);
          // an island of florets is the warm cream-yellow of many heads and the light between them
          fc = mix(fc, col(MEADOW.flowerIslandCol), island.mul(0.75));
          fc = mix(fc, col(MEADOW.fleck), isFleck);
          // nestled in the canopy: lower heads take the grass's shade
          fc = mix(fc, col(MEADOW.flowerIslandCol), rim.mul(0.3)).mul(mix(float(MEADOW.flowerVary[0]), float(MEADOW.flowerVary[1]), h1)).mul(mix(float(1.06), float(MEADOW.flowerRimDim), rim)).mul(light.mul(0.85).add(0.15))
            // far off a head is the top of its clump in full light (near, it nestles among the blades)
            .mul(mix(float(1), float(MEADOW.farHeadBright), island));
          // shadowed with the grass it stands in (tested at its foot), so a head never goes dark over sunlit grass
          const vis: N = groundVis(sh, rootP.add(vec3(0, 0.03, 0)), float(0.2), 2);
          // a white flower in a cast shadow is lit by the blue sky alone: the blue-violet accents that
          // break the reference's shadows (frame 08). Buttercups just go dark.
          // (most shaded heads sink into the dark olive; a patch's heart keeps the cool accent)
          const shade = mix(fieldShadow(float(0.9)), mix(col(MEADOW.flowerShade).mul(mix(float(MEADOW.flowerShadeVary[0]), float(MEADOW.flowerShadeVary[1]), pow(h1, 4))), fieldShadow(float(1)).mul(1.5), isCup),
            mix(float(MEADOW.flowerShadeEdge), float(0.82), heartK));
          const outC: N = mix(shade, fc, vis);
          const centre: N = float(1).sub(smoothstep(1.2, 3.2, camDist)).mul(float(1).sub(isCup.mul(0.6)));
          If(width.greaterThan(1e-4), () => {
            const slot = (atomicAdd(argsNode.element(1), uint(1)) as N).toVar('slot');
            bA.element(slot).assign(vec4(head, width));
            // in cast shadow a patch's heart keeps its heads (one coherent cool accent), its edge loses them
            bB.element(slot).assign(vec4(off, centre, fadeOut.mul(mix(mix(float(MEADOW.flowerShadeKeep[0]), float(MEADOW.flowerShadeKeep[1]), heartK), float(1), vis))));
            bC.element(slot).assign(vec4(dc, leadK, vis));
            // D.w: the head's own stable id (the append order changes every frame)
            bD.element(slot).assign(vec4(outC, fi));
          });
        } else {
          // the stand sets the tuft's height; in the corridor the grass is pressed to the ground,
          // beside it, shouldered aside, it stands a little prouder
          // tuft-scale relief: short shaded grass in the pockets between tall lit tufts
          const tk = tuftField(pxz, camDist);
          // How much of the tuft relief this tuft's height takes, by how steeply the lens looks down on it.
          // The shell bed under the leaves flattens its own relief when skimmed (`shellTuftSee`); leaves that
          // stayed short in the pockets then sank into it, and the bed's level top showed between the rows of
          // blades as flat shelves. Both now ease out together.
          const seeK: N = smoothstep(MEADOW.shellTuftSee[0], MEADOW.shellTuftSee[1], abs(dot(normalize(cam.sub(rootP)), Nt)));
          // each tuft reads the hollow a little off its own root, so the pocket's rim is ragged: single
          // tufts stand inside its edge and gaps open outside it (a clean threshold left a smooth, bare rim)
          const hol: N = hollowAt(pxz.add(vec2(h1, h2).sub(0.5).mul(MEADOW.hollowRag)), camDist);
          // the far lip: a tuft standing just behind a hollow, as the lens sees it, is the one whose whole
          // height shows above the pocket. It stands taller and takes the light, so its tips read as the
          // grass overhanging that hollow (a lip all round hid the pocket behind its near side).
          const lipFar: N = hollowAt(pxz.add(dc.mul(MEADOW.hollowLipReach)), camDist).x.mul(float(1).sub(hol.x));
          // a few tufts stand through a hollow at full height and in full light: without them its floor
          // showed as a bare stippled patch
          const holT: N = hol.x.mul(step(float(MEADOW.hollowStray), hash(fi.add(salt + 60013))));
          // which side of its tuft this is: stepping toward the sun, the tuft field falls away on the
          // sun-facing flank (lit, 1) and rises on the far flank (in the tuft's own shade, 0). The whole
          // flank shares the light, so a tuft reads as a lit side and a dark interior before its blades do.
          const tuftSun = smoothstep(-MEADOW.tuftLitSlope, MEADOW.tuftLitSlope, tk.sub(tuftField(pxz.add(normalize(sunDirNode.xz).mul(MEADOW.tuftLitStep)), camDist)));
          // (a stand's low side keeps most of its height: at under a third, the creases between stands opened onto
          // the leaves' dark bodies and the bed, pockets twenty luma levels below the lit sward beside them)
          const stand = clump.y.mul(1 - MEADOW.standLow).add(MEADOW.standLow).mul(mix(float(MEADOW.creaseHeight), float(1), clump.z))
            // Tufts are geometry, not shading: leaves stand tall on a tuft's crown and next to nothing in
            // the pocket beside it, so a tuft hides the gap behind it and its lit tips end against the
            // dark of the next gap (evenly tall leaves gave light nothing to group on).
            .mul(mix(mix(float(MEADOW.tuftSkimH[0]), float(MEADOW.tuftSkimH[1]), tk), mix(float(MEADOW.tuftPocket[0]), float(MEADOW.tuftPocket[1]), pow(tk, MEADOW.tuftCurve)), seeK))
            // hollows: short shaded grass in the pocket, taller grass on its lip
            .mul(mix(float(1), float(MEADOW.hollowHeight), holT.mul(seeK))).mul(lipFar.mul(MEADOW.hollowLip - 1).add(1));
          // pressed leaves keep their length and lie flat along the track; shouldered ones stand proud
          // most of the corridor's tufts are crushed into the mat; a few long leaves lie on top of it
          // only the tyre's own line is crushed; the rest of the corridor leans over it
          const crushed = smoothstep(0.25, 0.7, tr.crease).mul(step(MEADOW.trailStragglers, h5));
          // the corridor's shoulders roll down into the groove (no proud rim to outline it)
          // the shoulder is bitten, not rolled: clumps along it are knocked flat and dark, with others
          // between them left standing in the light
          const biteK: N = smoothstep(0.34, 0.6, vnoise2(pxz.div(MEADOW.shoulderBite).add(vec2(51.3, 17.4))).mul(0.7).add(h3.mul(0.3))).mul(1.9).add(0.1);
          const partB: N = saturate(part.mul(biteK));
          const trenchH = float(1).sub(furrow.mul(0.22)).mul(float(1).sub(partB.mul(MEADOW.shoulderDip))).mul(float(1).sub(crushed));
          // seed stalks: here and there a tuft on a crown sends thin, nearly upright stems well above the
          // canopy, pale at the head. They are what stands in front of a cast shadow or a hollow and
          // crosses its edge; an even-topped sward can only ever meet a shadow along a smooth line.
          const stalk: N = far ? float(0) : step(float(1 - MEADOW.stalkShare), hash(fi.add(salt + 55103))).mul(smoothstep(0.3, 0.55, tk)).mul(float(1).sub(hol.x)).mul(float(1).sub(saturate(furrow.add(part))));
          const hRange = ridge ? vec2(MEADOW.ridgeH[0], MEADOW.ridgeH[1]) : far ? vec2(0.24, 0.44) : vec2(MEADOW.bladeH[0], MEADOW.bladeH[1]);
          const height: N = mix(hRange.x, hRange.y, h3).mul(stand).mul(fade).mul(grass).mul(float(1).sub(flat.mul(0.3))).mul(trenchH).mul(stalk.mul(MEADOW.stalkTall - 1).add(1));
          const halfW: N = ridge ? mix(float(MEADOW.ridgeW[0]), float(MEADOW.ridgeW[1]), h5) : far ? mix(float(0.05), float(0.085), h5) : mix(float(MEADOW.bladeW[0]), float(MEADOW.bladeW[1]), h4).mul(mix(float(1), float(MEADOW.stalkW), stalk));
          // every tuft lies over with the alpine wind: base angle and lean (the vertex stage splays the leaves)
          // neighbouring tufts of one stand lean together (a mass, not a pin-cushion), each a little its own way
          const la: N = clump.w.sub(0.5).mul(2.4).add(h2.sub(0.5).mul(0.8));
          // Half a metre of sward leans over together and shows its lit faces; the next stands nearly
          // upright and darker. (Each tuft leaning by its own random amount, a stretch of grass was an
          // even bristle of needles with no stroke the eye could follow through the motion blur.)
          const groupLean: N = far ? float(0.5) : smoothstep(0.22, 0.78, vnoise2(pxz.div(MEADOW.leanGroup).add(vec2(13.9, 44.2))).mul(0.7).add(vnoise2(pxz.div(MEADOW.leanGroup * 0.4).add(vec2(2.1, 8.8))).mul(0.3)));
          const lean: N = mix(float(MEADOW.leanRange[0]), float(MEADOW.leanRange[1]), groupLean).mul(mix(float(0.82), float(1.18), h1)).add(gust.mul(0.42)).add(flutter).mul(mix(float(1), float(MEADOW.stalkLean), stalk));
          // sun-shadow at the root and at the leaning tip: the shadow's edge cuts leaf by leaf
          const tipOff: N = WIND_DIR.mul(lean.mul(0.5)).add(pushVec.mul(0.6)).mul(height);
          const visRoot: N = groundVis(sh, rootP.add(vec3(0, 0.03, 0)), float(0.05), SHADOW.bladeTaps);
          const visTip: N = groundVis(sh, rootP.add(vec3(tipOff.x, height.mul(0.85), tipOff.y)), height.mul(0.85).add(0.02), SHADOW.bladeTaps);
          // (a far tussock eases to the sward's own lit value: darker than the slope behind, the last of
          // them drew a belt of dark flecks across it before the plain far hill)
          // A stand of far tussocks is lit as one mass: the tussocks on its sun side are the yellow-green
          // stroke the eye reads at a distance, those on its lee side the green beside it. (Each lit alike,
          // a far slope was a smooth wash with specks on it.)
          const standN = (q: N): N => vnoise2(q.div(MEADOW.ridgeStandSize).add(vec2(18.4, 7.7))).mul(0.62).add(vnoise2(q.div(MEADOW.ridgeStandSize * 0.34).add(vec2(3.3, 22.1))).mul(0.38));
          const standSun: N = ridge ? smoothstep(-0.05, 0.05, standN(pxz).sub(standN(pxz.add(normalize(sunDirNode.xz).mul(MEADOW.ridgeStandSize * 0.22))))) : float(0.5);
          const tuftV: N = (ridge ? mix(mix(float(MEADOW.ridgeVary[0]), float(MEADOW.ridgeVary[1]), pow(h4, 0.8)).mul(mix(float(MEADOW.ridgeStandLit[0]), float(MEADOW.ridgeStandLit[1]), standSun)), float(tweak('ridge_farv', MEADOW.ridgeFarV)).mul(mix(float(MEADOW.ridgeStandLit[0]), float(MEADOW.ridgeStandLit[1]), standSun)), smoothstep(MEADOW.ridgeFarAt[0], MEADOW.ridgeFarAt[1], camDist))
            : mix(float(MEADOW.tuftVary[0]), float(MEADOW.tuftVary[1]), pow(h4, 0.8))).mul(mix(float(MEADOW.tuftPocketShade), float(1.04), tk))
            .mul(mix(float(MEADOW.tuftLit[0]), float(MEADOW.tuftLit[1]), tuftSun))
            // under a flower patch's heart the grass is a darker pocket: the cream heads read against it
            // (a pale fill under them washed heads and grass into one ribbon)
            .mul(mix(float(1), float(MEADOW.heartPocket), driftHeart(pxz, flowerDrift(pxz))))
            .mul(mix(float(1), float(MEADOW.hollowShade), holT)).mul(lipFar.mul(0.22).add(1))
            .mul(ridge ? float(1) : nearMottle(pxz, camDist))
            .mul(mix(float(MEADOW.leanLit[0]), float(MEADOW.leanLit[1]), groupLean));
          If(height.greaterThan(0.003), () => {
            const slot = (atomicAdd(argsNode.element(1), uint(1)) as N).toVar('slot');
            bA.element(slot).assign(vec4(rootP, height));
            // (the lip's leaves lean out over the pocket, toward the lens: blades cross into the dark beneath them)
            bB.element(slot).assign(vec4(pushVec.add(dc.mul(lipFar.mul(MEADOW.hollowLean))), la, lean));
            bC.element(slot).assign(vec4(dc, halfW, fi));
            // D.z carries the flower drift here (the leaves never read tone.z)
            // D.z: how much warm pale light this tuft's tips take (drift glow, or a pale patch crown)
            const dr = flowerDrift(pxz);
            const skK = skim(abs(dot(normalize(cam.sub(rootP)), Nt)));
            // (and at a patch's heart the tips round the heads take the flowers' yellow-green light: the patch
            // reads as one irregular lit shape before its heads do)
            // (broken tuft by tuft, and reaching past the heart into the patch round it: the leaves between the
            // heads carry the patch's light, so it stays luminous through its gaps)
            // (the same field the flower sites stand by: all the grass of a flowering patch takes its light)
            const bloomP = mix(float(MEADOW.flowerScatter), float(MEADOW.flowerDrift), dr).mul(clamp(map.y.mul(1.5), 0, 1).mul(0.35).add(0.65));
            const patchLit = max(max(driftHeart(pxz, dr), smoothstep(MEADOW.patchLitDrift[0], MEADOW.patchLitDrift[1], dr).mul(MEADOW.patchLitRound)), bloomIn(pxz, bloomP).mul(ridge ? 0 : MEADOW.bloomLit)).mul(mix(float(0.65), float(1), h2));
            const glow = max(max(max(driftPatch(pxz, dr, camDist, skK).x, patchLit.mul(MEADOW.heartGlow)), palePatch(pxz, dr).mul(MEADOW.patchAmt).mul(smoothstep(2, 10, camDist))), max(lipFar.mul(0.7), stalk.mul(MEADOW.stalkPale)));
            // (the lit flank also takes the crest's yellow-green; the shaded one loses it)
            bD.element(slot).assign(vec4(tone.x, saturate(tone.y.add(tuftSun.sub(0.5).mul(MEADOW.tuftLitCrest)).add(lipFar.mul(0.6))), saturate(glow), tuftV));
            bE.element(slot).assign(vec4(visRoot, visTip, light, gust));
            bF.element(slot).assign(vec4(clump.x, clump.z, tr.crease, partB));
          });
        }
      });
    })();
  }

  private leafMaterial(L: LayerSpec, bufs: N[]) {
    const m = new MeshBasicNodeMaterial();
    m.side = DoubleSide;
    const [A, B, C, D, E, F] = bufs.map((b) => b.toAttribute()) as N[];
    const far = L.kind === 'far' || L.kind === 'ridge';
    const ridge = L.kind === 'ridge';
    const n = L.leaves;
    const uvA = attribute('bladeUV', 'vec3');
    const side = uvA.x, t = uvA.y;
    const bid = uvA.z;
    // the tuft's own id (the append order changes every frame; the leaves must not)
    const fi: N = C.w;
    const b1 = hash(fi.mul(7).add(bid).add(L.salt + 51001)), b2 = hash(fi.mul(7).add(bid).add(L.salt + 62017)), b3 = hash(fi.mul(7).add(bid).add(L.salt + 73009));
    const root: N = A.xyz;
    const tuftH: N = A.w;
    // fan: the first leaf is the tuft's leader, the others stand a little shorter and splay off it
    const lead = bid.lessThan(0.5);
    // No two tufts the same fan: each opens to its own width and off its own centre, its leaves stand
    // to very different heights and bend by different amounts. (An even fan repeated across the
    // foreground as one pointed V silhouette.)
    const t1 = hash(fi.mul(3).add(L.salt + 81013)), t2 = hash(fi.mul(3).add(L.salt + 92041));
    const leafH = tuftH.mul(select(lead, float(1), mix(float(MEADOW.fanH[0]), float(MEADOW.fanH[1]), b2)));
    const splay = n > 1 ? bid.sub((n - 1) / 2).add(t2.sub(0.5).mul(MEADOW.fanSkew * n)).mul(3.4 / n).mul(mix(float(MEADOW.fanOpen[0]), float(MEADOW.fanOpen[1]), t1)).add(b3.sub(0.5).mul(1.3)) : float(0);
    const la: N = B.z.add(splay);
    const cl = cos(la), sl = sin(la);
    const leanDir = vec2(WIND_DIR.x.mul(cl).sub(WIND_DIR.y.mul(sl)), WIND_DIR.x.mul(sl).add(WIND_DIR.y.mul(cl)));
    const bendV: N = leanDir.mul(B.w.mul(mix(float(MEADOW.fanBend[0]), float(MEADOW.fanBend[1]), pow(b1, 1.6)))).add(B.xy);
    // (a far tussock stands nearly upright: splayed as wide as a near tuft, each one drew a little crown on the slope)
    const bm = min(length(bendV), 1.5).mul(ridge ? MEADOW.ridgeBend : 1);
    const bd = bendV.div(max(length(bendV), 1e-4));
    const bd3 = vec3(bd.x, 0, bd.y);
    // cubic Bezier spine in the (bend, up) plane: straight from the root, curving over to the tip
    const p1 = vec2(0, 0.36);
    const p3 = vec2(sin(bm), cos(bm)).mul(float(1).sub(bm.mul(0.1)));
    const p2 = p3.sub(vec2(sin(bm.mul(1.2)), cos(bm.mul(1.2))).mul(0.34));
    const u = float(1).sub(t);
    const bz: N = p1.mul(u.mul(u).mul(t).mul(3)).add(p2.mul(u.mul(t).mul(t).mul(3))).add(p3.mul(t.mul(t).mul(t)));
    const dz: N = p1.mul(u.mul(u).mul(3)).add(p2.sub(p1).mul(u.mul(t).mul(6))).add(p3.sub(p2).mul(t.mul(t).mul(3)));
    // leaves of a tuft rise from a root a few centimetres across, not one point
    const rootSpread = n > 1 ? vec3(cos(b1.mul(6.283)), 0, sin(b1.mul(6.283))).mul(b2.mul(MEADOW.tuftRoot)) : vec3(0, 0, 0);
    const spine = root.add(rootSpread).add(bd3.mul(bz.x.mul(leafH))).add(vec3(0, bz.y.mul(leafH), 0));
    // the leaf's face: square to its bend, turned partway toward the lens so none is seen edge-on
    const dc: N = C.xy;
    const perp = vec2(bd.y.negate(), bd.x);
    const camSide = vec2(dc.y.negate(), dc.x);
    const jit = b1.sub(0.5).mul(0.9);
    const ax0 = normalize(mix(perp, camSide.mul(sign(dot(perp, camSide)).add(0.001)), 0.55));
    const ax = vec2(ax0.x.mul(cos(jit)).sub(ax0.y.mul(sin(jit))), ax0.x.mul(sin(jit)).add(ax0.y.mul(cos(jit))));
    const ax3 = vec3(ax.x, 0, ax.y);
    // needle taper; a leaf keeps to about half a pixel as it recedes, so the far sward is strokes, not shimmer
    const camD = length(cameraPosition.sub(root));
    const wLeaf = select(lead, float(1), mix(float(0.72), float(1), b3));
    const halfW: N = max(C.z.mul(wLeaf), camD.mul(meadowFrame.pxAngle).mul(ridge ? MEADOW.ridgeMinPx : far ? 0.7 : 0.45)).mul(smoothstep(0, 0.02, tuftH));
    // (and tips of different cuts: some needle-fine, some broad almost to the end)
    const prof = pow(u, mix(float(MEADOW.fanTip[0]), float(MEADOW.fanTip[1]), b3)).mul(t.mul(0.5).add(0.85));
    const wpos = spine.add(ax3.mul(side.mul(halfW).mul(prof)));
    m.positionNode = wpos;

    // rounded cross-section: the two halves' normals turned +-bladeRound about the spine
    const tan3 = normalize(bd3.mul(dz.x).add(vec3(0, dz.y, 0)).add(vec3(0, 1e-4, 0)));
    let nf: N = normalize(cross(ax3, tan3));
    const toEye = normalize(cameraPosition.sub(wpos));
    nf = nf.mul(sign(dot(nf, toEye)).add(0.001));
    const rr = (MEADOW.bladeRound * Math.PI) / 180;
    const nr = normalize(nf.mul(Math.cos(rr)).add(ax3.mul(side.mul(Math.sin(rr)))));
    const wrap = saturate(dot(nr, sunDirNode).mul(0.6).add(0.45));
    const face = mix(float(1), mix(float(0.7), float(1.22), wrap), MEADOW.bladeFace);
    // the tuft as one mass: a leaf out on the tuft's sun side is in its lit crown, one on the far
    // side or low in it is in the tuft's own shade (shared light and shade, not per-leaf glints)
    const offT = spine.sub(root).div(max(tuftH, 0.05));
    const tuftN = normalize(vec3(offT.x.mul(1.5), offT.y.mul(0.9).add(0.35), offT.z.mul(1.5)));
    const tuftLit = mix(float(MEADOW.tuftShade[0]), float(MEADOW.tuftShade[1]), smoothstep(-0.25, 0.75, dot(tuftN, sunDirNode)));

    // colour: height inside the stand decides how deep in the canopy this bit of leaf lives
    const furrow: N = F.z, part: N = F.w;
    // a pressed leaf lies face-up: it is lit along its length, not buried at the roots
    // a leaf's lower part is seen through its neighbours, i.e. as the canopy's shaded green body; the
    // forest-black floor below that is the shells' job, so no drawn leaf goes darker than `leafFloor`
    const s = max(mix(saturate(bz.y.mul(leafH).div(max(tuftH, 0.04))), t.mul(0.45).add(0.4), furrow), ridge ? mix(float(MEADOW.ridgeFloor), float(tweak('ridge_farfloor', MEADOW.ridgeFarFloor)), smoothstep(MEADOW.ridgeFarAt[0], MEADOW.ridgeFarAt[1], camD)) : float(far ? tweak('grass_farfloor', MEADOW.farLeafFloor) : MEADOW.leafFloor));
    const tone: N = D.xyz;
    const clump = vec4(F.x, 0, F.y, 0);
    // a drawn leaf reaches only part-way into the column's sunlit top: seen side-on from a low lens
    // (frame 01) the sward is body-green with its tips lit, not tip-gold all the way down
    // Near leaves differ a good deal in value, and one in ten catches the sun pale along its upper half:
    // through the motion blur an even-valued sward is fine parallel hairs, while single light strokes
    // against darker neighbours stay readable, also where they cross a cast shadow's edge.
    const lv = far ? MEADOW.leafVary : MEADOW.leafVaryNear;
    let c: N = canopyAt(s.mul(MEADOW.leafTop), tone).mul(D.w).mul(mix(float(lv[0]), float(lv[1]), pow(b3, 1.3)));
    // A tuft is lit as one thing: the leaves that splay toward the sun are its bright face, those that
    // splay away its dark flank. (Every leaf lit alike, a tuft was a bundle of equal needles.)
    if (!far) c = c.mul(mix(float(MEADOW.tuftFlank[0]), float(MEADOW.tuftFlank[1]), smoothstep(-0.7, 0.7, dot(bd, normalize(sunDirNode.xz)))));
    if (!far) c = mix(c, col(MEADOW.glint), step(float(1 - MEADOW.glintShare), hash(fi.mul(7).add(bid).add(L.salt + 99013))).mul(smoothstep(0.3, 0.9, t)).mul(MEADOW.glintAmt));
    // A far tussock stands out of the sward: a shaded body under a pale, sun-struck seed-head. Coloured
    // like the canopy behind it, it vanished into it; this way a distant slope carries visible standing
    // grass and a crest meets the sky as a ragged fringe.
    if (ridge) c = mix(c.mul(MEADOW.ridgeBody), col(MEADOW.ridgeTip), smoothstep(0.5, 0.95, t).mul(MEADOW.ridgeTipAmt));
    c = c.mul(domeLight(clump, pow(s, 1.3))).mul(face).mul(tuftLit);
    // Near the lens the sward is a deep green body with only its tips in the light (frames 01, 06):
    // lime from root to tip, pale tips and flower heads had nothing to read against, and through the
    // motion blur the whole foreground washed into one bright mass. Eases out with distance, where
    // the meadow is the luminous yellow-green of frame 11.
    // (the tips are held down as well: seen from a low lens the near sward is all tips, and at full light
    // against dark bodies every leaf stood out as its own light and dark wedge. The reference's near
    // grass is one deep green mass; a lens looking down into it sees the bodies, one looking across the tips.)
    // (the far leaves take it too, while it lasts: left at full light they stood over the body-green bed as
    // a pale sward, level with the flowering patches that should stand out of it)
    if (!ridge) c = c.mul(mix(mix(vec3(...MEADOW.nearBodyTint).mul(mix(float(MEADOW.nearBodyClose), float(tweak('grass_nearbody', MEADOW.nearBody)), smoothstep(MEADOW.nearBodyCloseAt[0], MEADOW.nearBodyCloseAt[1], camD))), mix(vec3(1, 1, 1), vec3(...MEADOW.nearBodyTint), 0.6).mul(tweak('grass_neartip', MEADOW.nearTip)), smoothstep(MEADOW.nearBodyTip[0], MEADOW.nearBodyTip[1], s)), vec3(1, 1, 1), smoothstep(tweak('grass_nb0', MEADOW.nearBodyAt[0]), tweak('grass_nb1', MEADOW.nearBodyAt[1]), camD)));
    const up = smoothstep(0.5, 1.0, s);
    // inside a wildflower drift the tips around the heads pale toward cream: a patch, not dots
    // (a patch's heart drives D.z near 0.9: there the tips are the heads' own cream)
    c = mix(c, col(MEADOW.driftGlow), D.z.mul(up).mul(far ? MEADOW.leafGlow * 0.6 : MEADOW.leafGlow));
    // (and the whole upper leaf, not only its tip, stands in that warm light: the reference's grass
    // between flower heads is a third brighter and warmer than the meadow round the patch)
    c = c.mul(mix(vec3(1, 1, 1), vec3(...MEADOW.patchLift), D.z.mul(smoothstep(0.03, 0.4, s))));
    // (and never below the patch's own yellow-green: where the meadow's broad tone ran dark under a
    // patch, a lift in proportion left the heads standing on olive grass; a floor fills those and
    // leaves the patches that were already light alone)
    c = mix(c, max(c, col(MEADOW.patchFloor)), D.z.mul(smoothstep(0.0, 0.25, s)).mul(MEADOW.patchFloorAmt)
      // (it comes in with distance: beside the lens the reference's flowering grass is a deep green, frame 01)
      .mul(smoothstep(MEADOW.patchFloorAt[0], MEADOW.patchFloorAt[1], camD)));
    const gust: N = E.w;
    const Vin = toEye.negate();
    c = c.add(col(MEADOW.gust).mul(MEADOW.gustGain).mul(gust).mul(up));
    c = c.add(translucency(Vin, gust).mul(up).mul(smoothstep(0.55, 1, t)));
    // parted grass: the pressed corridor shows its shaded undersides, the shoulders a sunlit rim
    c = mix(c, col(MEADOW.trail), furrow.mul(MEADOW.trailDark).mul(float(1).sub(t.mul(MEADOW.trailTipLit))));
    c = c.mul(float(1).sub(part.mul(MEADOW.shoulderShade))).mul(float(1).sub(furrow.mul(MEADOW.trenchShade).mul(0.6)));
    const light: N = E.z;
    // (leaves take the same lift with distance as the shell bed they stand in: left behind, they showed
    // against it as a belt of dark flecks)
    // (far leaves standing in a bloom patch are part of it: green over it they speckled the cream)
    const bloomK: N = far ? farBloom(root.xz, flowerDrift(root.xz), camD).mul(MEADOW.farBloomAmt).mul(smoothstep(0.2, 0.7, t)) : float(0);
    const lit = mix(farGold(c.mul(light), camD, skim(abs(toEye.y))).mul(farMass(root.xz, camD)), col(MEADOW.farBloom).mul(light), bloomK).mul(mix(float(1), float(tweak('grass_farlift', MEADOW.shellFarLift)), smoothstep(tweak('grass_lift0', MEADOW.shellFarLiftAt[0]), tweak('grass_lift1', MEADOW.shellFarLiftAt[1]), camD)));
    // in a cast shadow a leaf keeps its form, lit by the sky alone: tufts differ, and the half of
    // the leaf turned up to the sky is the lighter one
    const skyK = mix(float(MEADOW.shadeVary[0]), float(MEADOW.shadeVary[1]), saturate(b3.mul(0.5).add(saturate(D.w.sub(MEADOW.tuftVary[0]).div(MEADOW.tuftVary[1] - MEADOW.tuftVary[0])).mul(0.5))));
    const skyUp = saturate(nr.y.mul(0.5).add(0.5));
    // (the tyre's line stays a darker line in cast shadow too)
    let shade: N = fieldShadow(s).mul(light.mul(0.4).add(0.6)).mul(skyK).mul(skyUp.mul(0.4).add(0.8)).mul(float(1).sub(furrow.mul(MEADOW.trailShadeDark)));
    // a few tufts' tips in shade catch the blue sky (frame 08): groups of cool tips on the dark floor
    // look-dev: ?debug=1&t.grass_novis=1 lights every leaf as if in open sun
    const vis: N = tweak('grass_novis', 0) ? float(1) : mix(E.x, E.y, smoothstep(0.1, 0.9, s));
    const vCol: N = varying(mix(shade, lit, vis), 'vLeafCol');
    const vWorld: N = varying(wpos, 'vLeafWorld');
    m.colorNode = vCol;
    m.mrtNode = mrt({ gbuf: vec4(vWorld.sub(cameraPosition), 1) });
    return m;
  }

  private flowerMaterial(_L: LayerSpec, bufs: N[]) {
    const m = new MeshBasicNodeMaterial();
    m.side = DoubleSide;
    // soft petal rims, resolved by the MSAA samples: a blossom, not a cut-out star
    m.alphaToCoverage = true;
    const [A, B, C, D] = bufs.map((b) => b.toAttribute()) as N[];
    const fiF: N = D.w;
    const cushion: N = C.z;
    const uvA = attribute('bladeUV', 'vec2');
    const head: N = A.xyz;
    const width: N = A.w;
    const dc: N = C.xy;
    // head tilted 55% toward the camera
    const up = vec3(0, 1, 0);
    const toC = normalize(vec3(dc.x, 0.0, dc.y));
    // heads face mostly up, some tipped toward the lens: broad low marks, not a field of discs
    // a single head lies mostly face-up; a knot is a clump of heads on stems of different heights,
    // so from the side it has height: it turns to the lens (laid flat on the canopy, the knots and
    // patches of a skimmed slope squashed into parallel streaks)
    // (each tipped its own way, not all toward the lens: the same flat oval repeated at one angle read as stamped discs)
    const ta = hash(fiF.add(523)).mul(6.283);
    const tiltDir = normalize(toC.add(vec3(cos(ta), 0, sin(ta)).mul(MEADOW.flowerTiltSpread)));
    const nrm = normalize(mix(up, tiltDir, mix(mix(float(MEADOW.flowerTiltMin), float(MEADOW.flowerTilt), pow(hash(fiF.add(911)), MEADOW.flowerTiltSkew)), mix(float(0.3), float(1.9), hash(fiF.add(733))).mul(MEADOW.cushionTilt), cushion)));
    const ax1 = normalize(vec3(dc.y.negate(), 0, dc.x));
    const ax2 = normalize(nrm.cross(ax1));
    const wpos = head.add(ax1.mul(uvA.x).add(ax2.mul(uvA.y)).mul(width));
    m.positionNode = wpos;
    // a soft golden eye near the lens, petals paling to the rim (resolved per pixel)
    const vPetal: N = varying(D.xyz, 'vFlowerCol');
    const vEye: N = varying(col(MEADOW.daisyCenter).mul(C.w.mul(0.8).add(0.2)), 'vFlowerEye');
    const vR: N = varying(length(uvA), 'vFlowerR');
    const vCentre: N = varying(B.z, 'vFlowerCentre');
    // a head in cast shadow is a soft dim accent, not a hard disc
    // (a knot in shade all but vanishes: the shaded slope stays quiet)
    const vCover: N = varying(B.w.mul(mix(mix(float(MEADOW.headShadeCover), float(MEADOW.cushionShadeCover), C.z), float(1), C.w)), 'vFlowerCover');
    const vCushion: N = varying(cushion, 'vFlowerCushion');
    const vLightF: N = varying(C.w.mul(0.75).add(0.25), 'vFlowerLight');
    const vUV: N = varying(uvA, 'vFlowerUV');
    const vSeed: N = varying(hash(fiF.add(17)).mul(40), 'vFlowerSeed');
    const vWorld: N = varying(wpos, 'vFlowerWorld');
    m.colorNode = Fn(() => {
      const rr: N = vR;
      // Only the middle of a sunlit head reaches cream; the rest of its face takes the pale green of the
      // tips round it and thins out at the rim. (White to the edge, neighbouring heads joined into one
      // white band across the slope; the reference's heads are a bright centre in a soft yellow-green dab.)
      const sunK: N = saturate(vLightF.sub(0.25).div(0.75));
      const faceK: N = smoothstep(MEADOW.flowerFaceAt[0], MEADOW.flowerFaceAt[1], rr).mul(sunK);
      const face: N = mix(vPetal, vPetal.mul(col(MEADOW.flowerFace).div(col(MEADOW.daisy))), faceK);
      const c: N = mix(face.mul(rr.mul(0.1).add(0.93)), vEye, float(1).sub(smoothstep(0.14, 0.26, rr)).mul(vCentre));
      // a head shrinking toward a pixel dissolves through the MSAA samples instead of becoming a speck
      const aHead: N = (float(1).sub(smoothstep(0.5, 1.0, rr)).mul(vCover).mul(float(1).sub(faceK.mul(MEADOW.flowerFaceThin)))) as N;
      // the cushion: a knot of florets packed in an irregular outline, warm light between them
      const uvc: N = vUV;
      const g: N = uvc.mul(MEADOW.cushionFlorets).add(vSeed);
      const id: N = floor(g);
      const fr: N = g.sub(id);
      const jx: N = hash(id.x.mul(57.1).add(id.y.mul(113.3)).add(vSeed)), jy = hash(id.x.mul(91.7).add(id.y.mul(31.9)).add(vSeed));
      const dd: N = length(fr.sub(vec2(jx, jy).mul(0.4).add(0.3)));
      const floret: N = smoothstep(0.4, 0.2, dd).mul(step(hash(id.x.mul(13.7).add(id.y.mul(71.1)).add(vSeed.mul(3))), 0.72));
      // not one disc: a few uneven highlights (sub-knots of bloom) with grass showing through the
      // middle and breaking the rim, so no outline can be traced as a single object
      const knots: N = smoothstep(MEADOW.cushionKnots[0], MEADOW.cushionKnots[1], vnoise2(uvc.mul(2.1).add(vSeed)).mul(0.65).add(vnoise2(uvc.mul(4.3).add(vSeed.mul(1.7))).mul(0.35)));
      const ragged = rr.add(vnoise2(uvc.mul(2.9).add(vSeed.add(5))).sub(0.5).mul(0.7));
      const outline = float(1).sub(smoothstep(0.35, 0.9, ragged));
      const cC: N = mix(col(MEADOW.flowerIslandCol).mul(vLightF), vPetal.mul(1.08), floret);
      // in shade a cushion all but vanishes into the dark grass, as single heads do
      // in shade the warm light between florets is gone; the florets themselves stay, sky-blue
      const aC: N = outline.mul(knots).mul(mix(float(MEADOW.cushionGlow).mul(max(vLightF.mul(1.33).sub(0.33), 0)), float(1), floret)).mul(vCover);
      const stipple: N = vCushion.mul(MEADOW.cushionStipple);
      // a far head is a solid cream mark, not a soft-rimmed daisy
      // (ragged, lopsided: a knot of petals, never a coin)
      const lob: N = rr.mul(mix(float(0.85), float(1.35), vnoise2(vUV.mul(1.4).add(vSeed)))).add(vnoise2(vUV.mul(3.1).add(vSeed.mul(1.9))).sub(0.5).mul(0.5));
      const aFar: N = float(1).sub(smoothstep(0.55, 0.85, lob)).mul(vCover).mul(float(1).sub(faceK.mul(MEADOW.flowerFaceThin)));
      const aOut: N = mix(mix(aHead, aFar, vCushion), aC, stipple);
      return vec4(mix(c, cC, stipple), aOut);
    })();
    m.mrtNode = mrt({ gbuf: vec4(vWorld.sub(cameraPosition), 1) });
    return m;
  }

  /**
   * @param push 0..1.3, how hard the bike is working the grass (speed, carve lean).
   */
  update(cam: Vector3, fwdX: number, fwdZ: number, rider: Vector3, riderSpeed: number, push: number, camVelX: number, camVelZ: number, fovDeg = 50, viewportH = 1080,
    camFwd?: Vector3, aspect = 16 / 9) {
    meadowFrame.tanHalfFov.value = Math.tan((fovDeg * Math.PI) / 360);
    meadowFrame.pxAngle.value = (2 * meadowFrame.tanHalfFov.value) / Math.max(1, viewportH);
    meadowFrame.camXZ.value.set(cam.x, cam.z);
    meadowFrame.camPos.value.copy(cam);
    const l = Math.hypot(fwdX, fwdZ) || 1;
    meadowFrame.fwdXZ.value.set(fwdX / l, fwdZ / l);
    if (camFwd) meadowFrame.camFwd.value.copy(camFwd).normalize();
    // the cone that holds the frame's corners, plus a margin for leaves standing into it
    const th = meadowFrame.tanHalfFov.value;
    const diag = Math.atan(th * Math.hypot(1, aspect));
    meadowFrame.cullCos.value = Math.cos(Math.min(Math.PI * 0.49, diag + 0.12));
    meadowFrame.rider.value.copy(rider);
    meadowFrame.riderSpeed.value = riderSpeed;
    meadowFrame.riderPush.value = push;
    meadowFrame.camVel.value.set(camVelX, camVelZ);
  }

  /** Run the per-tuft passes (after the sun maps and the trail map are drawn for this frame). */
  compute(renderer: WebGPURenderer) {
    if (this.layers.length) renderer.compute([...this.layers.map((l) => l.reset), ...this.layers.map((l) => l.compute)]);
  }

  /** Indirect draws are invisible to `renderer.info`; the caller adds them back for honest telemetry. */
  get indirectDraws() { return this.layers.length; }
}
