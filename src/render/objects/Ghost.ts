// Personal-best ghost: a pale lilac ground line and a small white silhouette with no cape.
import {
  Group, Mesh, CapsuleGeometry, TorusGeometry, MeshBasicNodeMaterial, BufferGeometry, Float32BufferAttribute, Line, LineBasicNodeMaterial, Vector3,
} from 'three/webgpu';
import { float } from 'three/tsl';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { FX } from '../../config/look';
import { col } from '../tsl/palette';
import type { GhostTrack } from '../../sim/ghost';

export class Ghost {
  readonly group = new Group();
  private body: Mesh;
  private line: Line;
  private linePos: Float32BufferAttribute;
  private track: GhostTrack | null = null;

  constructor() {
    const rider = new CapsuleGeometry(0.2, 0.75, 4, 8);
    rider.translate(0, 1.15, 0.1);
    const w1 = new TorusGeometry(0.33, 0.03, 6, 20);
    w1.rotateY(Math.PI / 2); w1.translate(0, 0.35, -0.52);
    const w2 = w1.clone(); w2.translate(0, 0, 1.04);
    const geo = mergeGeometries([rider, w1, w2].map((g) => g.toNonIndexed()));
    const m = new MeshBasicNodeMaterial();
    m.colorNode = col(FX.ghostBody);
    m.opacityNode = float(0.32);
    m.transparent = true;
    m.depthWrite = false;
    this.body = new Mesh(geo, m);
    this.body.name = 'ghost';
    this.group.add(this.body);
    const lg = new BufferGeometry();
    this.linePos = new Float32BufferAttribute(new Float32Array(3 * 64), 3);
    lg.setAttribute('position', this.linePos);
    const lm = new LineBasicNodeMaterial();
    lm.colorNode = col(FX.ghost);
    lm.opacityNode = float(0.7);
    lm.transparent = true;
    this.line = new Line(lg, lm);
    this.line.frustumCulled = false;
    this.group.add(this.line);
    this.group.visible = false;
  }

  setTrack(t: GhostTrack | null) {
    this.track = t;
    this.group.visible = !!t && t.samples.length > 8;
  }

  update(time: number, ground: (x: number, z: number) => number) {
    const t = this.track;
    if (!t || !this.group.visible) return;
    const p = new Vector3();
    const h = t.at(time, p);
    if (!h) { this.body.visible = false; return; }
    this.body.visible = true;
    this.body.position.copy(p);
    this.body.rotation.y = h.heading;
    const arr = this.linePos.array as Float32Array;
    for (let i = 0; i < 64; i++) {
      t.at(time + (i - 16) * 0.12, p);
      arr[i * 3] = p.x; arr[i * 3 + 1] = ground(p.x, p.z) + 0.05; arr[i * 3 + 2] = p.z;
    }
    this.linePos.needsUpdate = true;
  }
}
