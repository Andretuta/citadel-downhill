// Hero rider & board: binds the SPEC rig nodes and drives them procedurally every frame.
// The rig is the bike game's rider; the bicycle's own geometry is dropped and a downhill longboard
// is built here in its place (deck, grip, two trucks). The sim is unchanged, so "the bike" below
// still means the thing the sim moves: its frame is +x right, +y up off the wheels, +z back.
// The rider stands sideways on the deck, regular (left foot forward, chest to the right): one
// stance blended from what the board is doing. Standing tall at a standstill, knees bent at speed,
// the downhill tuck (chest on the front thigh, hands behind the back) under the crouch or with W
// held past pushing speed, the rear foot paddling the road below it, arms wide and standing up
// into the wind under the brakes, knees up in the air. The pedal nodes of the rig are the feet's
// places on the deck, so the legs' 2-bone IK, the sole plates and the flat ankles work as before.
// A change of direction has weight (MOTION): the sim's lean is the wheels' line, and what is drawn
// follows it in stages through second-order springs. The deck tips with the lean while the trucks
// stay flat on the road and turn into the corner.
// On a rail the board tips with the sim's balance and the rider counter-balances it. A Smith
// pivots the board on its rear truck, a Feeble on the front. The trucks throw sparks off the stone.
import {
  Group, Object3D, Mesh, SkinnedMesh, Vector3, Quaternion, Matrix4, Euler, Shape, ExtrudeGeometry, ShapeGeometry, CylinderGeometry, BoxGeometry,
  Float32BufferAttribute, type BufferGeometry, type Material, type Texture,
} from 'three/webgpu';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import type { GLTF } from 'three/addons/loaders/GLTFLoader.js';
import type { RiderSnapshot } from '../../sim/RiderState';
import { riderMaterialFor, riderUniforms } from '../materials/RiderMaterial';
import { type SunMap, LAYER_CASTER } from '../tsl/sunVisibility';
import type { BackField, CapeDrive } from '../../sim/cape/ClothSim';
import { CAPE_SIM, DRIFT, GRIND, PHYS, WALL } from '../../config/tuning';
import { Particles } from './Particles';

const NODE_NAMES = [
  'BikeRoot', 'FrameGroup', 'ForkGroup', 'FrontWheel', 'RearWheel', 'CrankGroup', 'PedalLeft', 'PedalRight',
  'RiderRoot', 'Pelvis', 'Torso', 'Head', 'ThighL', 'ShinL', 'BootL', 'ThighR', 'ShinR', 'BootR',
  'UpperArmL', 'ForearmL', 'UpperArmR', 'ForearmR', 'CapeAnchorLeft', 'CapeAnchorCenter', 'CapeAnchorRight',
] as const;
type NodeName = (typeof NODE_NAMES)[number];

/** The bicycle's own meshes in the rig: not drawn. (The sole plates under the pedals stay: they are the boots' soles.) */
const BIKE_PARTS = ['CrankGroupGeometry', 'PedalLeftGeometry', 'PedalRightGeometry', 'ForkGroupGeometry', 'FrontWheelGeometry', 'FrameGroupGeometry', 'RearWheelGeometry'];
/**
 * The board, in the bike's frame (m): a downhill longboard centred under the rig, on all-terrain
 * wheels (the course is a meadow: the deck has to stand clear of the grass it lays flat).
 */
const BOARD = {
  len: 0.98, width: 0.25,
  /** Top of the deck, the wheels' radius, the trucks' place along the board (+-). */
  deckY: 0.185, wheelR: 0.07, truckZ: 0.34,
  /** Axle: the wheels' centres either side (they stand outside the deck, clear of it as it tips), and their width. */
  wheelX: 0.158, wheelW: 0.062,
  /** The point the board turns about in a shove-it or a kickflip. */
  pivotY: 0.16,
  /** Where the feet stand along the board: front (left), rear (right). */
  footZ: [-0.27, 0.27] as const,
  /** The trucks stay flat on the road up to this much lean (rad), and turn into the corner by this share of it. */
  flat: 0.5, turn: 0.45,
  /** A manual pivots on the rear truck: the sim pitches the board about its middle, this lifts it back onto the wheels (m). */
  manualLift: 0.085,
};
/** Ankle joint from the ball of the foot (the rig's pedal spindle), and the sole's centre behind the ball. */
const ANKLE_FROM_SPINDLE = new Vector3(0, 0.081, 0.08);
const SOLE_BACK = 0.025;
const GRIP_IN_FOREARM_L = new Vector3(0.00439379, -0.08236206, -0.2655265);
const GRIP_IN_FOREARM_R = new Vector3(-0.00439379, -0.08236206, -0.2655265);

const v1 = new Vector3(), v2 = new Vector3(), v3 = new Vector3(), v4 = new Vector3(), v5 = new Vector3(), v6 = new Vector3();
const v7 = new Vector3(), v8 = new Vector3(), v9 = new Vector3(), v10 = new Vector3();
const q1 = new Quaternion(), q2 = new Quaternion(), q3 = new Quaternion(), q4 = new Quaternion(), q5 = new Quaternion(), q6 = new Quaternion();
const e1 = new Euler();
const X_AXIS = new Vector3(1, 0, 0), Y_AXIS = new Vector3(0, 1, 0);
const q7 = new Quaternion();
const v11 = new Vector3(), v12 = new Vector3();
/** The spine's own long axis in the Torso bone's frame (lumbar joint to the base of the neck): twisting about it turns the shoulders without swinging the chest sideways. */
const SPINE_AXIS = new Vector3(0, 0.26, -0.245).normalize();
/** How far the legs soak a landing or a crouch that the eye sees (m). */
const TRAVEL = 0.065;
/** How far the neck will turn the head from where the body carries it (rad). */
const NECK = 1.05;
/**
 * The body in a corner (bike-body separation). Speeds in m/s, angles in radians, lengths in metres.
 * `sep` is the share of the bike's lean the rider stays out of: at 20 degrees of lean and walking
 * pace the bike is over 20 and the rider about 6.
 */
const BODY = {
  /** Share of the lean the rider stays out of, at `sepSpeed[0]` and below .. `sepSpeed[1]` and above (a skater leans with the deck: it is the lean that turns it). */
  sep: [0.3, 0.14] as const,
  sepSpeed: [4, 22] as const,
  /** Of that, how much is the pelvis rolling on the saddle; the rest is the spine bending sideways. */
  sepHips: 0.42,
  /** The spine's bend is measured at the lumbar joint, part-way up the hips-to-shoulders line: this much bend there moves that line by 1. */
  spineGain: 1.6,
  /** Hips slide to the outside of the turn by this much per unit sin(lean), slow .. fast. */
  hipOut: [0.1, 0.06] as const,
  /** Shoulders turn with the bars (share of the bar angle), and ahead of them with the steer command at low speed. */
  barTwist: 0.42,
  steerTwist: 0.1,
  /** The outside pedal drops through a corner: full by `pedalLean[1]` of lean, this far toward the bottom of the stroke. */
  pedalLean: [0.16, 0.5] as const,
  pedalDrop: 0.8,
  /** The arms stay this fraction of their full length at most; past it the chest comes down. */
  reach: 0.965,
};
/**
 * Weight in a change of direction. Each stage is a second-order spring (natural frequency in
 * rad/s, damping ratio) chasing the one before it, so nothing drawn ever changes its rate in a
 * step: a flick from one lean to the other is an S-curve at every joint. The lag a stage adds is
 * about 2 * zeta / omega seconds: eyes ~55 ms and shoulders ~60 ms behind the sim's lean, the bike
 * ~80 ms, the hips ~90 ms more (less at speed), a transfer of roughly 0.14 - 0.2 s end to end.
 */
const MOTION = {
  /** Eyes, and the shoulders' own lean: they go into the turn first. */
  look: [32, 0.9] as const,
  shoulder: [30, 0.9] as const,
  /** Shoulders turning with the hands. */
  twist: [28, 0.88] as const,
  /** The bars themselves. */
  bars: [44, 0.9] as const,
  /** The bike rolling over about the tyres' line: slightly underdamped, it arrives with a touch of overshoot. */
  roll: [19.5, 0.78] as const,
  /** Hips and lumbar spine following the bike, at `BODY.sepSpeed[0]` and below .. `[1]` and above; in the air they are quick. */
  hip: [17, 23] as const,
  hipZeta: 0.92,
  hipAir: 1.6,
  /** Air whip. */
  whip: [20, 0.85] as const,
  /** Roll rate (rad/s) at which the rider is half-way light, how far the hips rise going light (m) and sink settling in, and the chest's dip with it (rad). */
  lightRate: 2.8,
  light: 0.03,
  settle: 0.024,
  settlePitch: 0.05,
  /** A jump in position of more than this in one frame (m) is a respawn or a restart: nothing eases across it. */
  teleport: 9,
};
/** The rider on a rail. Lengths in metres, angles in radians. */
const RAIL = {
  /** The body leans against the bike's tip by this share of it (1 = stays upright, above 1 = past upright the other way). */
  counter: 1.4,
  hipOut: 0.13,
  /** Stance: hips down and back, chest forward, knees bent. */
  crouch: [0.055, 0.03, 0.17] as const,
  /** High-side elbow and knee out with the balance, the low side tucked. */
  elbowHigh: 0.6,
  elbowLow: 0.1,
  kneeHigh: 0.36,
  kneeLow: 0.05,
  /** Shoulders turned against the balance, and the chest held to the line while the frame is kicked across it (share of the kick). */
  twist: 0.2,
  square: 0.6,
  /** The wheel hung off the coping drops: the nose dips into a Smith, the tail into a Feeble (rad). */
  dip: 0.13,
  /** Rail switch: hop height, the frame's flick and nose-up (rad), the bars' tap. */
  hop: 0.24,
  flick: 0.3,
  hopPitch: 0.1,
  barTap: 1.0,
  /** Stone joints: the bike knocks over each one (m, rad) under hips the legs hold still. */
  knock: 0.011,
  knockPitch: 0.012,
  /** Sparks per second at rest and per m/s, and what the Smith, the tuck and the lock multiply them by. */
  sparks: [14, 1.5] as const,
  sparkSmith: 2.3,
  sparkTuck: 2.4,
  sparkLock: 0.3,
};
/** The stance on the board. Angles in radians, lengths in metres. */
const STANCE = {
  /** Hips' height over the road: standing tall .. the tuck. */
  hipY: [1.07, 0.67] as const,
  /** Which way the hips face in the bike's frame (- = chest to the right): side-on, the tuck, pushing. */
  side: -1.0, tuck: -0.55, push: -0.3,
  /** Shoulders opened back toward the road. */
  twist: 0.3,
  /** What stands the bike rig's forward-leaning pelvis and spine upright. */
  up: [0.5, 0.25] as const,
  /** The feet's turn from straight ahead, side-on .. tuck: front, rear. */
  footF: [-0.95, -0.45] as const,
  footR: [-1.35, -0.8] as const,
  /** Pushing: the rear foot's place beside the board, its stroke along the road (centre, half-length) and its lift coming forward. */
  pushX: 0.2, stroke: [0.05, 0.17] as const, lift: 0.16,
  /** How far the feet come up off the deck in a kickflip or a shove-it. */
  clear: 0.26,
};
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
/** |x| with its corner rounded off over `e` (and still 1 at 1): a signed blend built on it has no kink through zero. */
const soft = (x: number, e = 0.35) => (Math.sqrt(x * x + e * e) - e) / (Math.sqrt(1 + e * e) - e);
/** x held inside -1..1 without a corner where it gets there (0.5 -> 0.49, 1 -> 0.84, 2 -> 0.98). */
const sat = (x: number) => x / Math.pow(1 + x * x * x * x, 0.25);
/** `hi * |x|` on the positive side of x, `lo * |x|` on the negative, smooth through zero. */
const sided = (x: number, hi: number, lo: number) => 0.5 * (hi + lo) * soft(x) + 0.5 * (hi - lo) * x;

/** A second-order spring: where it is, its rate, and the target it was last given. */
interface Spring { x: number; v: number; t: number }
const spring = (): Spring => ({ x: 0, v: 0, t: 0 });
/**
 * Advance `sp` toward `target` over `dt`. Sub-stepped at 4 ms with the target swept across the
 * frame, so the curve is the same at 40 fps as at 144; `dt` <= 0 with `hold` keeps it where it is
 * (a paused frame), without it the spring is put on its target (a posed still has no past).
 */
function springTo(sp: Spring, target: number, omega: number, zeta: number, dt: number, hold: boolean) {
  if (!(dt > 0)) {
    if (!hold) { sp.x = target; sp.v = 0; sp.t = target; }
    return sp.x;
  }
  const n = Math.max(1, Math.ceil(dt / 0.004));
  const h = dt / n, t0 = sp.t;
  for (let i = 1; i <= n; i++) {
    const tg = t0 + (target - t0) * (i / n);
    sp.v += ((tg - sp.x) * omega * omega - 2 * zeta * omega * sp.v) * h;
    sp.x += sp.v * h;
  }
  sp.t = target;
  return sp.x;
}
const wrap = (a: number) => { a = (a + Math.PI) % (Math.PI * 2); if (a < 0) a += Math.PI * 2; return a - Math.PI; };
const sm = (a: number, b: number, x: number) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

/** The longboard: a deck with grip tape and two trucks, in the rider kit's own materials. */
function buildBoard(dyn: SunMap) {
  // (the kit's materials read baked AO from the vertex colour: none here)
  const lit = <G extends BufferGeometry>(g: G) => { g.setAttribute('color', new Float32BufferAttribute(new Float32Array(g.getAttribute('position').count * 4).fill(1), 4)); return g; };
  const group = new Group();
  group.name = 'Board';
  group.position.y = BOARD.pivotY;
  const meshes: Mesh[] = [];
  const add = (parent: Object3D, g: BufferGeometry, mat: string, cast = false) => {
    const m = new Mesh(lit(g), riderMaterialFor(mat, dyn));
    if (cast) m.layers.enable(LAYER_CASTER);
    m.frustumCulled = false;
    m.renderOrder = -5;
    parent.add(m);
    meshes.push(m);
    return m;
  };
  // deck outline, nose toward +y here (it is laid flat below): a blunt nose, a waist, a narrower tail
  const W = BOARD.width / 2, L = BOARD.len / 2;
  const outline = (k: number) => {
    const s = new Shape();
    s.moveTo(-W * 0.72 * k, (-L + 0.07) * k);
    s.quadraticCurveTo(-W * 0.7 * k, -L * k, 0, -L * k);
    s.quadraticCurveTo(W * 0.7 * k, -L * k, W * 0.72 * k, (-L + 0.07) * k);
    s.quadraticCurveTo(W * 1.02 * k, -L * 0.3 * k, W * k, 0.08 * k);
    s.quadraticCurveTo(W * k, (L - 0.09) * k, W * 0.5 * k, (L - 0.015) * k);
    s.quadraticCurveTo(0, (L + 0.012) * k, -W * 0.5 * k, (L - 0.015) * k);
    s.quadraticCurveTo(-W * k, (L - 0.09) * k, -W * k, 0.08 * k);
    s.quadraticCurveTo(-W * 1.02 * k, -L * 0.3 * k, -W * 0.72 * k, (-L + 0.07) * k);
    return s;
  };
  const top = BOARD.deckY - BOARD.pivotY;
  const deck = new ExtrudeGeometry(outline(1), { depth: 0.01, bevelEnabled: true, bevelThickness: 0.003, bevelSize: 0.004, bevelSegments: 2, curveSegments: 10 });
  deck.rotateX(-Math.PI / 2).translate(0, top - 0.013, 0);
  add(group, deck, 'Board_Deck', true);
  const grip = new ShapeGeometry(outline(0.95), 10);
  grip.rotateX(-Math.PI / 2).translate(0, top + 0.0015, 0);
  add(group, grip, 'Bike_DarkTrim');
  const truck = (z: number) => {
    const t = new Group();
    t.position.set(0, BOARD.wheelR - BOARD.pivotY, z);
    const rise = top - 0.016 - (BOARD.wheelR - BOARD.pivotY);
    add(t, mergeGeometries([
      new CylinderGeometry(0.013, 0.013, BOARD.wheelX * 2, 8).rotateZ(Math.PI / 2),
      new BoxGeometry(0.07, rise, 0.05).translate(0, rise / 2, 0),
    ].map((g) => g.toNonIndexed()))!, 'Bike_MetalAlloy');
    add(t, mergeGeometries([-1, 1].map((sg) => new CylinderGeometry(BOARD.wheelR, BOARD.wheelR, BOARD.wheelW, 20).rotateZ(Math.PI / 2).translate(sg * BOARD.wheelX, 0, 0)))!, 'Bike_TireGum');
    group.add(t);
    return t;
  };
  return { group, front: truck(-BOARD.truckZ), rear: truck(BOARD.truckZ), meshes };
}

export interface RiderExtras {
  bail: number;
  glide: number;
  banner: number;
  time: number;
  verticalAccel: number;
}

export class RiderView {
  readonly root = new Group();
  readonly trickPivot = new Group();
  readonly ok: boolean;
  private n: Partial<Record<NodeName, Object3D>> = {};
  private rest = new Map<Object3D, { p: Vector3; q: Quaternion }>();
  private bob = 0;
  private bobV = 0;
  private board: ReturnType<typeof buildBoard> | null = null;
  readonly meshes: Mesh[] = [];
  /** Dorsal surfaces of the torso and hips, sampled from the skinned kit in each bone's frame. */
  private backs: { bone: Object3D; field: BackField }[] = [];
  private headLocal = new Vector3(0, 0.15, -0.07);
  private headR = 0.13;
  /** Sole plates (they ride the pedals), and the boots' and head's rest orientation in the bike's frame. */
  private soles: { L: Object3D | null; R: Object3D | null } = { L: null, R: null };
  private bootRel = { L: new Quaternion(), R: new Quaternion() };
  private headRel = new Quaternion();
  /** Smoothed state: airborne, pedalling, sliding, manual (0..1). */
  private airK = 0;
  private pedK = 0;
  private driftK = 0;
  private manK = 0;
  /** Fractional wall-ride dust carried between frames. */
  private dust = 0;
  /** Smoothed tyre contact on the wall, and whether the tyres were on stone last frame. */
  private gripK = 1;
  private gripWas = 0;
  /** Smoothed: straight braking, a steep chute under the wheels. */
  private brakeK = 0;
  private chuteK = 0;
  /** A change of direction, in stages (MOTION): eyes, shoulders' lean and twist, bars, the bike's roll, the hips, the air whip. */
  private lookS = spring();
  private shoulderS = spring();
  private twistS = spring();
  private barS = spring();
  private rollS = spring();
  private hipS = spring();
  private whipS = spring();
  private lastPos = new Vector3();
  private posed = false;
  /** Paused live frames (dt 0) keep the springs and every smoothed value where they are, instead of snapping them to their targets as a posed still does. Verification captures set this. */
  hold = false;
  /** Rail: smoothed 0..1 on it, stone joints passed (fractional), sparks owed, and whether the last frame was mid-hop. */
  private grindK = 0;
  private joint = 0;
  private sparkAcc = 0;
  private hopWas = false;
  /** Shoulder-to-grip length of a straight arm (m), from the rig. */
  private armLen = 0.63;
  /** Where the axles are along the bike (m, + = back from the bike's origin), from the rig. */
  private axle = { rear: BOARD.truckZ, front: -BOARD.truckZ };
  /** Last pose, for verification: world roll of bike / hips / chest (rad, + = right), arm stretch (1 = straight), hips' offset in the bike. */
  readonly last = {
    bikeRoll: 0, hipRoll: 0, chestRoll: 0, chestPitch: 0, headRoll: 0, armL: 0, armR: 0, hipX: 0, hipY: 0, hipZ: 0, handGap: 0,
    /** The staged signals themselves (rad, + = right): eyes, shoulders, bars, the bike's roll, the hips; and the knees' opening L / R. */
    look: 0, shoulder: 0, twist: 0, bars: 0, roll: 0, hip: 0, kneeL: 0, kneeR: 0, elbowL: 0, elbowR: 0, light: 0,
    /** Rail: the frame's yaw across the coping (rad, + = nose right), the hop (m), sparks thrown this frame. */
    railYaw: 0, railHop: 0, sparks: 0,
  };

  constructor(gltf: GLTF | undefined, dyn: SunMap) {
    this.root.name = 'Rider';
    this.root.rotation.order = 'YXZ';
    this.root.add(this.trickPivot);
    this.trickPivot.position.y = 0.75;
    this.ok = !!gltf;
    if (!gltf) return;
    const scene = gltf.scene;
    scene.position.y = -0.75;
    this.trickPivot.add(scene);
    for (const name of BIKE_PARTS) scene.getObjectByName(name)?.removeFromParent();
    const mats = new Map<string, Material>();
    scene.traverse((o) => {
      if ((NODE_NAMES as readonly string[]).includes(o.name)) this.n[o.name as NodeName] = o;
      const m = o as Mesh;
      if (m.isMesh) {
        const mat = (Array.isArray(m.material) ? m.material[0] : m.material) as Material;
        const src = mat as unknown as { map?: Texture | null; normalMap?: Texture | null; normalScale?: { x: number } };
        const strands = mat.name === 'Rider_Hair' && !!m.geometry.getAttribute('tangent');
        const key = mat.name + (strands ? ':strands' : '');
        let shared = mats.get(key);
        if (!shared) {
          shared = riderMaterialFor(mat.name, dyn, false, { map: src.map ?? null, normalMap: src.normalMap ?? null, normalScale: src.normalScale?.x, strands });
          mats.set(key, shared);
        }
        m.material = shared;
        // only silhouette-relevant parts cast: pedals, cranks and trims are sub-texel at 3.5 cm, and
        // so are the eyes and brows; the strands would cast as noise, the cap under them carries the
        // head's shadow
        if (!m.geometry.boundingSphere) m.geometry.computeBoundingSphere();
        const small = (m.geometry.boundingSphere?.radius ?? 1) < 0.085;
        if (!/MetalAlloy|DarkTrim/.test(mat.name) && !strands && !small) m.layers.enable(LAYER_CASTER);
        m.frustumCulled = false;
        if (!shared.transparent) m.renderOrder = -5;
        this.meshes.push(m);
        if ((m as SkinnedMesh).isSkinnedMesh) (m as SkinnedMesh).frustumCulled = false;
      }
    });
    // the wheel nodes stay as the trucks' places (grind pivots, sparks and dust come off them)
    if (this.n.RearWheel) this.n.RearWheel.position.z = BOARD.truckZ;
    if (this.n.FrontWheel && this.n.ForkGroup) this.n.FrontWheel.position.z = -BOARD.truckZ - this.n.ForkGroup.position.z;
    this.board = buildBoard(dyn);
    (this.n.BikeRoot ?? scene).add(this.board.group);
    this.meshes.push(...this.board.meshes);
    this.soles.L = scene.getObjectByName('BootLGeometry') ?? null;
    this.soles.R = scene.getObjectByName('BootRGeometry') ?? null;
    for (const o of [...Object.values(this.n), this.soles.L, this.soles.R]) if (o) this.rest.set(o, { p: o.position.clone(), q: o.quaternion.clone() });
    scene.updateMatrixWorld(true);
    // rest orientations relative to the bike (the bind pose: boots flat on the pedals, eyes ahead)
    const bikeInv = (this.n.BikeRoot ?? scene).getWorldQuaternion(new Quaternion()).invert();
    for (const side of ['L', 'R'] as const) this.n[`Boot${side}`]?.getWorldQuaternion(this.bootRel[side]).premultiply(bikeInv);
    this.n.Head?.getWorldQuaternion(this.headRel).premultiply(bikeInv);
    if (this.n.ForearmL) this.armLen = this.n.ForearmL.position.length() + GRIP_IN_FOREARM_L.length();
    // (the rig stands at the origin, unturned, while it is being bound)
    if (this.n.RearWheel && this.n.FrontWheel) { this.axle.rear = this.n.RearWheel.getWorldPosition(v1).z; this.axle.front = this.n.FrontWheel.getWorldPosition(v1).z; }
    this.buildBackFields(scene);
  }

  private reset() {
    for (const [o, r] of this.rest) { o.position.copy(r.p); o.quaternion.copy(r.q); }
  }

  /**
   * Sample the rider's real back. Every skinned vertex that mostly follows the torso (or the
   * pelvis) is binned by (lateral, up) in that bone's frame, keeping the furthest-back point per
   * cell: a height-field of the dorsal surface that moves with the bone, so the cape collides with
   * the shirt and seat the camera actually sees rather than with a guessed capsule.
   */
  private buildBackFields(scene: Object3D) {
    const cell = 0.04;
    for (const boneName of ['Torso', 'Pelvis'] as const) {
      const bone = this.n[boneName];
      if (!bone) continue;
      const pts: number[] = [];
      const v = new Vector3(), inv = new Matrix4();
      scene.traverse((o) => {
        const sm = o as SkinnedMesh;
        if (!sm.isSkinnedMesh) return;
        const bi = sm.skeleton.bones.indexOf(bone as never);
        if (bi < 0) return;
        const g = sm.geometry;
        const pos = g.getAttribute('position'), si = g.getAttribute('skinIndex'), sw = g.getAttribute('skinWeight');
        if (!pos || !si || !sw) return;
        inv.copy(sm.skeleton.boneInverses[bi]).multiply(sm.bindMatrix);
        for (let i = 0; i < pos.count; i++) {
          let w = 0;
          for (let c = 0; c < 4; c++) if (si.getComponent(i, c) === bi) w += sw.getComponent(i, c);
          if (w < 0.3) continue;
          v.fromBufferAttribute(pos, i).applyMatrix4(inv);
          pts.push(v.x, v.y, v.z);
        }
      });
      if (pts.length < 30) continue;
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (let i = 0; i < pts.length; i += 3) { x0 = Math.min(x0, pts[i]); x1 = Math.max(x1, pts[i]); y0 = Math.min(y0, pts[i + 1]); y1 = Math.max(y1, pts[i + 1]); }
      const nx = Math.max(2, Math.ceil((x1 - x0) / cell) + 1), ny = Math.max(2, Math.ceil((y1 - y0) / cell) + 1);
      let z = new Float32Array(nx * ny).fill(-Infinity);
      for (let i = 0; i < pts.length; i += 3) {
        const k = Math.round((pts[i + 1] - y0) / cell) * nx + Math.round((pts[i] - x0) / cell);
        if (pts[i + 2] > z[k]) z[k] = pts[i + 2];
      }
      // dilate twice (3x3 max): fills empty cells and keeps the field conservative between samples
      for (let pass = 0; pass < 2; pass++) {
        const d = new Float32Array(z);
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          let m = z[j * nx + i];
          for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
            const a = i + di, b = j + dj;
            if (a >= 0 && a < nx && b >= 0 && b < ny && z[b * nx + a] > m) m = z[b * nx + a];
          }
          d[j * nx + i] = m;
        }
        z = d;
      }
      let zMin = Infinity;
      for (let k = 0; k < z.length; k++) if (z[k] > -1e9 && z[k] < zMin) zMin = z[k];
      for (let k = 0; k < z.length; k++) if (!(z[k] > -1e9)) z[k] = zMin;
      this.backs.push({ bone, field: { o: [0, 0, 0], ax: [1, 0, 0], ay: [0, 1, 0], az: [0, 0, 1], x0, y0, cell, nx, ny, z } });
    }
    // head: a sphere around the hair, in the Head bone's frame
    const head = this.n.Head;
    if (head) {
      const lo = new Vector3(Infinity, Infinity, Infinity), hi = new Vector3(-Infinity, -Infinity, -Infinity);
      const hinv = new Matrix4().copy(head.matrixWorld).invert(), v = new Vector3();
      head.traverse((o) => {
        const m = o as Mesh;
        if (!m.isMesh) return;
        const pos = m.geometry.getAttribute('position');
        for (let i = 0; i < pos.count; i += 3) { v.fromBufferAttribute(pos, i).applyMatrix4(m.matrixWorld).applyMatrix4(hinv); lo.min(v); hi.max(v); }
      });
      if (lo.x < hi.x) {
        this.headLocal.copy(lo).add(hi).multiplyScalar(0.5);
        this.headR = Math.max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z) * 0.5;
      }
    }
  }

  /**
   * Fill the cape drive with this frame's colliders (call after pose()): dorsal fields for torso
   * and hips, head, upper arms, saddle and rear wheel. Also seats the collar anchors just behind
   * and above the shoulder line and guarantees they start outside the back surface.
   */
  capeColliders(d: CapeDrive) {
    const m = new Matrix4();
    d.backs.length = 0;
    for (const b of this.backs) {
      const e = m.copy(b.bone.matrixWorld).elements;
      const f = b.field;
      for (const [axis, o] of [[f.ax, 0], [f.ay, 4], [f.az, 8]] as const) {
        const l = Math.hypot(e[o], e[o + 1], e[o + 2]) || 1;
        axis[0] = e[o] / l; axis[1] = e[o + 1] / l; axis[2] = e[o + 2] / l;
      }
      f.o[0] = e[12]; f.o[1] = e[13]; f.o[2] = e[14];
      d.backs.push(f);
    }
    let nc = 0;
    const cap = (a: Vector3, b: Vector3, r: number) => {
      if (nc * 7 + 7 > d.capsules.length) return;
      d.capsules.set([a.x, a.y, a.z, b.x, b.y, b.z, r], nc * 7);
      nc++;
    };
    const n = this.n;
    if (n.Head) { const c = n.Head.localToWorld(v1.copy(this.headLocal)); cap(c, c, this.headR); }
    for (const side of ['L', 'R'] as const) {
      const up = n[`UpperArm${side}`], fa = n[`Forearm${side}`];
      if (up && fa) cap(up.getWorldPosition(v1), fa.getWorldPosition(v2), 0.055);
    }
    d.capsuleCount = nc;
    d.ellipsoidCount = 0;
    // collar: behind and above the shoulder line in the torso frame, and never inside the back
    const torso = n.Torso;
    const names = ['CapeAnchorLeft', 'CapeAnchorCenter', 'CapeAnchorRight'] as const;
    const outs = [d.al, d.ac, d.ar];
    for (let k = 0; k < 3; k++) {
      const p = this.anchor(names[k], v1);
      if (torso) {
        const e = torso.matrixWorld.elements;
        p.x += e[8] * CAPE_SIM.collarBack + e[4] * CAPE_SIM.collarUp;
        p.y += e[9] * CAPE_SIM.collarBack + e[5] * CAPE_SIM.collarUp;
        p.z += e[10] * CAPE_SIM.collarBack + e[6] * CAPE_SIM.collarUp;
      }
      for (const f of d.backs) {
        const rx = p.x - f.o[0], ry = p.y - f.o[1], rz = p.z - f.o[2];
        const lx = rx * f.ax[0] + ry * f.ax[1] + rz * f.ax[2], ly = rx * f.ay[0] + ry * f.ay[1] + rz * f.ay[2], lz = rx * f.az[0] + ry * f.az[1] + rz * f.az[2];
        const gy = (ly - f.y0) / f.cell, gx = (lx - f.x0) / f.cell;
        if (gy < -1 || gy > f.ny || gx < -1 || gx > f.nx) continue;
        const ix = Math.min(f.nx - 1, Math.max(0, Math.round(gx))), iy = Math.min(f.ny - 1, Math.max(0, Math.round(gy)));
        const need = f.z[iy * f.nx + ix] + CAPE_SIM.skin * 0.5;
        if (lz < need) { p.x += f.az[0] * (need - lz); p.y += f.az[1] * (need - lz); p.z += f.az[2] * (need - lz); }
      }
      outs[k][0] = p.x; outs[k][1] = p.y; outs[k][2] = p.z;
    }
  }

  /** Rotate `o` by a world-space rotation `qw`. */
  private rotateWorld(o: Object3D, qw: Quaternion) {
    o.parent!.getWorldQuaternion(q2);
    o.getWorldQuaternion(q3);
    // new local = parent^-1 * qw * world
    q3.premultiply(qw);
    q2.invert();
    o.quaternion.copy(q2.multiply(q3));
    o.updateMatrixWorld(true);
  }

  private twoBone(upper: Object3D, lower: Object3D, effector: () => Vector3, target: Vector3, pole: Vector3) {
    const A = upper.getWorldPosition(v1);
    const B0 = lower.getWorldPosition(v2);
    const C0 = effector().clone();
    const l1 = A.distanceTo(B0), l2 = B0.distanceTo(C0);
    const toT = v3.copy(target).sub(A);
    let d = toT.length();
    d = Math.min(Math.max(d, Math.abs(l1 - l2) + 1e-3), l1 + l2 - 1e-3);
    const dir = toT.normalize();
    const a = (l1 * l1 - l2 * l2 + d * d) / (2 * d);
    const h = Math.sqrt(Math.max(l1 * l1 - a * a, 0));
    const pv = v4.copy(pole).sub(A);
    pv.addScaledVector(dir, -pv.dot(dir)).normalize();
    const K = v5.copy(A).addScaledVector(dir, a).addScaledVector(pv, h);
    q1.setFromUnitVectors(v6.copy(B0).sub(A).normalize(), v2.copy(K).sub(A).normalize());
    this.rotateWorld(upper, q1);
    const Bn = lower.getWorldPosition(v2);
    const Cn = effector();
    const Tn = v6.copy(A).addScaledVector(dir, d);
    q1.setFromUnitVectors(v4.copy(Cn).sub(Bn).normalize(), Tn.sub(Bn).normalize());
    this.rotateWorld(lower, q1);
  }

  /** Set `o`'s world orientation to `qw`. */
  private setWorldQuat(o: Object3D, qw: Quaternion) {
    o.parent!.getWorldQuaternion(q2).invert();
    o.quaternion.copy(q2.multiply(qw));
    o.updateMatrixWorld(true);
  }

  pose(s: RiderSnapshot, x: RiderExtras, dt: number) {
    const r = this.root;
    // a respawn or a restart: nothing eases across the jump
    if (this.posed && dt > 0 && this.lastPos.distanceToSquared(v1.set(s.x, s.y, s.z)) > MOTION.teleport * MOTION.teleport) dt = 0;
    this.lastPos.set(s.x, s.y, s.z);
    this.posed = true;
    const hold = this.hold;
    // a frozen still has no past to ease from: every smoothed value goes straight to its target
    // (a paused live frame, `hold`, keeps them all where they are)
    const k = (rate: number) => (dt > 0 ? 1 - Math.exp(-rate * dt) : hold ? 0 : 1);
    const speed = s.speed;
    this.grindK += (s.grind - this.grindK) * k(12);
    const grind = this.grindK;
    this.airK += (s.air - this.airK) * k(10);
    this.pedK += ((s.pedal > 0.5 ? 1 : 0) - this.pedK) * k(9);
    this.driftK += ((s.drift > 0.5 ? Math.min(1, Math.abs(s.driftAngle) / 0.32) : 0) - this.driftK) * k(10);
    this.manK += (s.manual - this.manK) * k(9);
    // wall bank: 0 upright .. 1 tyres on the stone (the sim's spring, so it overshoots a touch and settles)
    const bank = Math.max(0, s.wallRoll);
    const wall = Math.min(1, bank);
    // hard on the brakes at speed, or dropping down a chute: the weight goes back
    this.brakeK += (s.brake * sm(1.5, 7, speed) * (1 - s.air) - this.brakeK) * k(8);
    this.chuteK += (sm(0.17, 0.5, -s.pitch) * (1 - s.air) * (1 - wall) - this.chuteK) * k(6);
    // A change of direction, in stages. The sim's lean is where the tyres' line says the bike
    // should be; the eyes and shoulders go there first, the bike rolls over after them with its
    // own inertia, and the hips follow the bike.
    const fast = sm(BODY.sepSpeed[0], BODY.sepSpeed[1], speed);
    const lean = s.lean * (1 - wall);
    const lookLean = springTo(this.lookS, lean * 0.3 + s.steer * (0.22 * (1 - fast) + 0.06), MOTION.look[0], MOTION.look[1], dt, hold);
    const shoulder = springTo(this.shoulderS, lean, MOTION.shoulder[0], MOTION.shoulder[1], dt, hold);
    const roll = springTo(this.rollS, s.lean, MOTION.roll[0], MOTION.roll[1], dt, hold);
    const carve = roll * (1 - wall);
    const hipW = mix(MOTION.hip[0], MOTION.hip[1], fast) * (s.air > 0.5 ? MOTION.hipAir : 1);
    const hip = springTo(this.hipS, roll, hipW, MOTION.hipZeta, dt, hold) * (1 - wall);
    const bars = springTo(this.barS, s.steerAngle, MOTION.bars[0], MOTION.bars[1], dt, hold);
    // going light across the top of the roll, settling as the hips arrive on the new side
    const lightOf = (v: number) => (v * v) / (v * v + MOTION.lightRate * MOTION.lightRate);
    const light = lightOf(this.rollS.v) * (1 - wall), settle = lightOf(this.hipS.v) * (1 - wall);
    // tyres on stone, or unweighted in the air round a watch turret
    this.gripK += ((s.wallOn > 0.5 ? s.wallGrip : 1) - this.gripK) * k(14);
    const float = wall * (1 - this.gripK);
    // kick-out whip: 0 -> 1 -> 0 over the sim's kick time
    const kick = s.wallKick > 0 ? Math.sin(Math.PI * Math.min(1, (1 - s.wallKick) * 1.1)) : 0;
    const rot = Math.max(Math.abs(s.trickPitch), Math.abs(s.trickYaw), Math.abs(s.trickRoll) * 0.7);

    // ---- rail. A Smith (kick > 0) turns the frame nose-right about its rear tyre, which stays on
    // the coping: the front wheel swings off the stone and dips, and the crank comes down on the
    // edge. A Feeble (kick < 0) is the same turn about the front tyre: the rear hangs off the
    // other side and drops. The rail switch is a hop: up, the frame flicked round, down on the
    // other wheel. And the bike knocks over every stone joint.
    const cross = s.grindKick;
    const hop = s.grindHop, flick = s.grindWhip;
    const kickYaw = Math.abs(cross) * GRIND.smithYaw, kickZ = cross >= 0 ? this.axle.rear : this.axle.front;
    const dip = Math.abs(cross) * RAIL.dip;
    const railYaw = kickYaw + flick * RAIL.flick;
    if (dt > 0) this.joint += (speed * dt) / GRIND.jointPitch;
    const knockT = this.joint - Math.floor(this.joint);
    // (a knock: sharp up, eased down)
    const knock = grind * (1 - hop) * Math.exp(-knockT * 5) * Math.sin(Math.min(1, knockT * 6) * Math.PI);

    // power-slide: the body yaws off the travel direction by the slip angle about a point just ahead
    // of the bottom bracket, so the rear wheel swings out to the outside of the turn while the front
    // stays on the line. On the rampart the bike is also carried sideways onto the stone itself.
    const slip = s.heading - s.driftAngle + s.wallYaw;
    const yaw = slip - railYaw;
    const pf = DRIFT.pivotFwd;
    // (the kick's pivot wheel stays where it was: on the rail's line, at the rail's height)
    r.position.set(
      s.x - pf * Math.sin(s.heading) + pf * Math.sin(slip) + s.wallFace + kickZ * (Math.sin(slip) - Math.sin(slip - kickYaw)),
      s.y + hop * RAIL.hop + knock * RAIL.knock - Math.abs(kickZ) * Math.sin(dip) + this.manK * BOARD.manualLift,
      s.z - pf * Math.cos(s.heading) + pf * Math.cos(slip) + kickZ * (Math.cos(slip) - Math.cos(slip - kickYaw)),
    );
    // Roll about the tyres' contact line. Leaning into a turn tips the top of the bike toward the
    // inside; on the wall the tyres are on the stone (+X) and the rider is out over the meadow, so
    // the bank turns the other way: WALL.bank from upright, a little short of square to the face.
    r.rotation.set(
      s.pitch * (0.85 + 0.15 * wall) - cross * RAIL.dip + flick * RAIL.hopPitch + (knockT < 0.5 ? knock : -knock) * RAIL.knockPitch,
      yaw,
      -carve + bank * WALL.bank * (1 - 0.14 * float),
    );
    const whip = springTo(this.whipS, s.whip, MOTION.whip[0], MOTION.whip[1], dt, hold);
    this.trickPivot.rotation.set(
      s.trickPitch + kick * 0.1,
      s.trickYaw - whip * PHYS.whipYaw + kick * 0.55,
      -s.trickRoll - whip * PHYS.whipRoll,
      'YXZ',
    );
    if (x.bail > 0) this.trickPivot.rotation.set(x.bail * 7, x.bail * 2, x.bail * 5);
    riderUniforms.speed.value = s.speed;
    const last = this.last;
    last.look = lookLean; last.shoulder = shoulder; last.bars = bars; last.roll = roll; last.hip = hip; last.light = light - settle;
    last.railYaw = railYaw; last.railHop = hop * RAIL.hop; last.sparks = 0;
    // the shoulders turn with the bars, and a touch ahead of them with the hands at low speed
    const groundK = (1 - this.airK) * (1 - wall) * (1 - this.driftK) * (1 - grind);
    const twistBars = springTo(this.twistS, (s.steerAngle * BODY.barTwist - s.steer * BODY.steerTwist * (1 - fast)) * groundK, MOTION.twist[0], MOTION.twist[1], dt, hold);
    last.twist = twistBars;
    // through a corner the inside knee opens toward the turn and the outside one tucks to the
    // frame, the outside elbow lifts and the inside arm pushes the bike down into it. The knees
    // go with the hips, the arms with the shoulders; on a rail both go to the high side.
    const kneeBy = sat(hip / 0.55) * groundK, armBy = sat(shoulder / 0.55) * groundK;
    const gb = s.grindBal * grind;
    const kneeOpen = (sg: number) => sided(sg * kneeBy, 0.34, -0.07) + sided(-sg * gb, RAIL.kneeHigh, RAIL.kneeLow);
    const elbowOpen = (sg: number) => sided(sg * armBy, -0.1, 0.3) + sided(-sg * gb, RAIL.elbowHigh, RAIL.elbowLow);
    last.kneeL = kneeOpen(-1); last.kneeR = kneeOpen(1); last.elbowL = elbowOpen(-1); last.elbowR = elbowOpen(1);
    if (!this.ok) { r.updateMatrixWorld(true); return; }
    this.reset();
    const n = this.n;

    // ---- board: the deck tips with the lean (it is the root's roll) while the trucks stay flat on
    // the road and turn into the corner. A shove-it spins it under the feet, a kickflip rolls it.
    const sq = Math.max(-0.5, Math.min(1.25, s.squash));
    const feetOff = Math.max(s.trickFeet, s.trickHands);
    const b = this.board;
    if (b) {
      b.group.rotation.set(0, s.trickFork, s.trickFrame);
      b.group.position.y = BOARD.pivotY + 0.1 * feetOff;
      const flat = Math.max(-BOARD.flat, Math.min(BOARD.flat, carve)) * (1 - this.airK);
      b.front.rotation.set(0, -flat * BOARD.turn, flat);
      b.rear.rotation.set(0, flat * BOARD.turn, flat);
    }

    // ---- rider: one stance blended from what the board is doing (offsets in the bike's frame:
    // +x right, +y up off the wheels, +z back)
    const tuck = s.tuck;
    const air = this.airK * (1 - wall);
    const curl = s.trickCurl;
    const slide = this.driftK;
    const brake = this.brakeK * (1 - slide);
    const ground = (1 - this.airK) * (1 - wall) * (1 - slide) * (1 - grind);
    const stay = 1 - this.airK;
    // W below pushing speed paddles the road with the rear foot; past it there is nothing left to
    // push against and W is the tuck
    const quick = sm(10, 15, speed);
    const push = this.pedK * (1 - quick) * ground;
    const aero = Math.max(tuck, this.pedK * quick * ground);
    const phase = s.pedalPhase;
    const go = Math.max(sm(3.5, 15, speed), aero, air, wall, slide, curl, grind);
    // the rider soaks vertical acceleration through the knees
    const target = Math.max(-0.07, Math.min(0.05, -x.verticalAccel * 0.003));
    this.bobV += ((target - this.bob) * 90 - this.bobV * 14) * Math.min(dt, 0.05);
    this.bob += this.bobV * Math.min(dt, 0.05);
    // how deep the knees are bent: 0 standing tall .. 1 the tuck. The front knee takes the weight
    // through each push; standing up into the wind is the brake; a landing folds them further.
    let crouch = Math.max(mix(0.1, 0.34, go), aero, 0.45 * air, 0.85 * curl, 0.6 * slide, 0.5 * grind, 0.45 * wall, 0.5 * this.chuteK, 0.3 * this.manK, push * (0.44 + 0.14 * Math.sin(phase)));
    crouch = mix(crouch, 0.06, brake);
    crouch = Math.max(0, Math.min(1.05, crouch + 0.35 * Math.max(0, sq) + 0.15 * Math.min(0, sq)));
    // the chest folds forward over the knees as they bend (from upright, in the body's own frame)
    const bend = 0.1 + 1.05 * Math.pow(crouch, 1.2);
    // which way the hips face: side-on cruising, opened toward the road in the tuck, square to it
    // pushing; held to the line while the board is slid or kicked across it
    const psi = mix(mix(STANCE.side, STANCE.tuck, aero), STANCE.push, push) + s.driftAngle * 0.3 + railYaw * RAIL.square * grind + whip * PHYS.whipYaw * 0.55;
    const twist = STANCE.twist * (1 - 0.5 * aero) * (1 - push) + twistBars - gb * RAIL.twist;
    // (the legs hold the hips still over a rail's stone joints while the board knocks under them)
    let hy = mix(STANCE.hipY[0], STANCE.hipY[1], crouch) + this.bob - knock * RAIL.knock - sq * TRAVEL * 0.5;
    // the hips sit back off the board's line as the chest goes forward over it
    const back = 0.02 + 0.16 * crouch;
    let px = Math.sin(psi) * back, pz = Math.cos(psi) * back;
    // pushing: the weight is on the front foot. Manual: over the tail. Brakes: a touch back.
    pz += BOARD.footZ[0] * 0.55 * push + 0.17 * this.manK + 0.04 * brake; px += 0.03 * push;
    // wall ride: hips shifted up the wall (+x is the sky there); off the stone round a turret and
    // in the kick-out the legs are long; a rail switch's hop brings the board up under the rider
    hy += 0.05 * wall + 0.05 * float + 0.05 * kick - 0.05 * hop * grind; px += 0.08 * wall;
    // light across the top of a change of direction, then down into the new side
    hy += (MOTION.light * light - MOTION.settle * settle) * stay;
    // high-speed buzz through the deck
    hy += Math.sin(x.time * 61) * 0.004 * sm(26, 46, speed) * (1 - 0.5 * tuck) * stay;
    // Roll, about the board's long axis: how far the body is rolled back from the deck's own lean.
    // A skater leans with the deck (the hips a beat behind it); on a rail the share is over 1, the
    // board tips with the balance and the rider goes past upright the other way to hold it.
    const sep = mix(mix(BODY.sep[0], BODY.sep[1], fast), RAIL.counter, grind);
    const hipRoll = mix((carve - hip * (1 - sep)) * stay, carve * 0.22, Math.max(slide, this.airK))
      + whip * PHYS.whipRoll * 0.5 - 0.2 * wall + s.trickRoll * 0.3;
    px -= Math.sin(hip) * RAIL.hipOut * grind;
    // Fore and aft, about the axles' line: the rider stays more upright than the slope (and than
    // the board in a manual), and leans back into the wind under the brakes.
    const fore = -r.rotation.x * 0.4 * stay + 0.1 * brake;
    const py = n.RiderRoot ? hy - n.RiderRoot.position.y : 0;
    if (n.RiderRoot) {
      n.RiderRoot.position.set(px, hy, pz);
      n.RiderRoot.rotateZ(hipRoll);
      n.RiderRoot.rotateX(fore);
      n.RiderRoot.rotateY(psi);
      n.RiderRoot.rotateX(STANCE.up[0] - bend * 0.65);
    }
    if (n.Torso) {
      n.Torso.rotateX(STANCE.up[1] - bend * 0.35);
      n.Torso.rotateOnAxis(SPINE_AXIS, twist);
    }
    // ---- feet: the rig's pedal nodes are where the soles stand on the deck. They stay on a board
    // turned under them (a shifty) and leave it for a shove-it.
    const crank = n.CrankGroup;
    const follow = s.trickFork * (1 - s.trickHands);
    const place = (pedal: Object3D | undefined, fx: number, fy: number, fz: number, turn: number) => {
      if (!pedal || !crank) return;
      // (the ball of the foot from the sole's centre)
      pedal.position.set(fx - SOLE_BACK * Math.sin(turn), fy, fz - SOLE_BACK * Math.cos(turn)).applyAxisAngle(Y_AXIS, follow).sub(crank.position);
      pedal.quaternion.setFromAxisAngle(Y_AXIS, turn + follow);
    };
    // (in a kickflip or a shove-it both feet are pulled up clear of the board)
    const soleY = BOARD.deckY - 0.01 + STANCE.clear * feetOff;
    place(n.PedalLeft, 0, soleY, BOARD.footZ[0], mix(mix(STANCE.footF[0], STANCE.footF[1], aero), -0.1, push));
    // the rear foot's stroke: down beside the board, back along the road, up and forward again
    place(n.PedalRight, STANCE.pushX * push,
      mix(soleY, -0.01 + STANCE.lift * Math.max(0, -Math.sin(phase)), push),
      mix(BOARD.footZ[1], STANCE.stroke[0] - STANCE.stroke[1] * Math.cos(phase), push),
      mix(mix(STANCE.footR[0], STANCE.footR[1], aero), -0.05, push));
    r.updateMatrixWorld(true);
    // the neck undoes most of the torso's pitch so the rider looks down the road, not at the deck
    if (n.Head) { n.Head.rotateX(0.06 - (STANCE.up[0] + STANCE.up[1] - bend) * 0.85); n.Head.updateMatrixWorld(true); }

    // ---- head: eyes level and down the line. The head is turned toward where an upright rider
    // looking along the travel direction (and through the turn) would hold it, as far as a neck goes.
    if (n.Head) {
      const look = s.heading - lookLean + Math.sin(x.time * 0.4) * 0.04;
      q4.setFromEuler(e1.set(0.05 * wall + s.pitch * 0.5, look, 0, 'YXZ')).multiply(this.headRel);
      n.Head.getWorldQuaternion(q5);
      const ang = q5.angleTo(q4);
      // (how hard the neck works to keep the eyes level: more in a corner. Through a change of
      // direction the tyres' line, the bike and the hips pass upright one after another, so the
      // largest of the three is used: on the bike's own lean alone the neck let go for a moment
      // across the top and the head nodded over with the chest)
      const cornering = Math.max(Math.abs(lean), Math.abs(carve), Math.abs(hip));
      const want = (0.68 + 0.22 * Math.max(wall, slide, grind, ground * sm(0.05, 0.3, cornering))) * (1 - sm(0.35, 1.1, rot)) * (1 - Math.min(1, x.bail * 4));
      if (ang > 1e-4 && want > 0) this.setWorldQuat(n.Head, q5.slerp(q4, want * Math.min(1, NECK / ang)));
    }

    // ---- legs to the feet's places
    const bikeQ = n.BikeRoot ? n.BikeRoot.getWorldQuaternion(q6) : q6.copy(r.quaternion);
    for (const side of ['L', 'R'] as const) {
      const sg = side === 'L' ? -1 : 1;
      const pedal = side === 'L' ? n.PedalLeft : n.PedalRight;
      const thigh = n[`Thigh${side}`], shin = n[`Shin${side}`], boot = n[`Boot${side}`];
      if (!pedal || !thigh || !shin || !boot) continue;
      const footQ = pedal.getWorldQuaternion(q7);
      const tgt = pedal.getWorldPosition(v7).add(v8.copy(ANKLE_FROM_SPINDLE).applyQuaternion(footQ));
      // knees over the toes, the front one toward the nose and the rear one toward the tail (less
      // in the tuck, and the pushing leg's knee stays ahead of it)
      const splay = sg * 0.45 * (1 - 0.7 * aero) * (side === 'R' ? 1 - push : 1);
      const pole = thigh.getWorldPosition(v9).add(v8.set(-Math.sin(psi), 0.15, -Math.cos(psi) + splay).applyQuaternion(bikeQ));
      this.twoBone(thigh, shin, () => boot.getWorldPosition(v10), tgt, pole);
      // ankle: the boot stays flat on its sole whatever the shin is doing
      this.setWorldQuat(boot, q4.copy(footQ).multiply(this.bootRel[side]));
    }

    // ---- arms: free. Easy at the sides, out for balance at speed and in the air, wide into the
    // wind under the brakes, swinging against the pushing leg, hands behind the back in the tuck.
    // (the shoulders' own forward and right in the bike's frame: forward = (shx, 0, shz), right = (-shz, 0, shx))
    const shx = -Math.sin(psi + twist), shz = -Math.cos(psi + twist);
    last.handGap = 0;
    for (const side of ['L', 'R'] as const) {
      const sg = side === 'L' ? -1 : 1;
      const up = n[`UpperArm${side}`], fa = n[`Forearm${side}`];
      if (!up || !fa) continue;
      const effLocal = side === 'L' ? GRIP_IN_FOREARM_L : GRIP_IN_FOREARM_R;
      // the hand from the shoulder: out to the side, up, forward
      const h = v11.set(0.22 + 0.14 * go, -0.52 + 0.16 * go, 0.1);
      h.lerp(v8.set(0.5, -0.14, 0.14), Math.max(air, grind, wall));
      h.lerp(v8.set(0.5, -0.3, 0.1), slide);
      h.lerp(v8.set(0.56, -0.13, 0.1), brake);
      h.lerp(v8.set(0.2, -0.5, 0.1 - sg * 0.2 * Math.cos(phase)), push);
      const tgt = up.getWorldPosition(v7).add(v8.set(-shz * sg * h.x + shx * h.z, h.y, shx * sg * h.x + shz * h.z).applyQuaternion(bikeQ));
      if (aero > 0.01 && n.Pelvis) tgt.lerp(n.Pelvis.getWorldPosition(v12).add(v8.set(-shz * sg * 0.06 - shx * 0.1, 0.13, shx * sg * 0.06 - shz * 0.1).applyQuaternion(bikeQ)), aero);
      if (x.banner > 0.01 && n.Torso) tgt.lerp(n.Torso.localToWorld(v8.set(sg * 0.75, 0.25, 0.15)), x.banner);
      // elbows back and out; out and up with the hands behind the back
      const pole = up.getWorldPosition(v9).add(v8.set(-shz * sg * 0.6 - shx * 0.6, -0.25, shx * sg * 0.6 - shz * 0.6)
        .lerp(v12.set(-shz * sg * 0.9 - shx * 0.3, 0.3, shx * sg * 0.9 - shz * 0.3), aero).applyQuaternion(bikeQ));
      const stretch = up.getWorldPosition(v10).distanceTo(tgt) / this.armLen;
      if (side === 'L') last.armL = stretch; else last.armR = stretch;
      this.twoBone(up, fa, () => fa.localToWorld(v10.copy(effLocal)), tgt, pole);
    }
    r.updateMatrixWorld(true);
    // what was drawn (verification reads this): rolls in world, + = top to the right of travel
    const rollOf = (o: Object3D | undefined) => {
      if (!o) return 0;
      const e = o.matrixWorld.elements; // the node's own up axis, measured across the direction of travel
      return Math.atan2(e[4] * Math.cos(yaw) - e[6] * Math.sin(yaw), e[5]);
    };
    last.bikeRoll = rollOf(n.BikeRoot); last.hipRoll = rollOf(n.RiderRoot); last.headRoll = rollOf(n.Head);
    if (n.Torso && n.Pelvis && n.UpperArmL && n.UpperArmR) {
      // the chest's line: hips to the midpoint of the shoulders
      const hips = n.Pelvis.getWorldPosition(v7), sh = n.UpperArmL.getWorldPosition(v8).add(n.UpperArmR.getWorldPosition(v9)).multiplyScalar(0.5).sub(hips);
      const cx = Math.cos(yaw), sx = Math.sin(yaw);
      last.chestRoll = Math.atan2(sh.x * cx - sh.z * sx, sh.y);
      last.chestPitch = Math.atan2(-sh.x * sx - sh.z * cx, sh.y); // + = leaned forward
    }
    if (n.RiderRoot) { last.hipX = px; last.hipY = py; last.hipZ = pz; }

    const fx = Particles.active;
    // ---- the rail: sparks thrown back off the stone from where the bike is on it. Riding it
    // square, a thin stream off both tyres; kicked over for a Smith / Feeble the crank is down on
    // the coping and throws a heavy fan off the side it hangs over; the tuck loads the tyres and
    // showers them. Nothing in the air of a rail switch, and a burst where the bike comes back down.
    if (fx && dt > 0 && s.grind > 0.5 && n.RearWheel && n.FrontWheel) {
      const inHop = hop > 0.12;
      const smith = Math.abs(cross);
      this.sparkAcc += inHop ? 0 : dt * (RAIL.sparks[0] + RAIL.sparks[1] * speed) * (1 + (RAIL.sparkSmith - 1) * smith) * (1 + (RAIL.sparkTuck - 1) * tuck) * (1 + RAIL.sparkLock * s.grindLock);
      if (this.hopWas && !inHop) this.sparkAcc += 26;
      this.hopWas = inHop;
      const count = Math.floor(this.sparkAcc);
      this.sparkAcc -= count;
      if (count > 0) {
        last.sparks = count;
        // along the rail (the sim's heading), not along the kicked frame: the stream trails the line
        const fwx = -Math.sin(s.heading), fwz = -Math.cos(s.heading), rx = -fwz, rz = fwx;
        const down = v8.set(0, -0.345, 0).applyQuaternion(bikeQ);
        const rear = n.RearWheel.getWorldPosition(v7).add(down);
        const front = n.FrontWheel.getWorldPosition(v9).add(down);
        // thrown back at a share of the bike's speed and out to the side the bike is tipping off
        // (kicked over: the side the crank hangs to, right in a Smith, left in a Feeble), fanning up
        const side = smith > 0.2 ? Math.sign(cross) : Math.sign(s.grindBal) || 1;
        const along = speed * 0.42, out = 1.6 + 2.2 * Math.max(smith, tuck), up = 1.5 + 1.6 * Math.max(smith, tuck);
        const hot = s.grindLock > 1.2 || smith > 0.5;
        for (let i = 0; i < count; i++) {
          const pick = Math.random();
          // (kicked over, most of them come off the crank between the wheels, the rest off the
          // tyre still on the stone)
          const on = cross >= 0 ? rear : front;
          const at = smith > 0.2 ? (pick < 0.6 ? v10.copy(rear).lerp(front, 0.44 + Math.random() * 0.1) : on) : pick < 0.8 ? rear : front;
          fx.spray(hot && Math.random() < 0.75 ? 'ember' : 'spark', at.x, at.y + 0.01, at.z, 1,
            fwx * along + rx * side * out, up, fwz * along + rz * side * out, 1.1 + 1.2 * Math.max(smith, tuck), 0.025);
        }
        if (Math.random() < 0.25 + 0.5 * smith) fx.spray('dust', rear.x, rear.y, rear.z, 1, fwx * along * 0.5, 0.5, fwz * along * 0.5, 0.6, 0.05);
        if (Math.random() < 0.06 + 0.2 * smith) fx.spray('chip', rear.x, rear.y, rear.z, 1, fwx * along * 0.6 + rx * side, 1.6, fwz * along * 0.6 + rz * side, 1.2, 0.03);
      }
    } else if (s.grind < 0.5) { this.sparkAcc = 0; this.hopWas = false; }

    // ---- the tyres on the masonry: stone dust streaming off the rear, a lighter veil off the
    // front, and now and then a spark where a knob catches a joint
    if (fx && dt > 0 && s.wallOn > 0.5 && wall > 0.7 && n.RearWheel && n.FrontWheel) {
      // only where rubber meets stone; re-planting after a turret throws a burst
      const grip = s.wallGrip;
      this.dust += dt * (26 + speed * 3.2) * grip + (grip > 0.6 && this.gripWas < 0.4 ? 14 : 0);
      this.gripWas = grip > 0.6 ? 1 : grip < 0.4 ? 0 : this.gripWas;
      const count = Math.floor(this.dust);
      this.dust -= count;
      if (count > 0) {
        // contact points: the tyre's rim toward the wall (the bike's own down)
        const down = v8.set(0, -0.345, 0).applyQuaternion(bikeQ);
        const rear = n.RearWheel.getWorldPosition(v7).add(down);
        const back = speed * 0.22;
        fx.spray('dust', rear.x, rear.y, rear.z, count, -1.6, 0.5, back, 1.1, 0.07);
        if (Math.random() < 0.7) fx.spray('spark', rear.x, rear.y, rear.z, 1 + (Math.random() < 0.4 ? 1 : 0), -2.6, 0.5, back * 1.6 + 3, 2.8, 0.03);
        if (Math.random() < 0.12) fx.spray('chip', rear.x, rear.y, rear.z, 1, -1.8, 0.2, back * 0.6, 1.4, 0.03);
        const front = n.FrontWheel.getWorldPosition(v7).add(down);
        if (Math.random() < 0.45) fx.spray('dust', front.x, front.y, front.z, 1, -1.1, 0.3, back * 0.8, 0.8, 0.05);
      }
    } else if (s.wallOn < 0.5) this.dust = 0;
  }

  anchor(name: 'CapeAnchorLeft' | 'CapeAnchorCenter' | 'CapeAnchorRight', out: Vector3) {
    const o = this.n[name];
    if (o) return o.getWorldPosition(out);
    // fallback: shoulders above the rider position
    out.set(name === 'CapeAnchorLeft' ? -0.13 : name === 'CapeAnchorRight' ? 0.13 : 0, 1.38, -0.04);
    return this.root.localToWorld(out);
  }

  torso(a: Vector3, b: Vector3) {
    if (this.n.Pelvis && this.n.Head) {
      this.n.Pelvis.getWorldPosition(a);
      this.n.Head.getWorldPosition(b);
    } else {
      this.root.localToWorld(a.set(0, 0.95, 0.2));
      this.root.localToWorld(b.set(0, 1.45, -0.1));
    }
  }
}
