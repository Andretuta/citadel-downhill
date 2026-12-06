// Endless Alpine Flow: a seeded, infinite traverse along the same mountainside (GAME_DESIGN §2.8),
// assembled on the same engine as the Descent: a TrackRecipe, a TrackSpine whose line the phrases
// weave, and the module catalog. Heights stream into a ring-buffer heightfield ahead of the rider,
// time-sliced in 64-row chunks; phrases, wall bays and cliff slots are planned ahead of the rows.
import { Course } from '../Course';
import { Heightfield } from '../Heightfield';
import { paintMap } from '../paint';
import { bakeSunCeiling } from '../sunCeiling';
import { CLIFF_X, WALL_X } from '../types';
import { ENDLESS } from '../../config/tuning';
import { mulberry32 } from '../../core/rng';
import { type TrackRecipe, TrackSpine, TerrainProfile, TerrainComposer } from '../spline';
import { rasterise } from '../stamps';
import { type LevelCtx, fortressWall, escarpment, ridgeCorridor } from '../modules';
import { PHRASES, PhraseComposer } from './phrases';
import { CROSS, VALLEY_GRADE, DESCENT_RECIPE } from './descent';

const GRADE = 0.092;
/** Where the retaining wall (and the terrace it holds) begins, down-course of the start. */
const WALL_START = -140;
/**
 * Provisional rows rasterised past the generated window so it ends on a closed wall head: the head's
 * inset (30) + one wall chunk of overshoot (96) fit inside, and the approach has all but finished,
 * so what the renderer extrudes past the window is plain hillside.
 */
const HORIZON_ROWS = 160;
/**
 * How far above the bench the Citadel and the range are hung in Endless (m). app/Game stands them
 * at their Descent base + (endlessBaseY(z) - 300), ~3.7 km ahead of the rider. The streamed window
 * ends ~1.1 km ahead and its last row runs on to the horizon as a level plane; hung from the bench
 * at the rider they stood ~280 m below the rider, so that plane hid all but the Citadel's spires,
 * which showed as broken white slivers. Hung by this much, their feet meet the plane on the horizon
 * (a few metres below it, so nothing ever shows sky under a foot).
 */
// (280: the Citadel's base stands that far below the start bench in the Descent, 300 -> 20; 14: the
// line's cross-slope drop plus a few metres of burial)
const HORIZON_HANG = 280 - GRADE * 1100 - 14;
export const endlessBaseY = (z: number) => 300 + GRADE * Math.min(0, z) + (z > 0 ? -z * 0.06 : 0) + HORIZON_HANG;

export function endlessRecipe(seed: number): TrackRecipe {
  return {
    name: 'Endless Alpine Flow',
    seed,
    // the same function as endlessBaseY (the Citadel and range ride on it in app/Game)
    elevation: { y0: 300, grade: GRADE, upGrade: -0.06 },
    // a grand meander under the phrases' local weaves: the run starts on the apex of a bend, square
    // to the Citadel, and sweeps the meadow in long S-curves from the wall's shadow to the valley side
    line: { x: -32, clamp: [-110, 6], meander: { amp: 26, wavelength: 1150 } },
    width: 30,
    crossSlope: CROSS,
    valleyGrade: VALLEY_GRADE,
    // one unbroken wall from its buried head to the end of the world
    wall: { spans: [[WALL_START, -1e9]], approach: 120, inset: 30, shoulder: 28 },
    // the cliff swings back into vista bays and out again
    cliff: { offset: CLIFF_X - WALL_X, wander: { amp: 80, wavelength: 620, seed: seed % 997 } },
    ridge: { ...DESCENT_RECIPE.ridge, seed: 13 + (seed % 11) },
  };
}

export class EndlessGenerator {
  readonly course: Course;
  readonly spine: TrackSpine;
  private ground: TerrainComposer;
  private ctx: LevelCtx;
  private composer: PhraseComposer;
  private rowGen = 0;
  private zPlanned = 0; // phrases planned down to this z
  private wallPlanned = WALL_START;
  private cliffPlanned = 120;
  private rimPlanned = 320;
  private chain = 100;
  private phraseCount = 0;

  constructor(seed: number) {
    const hf = new Heightfield(641, ENDLESS.windowRows, 1, -420, 200);
    hf.rowLo = 0;
    hf.rowHi = 0;
    const c = (this.course = new Course('endless', hf));
    c.seed = seed;
    const spine = (this.spine = new TrackSpine(endlessRecipe(seed)));
    this.ground = new TerrainComposer(new TerrainProfile(spine), hf);
    c.spine = spine;
    c.wallBase = spine.y;
    c.start = { x: -10, z: -14, heading: 0 };
    c.zones = [{ name: 'Endless', z0: 1e9, z1: -1e9 }];
    c.lineX = spine.x;
    c.placeHeight = this.ground.height;
    c.stream = (riderZ) => this.stream(riderZ);
    const rnd = mulberry32(seed);
    this.composer = new PhraseComposer(rnd);
    this.ctx = { c, spine, ground: this.ground, rnd, chain: () => this.chain++, difficulty: 0 };
    this.zPlanned = -40;
    // initial window
    this.plan(-1400);
    this.generateRows(Math.min(hf.nz - 1, 1300));
  }

  /** Plan phrases + structures down to zTarget. */
  private plan(zTarget: number) {
    const c = this.course;
    while (this.zPlanned > zTarget) {
      this.phraseCount++;
      this.ctx.difficulty = Math.min(2, this.phraseCount / 12);
      const name = this.composer.next();
      const len = PHRASES[name](this.ctx, this.zPlanned);
      this.zPlanned -= len;
    }
    while (this.rimPlanned > this.zPlanned - 200) {
      ridgeCorridor(this.ctx, this.rimPlanned, this.rimPlanned - 260, { seed: 61 + (c.seed % 7) });
      this.rimPlanned -= 260;
    }
    while (this.cliffPlanned > this.zPlanned) {
      escarpment(this.ctx, this.cliffPlanned, this.cliffPlanned - 80);
      this.cliffPlanned -= 80;
    }
    c.reindex();
  }

  /**
   * Lay wall bays just in time, as rows are generated: down to the provisional horizon head and no
   * further, so no bay ever stands on the extruded ground beyond the window. Four bays a call keep
   * the rhythm (a large turret every fourth bay, watch turrets between); the head bays buried in
   * the hillside carry none.
   */
  private planWall(zTarget: number) {
    const c = this.course;
    while (this.wallPlanned > zTarget) {
      const zTop = this.wallPlanned;
      fortressWall(this.ctx, { turretEvery: 4, spans: [[zTop, zTop - 24 * 4]] });
      this.wallPlanned -= 24 * 4;
    }
    // merge contiguous wall spans
    c.walls.sort((a, b) => b.zTop - a.zTop);
    const merged: typeof c.walls = [];
    for (const w of c.walls) {
      const last = merged[merged.length - 1];
      if (last && Math.abs(last.zBot - w.zTop) < 0.5) last.zBot = w.zBot; else merged.push({ ...w });
    }
    c.walls = merged;
    c.reindex();
  }

  private generateRows(upTo: number) {
    const hf = this.course.hf;
    const r0 = this.rowGen, r1 = Math.min(upTo, r0 + 4096);
    if (r1 <= r0) return;
    this.ground.rasterise(r0, r1);
    // The renderer and sim extend the last row of the window forever. Ended on a plain row, that
    // extrusion carries the wall's 12 m step out to the horizon as a dark slab while the wall bays
    // sink below it. So the window always ends on a provisional horizon chunk in which the wall
    // closes with a buried head: what extends past it is a grass shoulder. The next real chunk
    // overwrites it.
    const r2 = r1 + HORIZON_ROWS;
    const recipe = this.spine.recipe;
    // the real rows assume the wall stands: it must reach the horizon head's inset
    this.planWall(hf.rowZ(r1) - recipe.wall.inset);
    const horizon = new TrackSpine({ ...recipe, wall: { ...recipe.wall, spans: [[WALL_START, hf.rowZ(r1) - recipe.wall.inset]], growIn: 0 } });
    rasterise(hf, r1, r2, new TerrainProfile(horizon).height, this.ground.stamps);
    hf.rowHi = r2;
    hf.rowLo = Math.max(0, r2 - hf.nz + 2);
    paintMap(this.course, r0, r2, { stone: () => 0, lineX: this.spine.x, meanGrade: GRADE });
    bakeSunCeiling(this.course, this.course.casters, Math.max(hf.rowLo, r0 - 40), r2);
    this.rowGen = r1;
    hf.version++;
  }

  /** Called every frame with the rider's z: keep ~900 m generated ahead, prune behind. */
  stream(riderZ: number) {
    const hf = this.course.hf;
    const riderRow = Math.floor(hf.zToRow(riderZ));
    const want = riderRow + ENDLESS.aheadRows;
    if (this.zPlanned > hf.rowZ(want + 300)) this.plan(hf.rowZ(want + 600));
    if (this.rowGen < want) this.generateRows(this.rowGen + ENDLESS.chunk);
    // prune features well behind the rider
    const cut = riderZ + 260;
    const c = this.course;
    const before = c.placements.length + c.rails.length + c.decks.length;
    if (Math.floor(-riderZ) % 50 === 0) {
      c.placements = c.placements.filter((p) => p.z < cut + 60);
      c.rails = c.rails.filter((r) => r.minZ < cut);
      c.decks = c.decks.filter((d) => d.z < cut);
      c.colliders = c.colliders.filter((k) => k.z < cut);
      c.gates = c.gates.filter((g) => g.z < cut);
      c.rings = c.rings.filter((r) => r.z < cut);
      c.casters = c.casters.filter((k) => k.poly[1] < cut + 80);
      c.gaps = c.gaps.filter((g) => g.zBot < cut);
      c.updrafts = c.updrafts.filter((u) => u.z < cut);
      c.layout = c.layout.filter((s) => s.z1 < cut);
      c.jumps = c.jumps.filter((j) => j.lipZ < cut);
      this.ground.prune(cut);
      this.spine.pruneWeaves(cut);
      if (c.placements.length + c.rails.length + c.decks.length !== before) c.reindex();
    }
  }
}
