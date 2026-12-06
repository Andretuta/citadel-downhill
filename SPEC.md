# SPEC.md — Shared Contract for Citadel Downhill (Infinite Rider)

This is the single source of truth for coordinate systems, scales, interfaces, asset paths, and acceptance gates across all parallel Blender 3D asset pipelines and the WebGPU TypeScript game codebase.

---

## 1. World Coordinate System & Units

- **Units:** 1 unit = **1.0 meter** everywhere (Blender exports with `apply_scale=True`, glTF Y-up).
- **Three.js / Runtime World Axes:**
  - `+Y` = Up
  - `-Z` = Primary downhill travel direction (toward the Grand White Citadel on the horizon)
  - `+X` = Right (toward the Fortress Retaining Wall and Sheer Cliff)
  - `-X` = Left (open sunlit alpine meadow sloping down toward the distant mountain valley)
- **Blender Authoring Convention:**
  - Standard Blender Z-up (`+Z` up, `+Y` forward -> glTF exporter automatically converts to Three.js Y-up where Blender `+Y` becomes Three.js `-Z`, Blender `+X` stays `+X`, Blender `+Z` becomes `+Y`).
  - **Critical Export Rule:** Every Blender script must export with `export_yup=True`, verify re-import bounds, and write `stats.json` reporting Three.js-space `(width_X, height_Y, depth_Z)` and pivot location.

---

## 2. Canonical Lighting & Atmosphere Constants

Shared verbatim between Blender comparison renders and the WebGPU runtime (corrected against frame shadows per `docs/GAME_DESIGN_AND_SHADER_DIRECTION.md` §0):

- **Sun Direction (Three.js world vector toward sun):** `normalize(0.79, 0.47, 0.39)` (~28° elevation: low raking afternoon side-light from the upper right and a little behind the camera. The fortress wall and turrets throw a 24–32 m shadow down the right of the meadow, the wall's meadow face is wholly in cobalt sky shadow, and only merlon caps, turret crowns and the turrets' sunlit shoulders take direct sun). Was `normalize(0.60, 0.66, 0.45)` (~41°), which left the wall shadow a 12 m strip; lowered against frames 01 / 03 / 05 / 07 / 14.
  - In Blender Z-up (before glTF Y-up conversion): sun comes from `normalize(0.79, -0.39, 0.47)`.
- **Cliff Shadow Rule:** `Cliff_Basalt` MUST NOT cast shadows onto the rideable meadow (physically it would shade the entire valley; in the reference only the fortress wall and turrets cast shadows on the grass). The one place its shadow is drawn is the grass embankment between the parapet and the cliff foot, whose upper half lies in it (`Terrain.ts` `spurShade`).
- **Sun Color:** `#FFF9EC` (warm ivory; no ACES/AgX tone mapping so saturated cobalt reaches display unaltered; soft knee above 0.90 + dither).
- **Sky Zenith Color:** `#2548E5` (holds flat above 28° elevation)
- **Sky Mid Azure:** `#4883EF` (~9° elevation)
- **Sky Horizon Color:** `#CDC6FA` (lilac horizon at 0°, `#C2CEFE` ice-periwinkle at 1.2°)
- **Shadow Fill Color (Citadel & Stone):** Citadel shadow tracks `skyColor(viewDir)` directly behind it (`#385CE6` core); Fortress stone uses cobalt block faces (`#232F67`–`#4F59B4`) over green-black mortar (`#18280F`).
- **Meadow Grass Palette:** Lit `#5E8D2A`–`#9CB84B` / Grazing lime-gold sheen `#B1BE2E` / Cast shadow `#1B2D0B`–`#243A11`
- **Cape Accent Color:** `#EF5622` sunlit / `#A83A08` fold shadow (exempt from cobalt sky fill; only warm orange accent in the entire world, including UI & VFX).

---

## 3. Hero Asset Contracts & File Locations

All production GLBs export to `public/assets/models/` and optional baked textures to `public/assets/textures/` (or embedded in GLB when small). Blender build scripts live in `blender/`.

### Asset A: Grand White Citadel (`blender/citadel/build_citadel.py`)
- **Output GLB:** `public/assets/models/citadel.glb`
- **Review Outputs:** `blender/citadel/review_compare.png` (side-by-side vs `$IR_REFERENCE_DIR/crops/castle_f01.png`), `blender/citadel/review_turnaround.png`, `blender/citadel/stats.json`
- **Scale & Pivot (Three.js space):**
  - Pivot at `(0, 0, 0)` = center-base of the Citadel footprint (where the Mega-Arch foundation meets ground elevation).
  - Overall footprint: `X` width `~520 m` (with cascading foothill cluster extending `-320 m` to the left and main arches/cliff-anchor extending `+200 m` to the right), `Y` height `~460 m` (so when placed ~1100 m ahead on the horizon it fills the exact monumental frame ratio of `frame_01.png`!), `Z` depth `~260 m`.
- **Triangle Budget:** `60,000` to `140,000` triangles (rich true silhouette geometry: concentric archivolts, fluted drum tower, corbels, 250+ foothill buildings/domes, needle spires, inner arch spire!).
- **Materials & Vertex Attributes:**
  - Clean PBR + **baked vertex-color AO (`COLOR_0`)** or baked Cycles AO texture (`citadel_ao.png`) so the WebGPU stylized shader gets crisp cobalt-blue crevice shading across every flute, arch recess, and foothill street!
  - Material names (exact, used by runtime stylized shader hook):
    - `Citadel_Limestone` (main white stone — alabaster lit, vivid cobalt shadow)
    - `Citadel_DomeCream` (warm cream-gold dome crowns)
    - `Citadel_DarkRecess` (deep window slits & arch shadow interiors)

### Asset B: Fortress Wall, Turrets, Cliff & Gameplay Architecture Kit (`blender/fortress/build_fortress.py`)
- **Output GLBs:**
  - `public/assets/models/fortress_wall_bay.glb`: Modular 24 m long retaining wall bay (`X` thickness `6 m`, `Y` height `14 m`, `Z` length `24 m`, pivot at bottom-left-front corner on the meadow edge `x=0, y=0, z=0`, extending along `-Z` to `-24 m` and into cliff `+X`). Includes beveled stone masonry relief, sloped battered base, crenellated merlons, and a top walkway!
  - `public/assets/models/fortress_turret_large.glb`: Hero cylindrical machicolated turret (`diameter 9 m`, `height 18 m`, pivot at base center `y=0`), with projecting stone corbel brackets and battlemented crown matching `wall_cliff_f01.png`.
  - `public/assets/models/fortress_turret_small.glb`: Secondary cylindrical watch turret (`diameter 4.8 m`, `height 14 m`, pivot at base center `y=0`).
  - `public/assets/models/cliff_slab.glb`: Modular towering fractured vertical basalt cliff section (`X` depth `60 m`, `Y` height `240 m`, `Z` length `80 m`, pivot at bottom-left-center) with dramatic craggy vertical striations.
  - `public/assets/models/aqueduct_arch.glb`: Rideable stone aqueduct / viaduct span (`X` width `9 m` deck, `Y` height `18 m`, `Z` length `36 m`, pivot at deck center `y=0` so piers extend down to `-18 m`) with low grindable stone parapets (`height 0.75 m`) and Citadel-style stepped concentric arches!
  - `public/assets/models/gate_arch.glb`: Monumental flow-line checkpoint arch (`X` span `18 m` clear opening, `Y` height `26 m`, `Z` depth `5 m`, pivot at ground center) echoing the Citadel's stepped archivolt + flanking vertical lancet ribs.
  - `public/assets/models/bastion_ramp.glb`: Weathered stone sloped launch ramp (`X` width `8 m`, `Y` height `4.2 m`, `Z` length `18 m`, pivot at entry base center `y=0`, rising smoothly along `-Z`) seamlessly styled in coursed limestone.
- **Review Outputs:** `blender/fortress/review_compare.png` (side-by-side assembled wall+turrets+cliff vs `$IR_REFERENCE_DIR/crops/wall_cliff_f01.png`), `blender/fortress/review_kit.png` (contact sheet of all 7 kit pieces), `blender/fortress/stats.json`.
- **Material Names (exact):**
  - `Fortress_Stone` (weathered coursed limestone; `COLOR_0.r` = AO, `COLOR_0.g` = block-face vs mortar mask [1=block, 0=mortar], `COLOR_0.b` = organic moss/weathering mask [0=clean, 1=heavy moss] for exact runtime cobalt-block + green-black mortar + moss shading!)
  - `Fortress_TrimLight` (brighter sunlit merlon/arch trim stone; same `COLOR_0` channel layout)
  - `Fortress_Moss` (3D creeping moss pads, lichen curtains, and grass tufts clinging to wall bases, buttresses, turret ledges, and masonry crevices; rich shadowed forest/olive green `#1D3310`–`#466E1E` so walls feel ancient and overgrown just like `wall_cliff_f01.png`!)
  - `Cliff_Basalt` (dark vertically fractured cliff rock with sky-blue highlight facets and sparse moss pockets in crevices)

### Asset C: Hero Rider & Bicycle (`blender/rider/build_rider.py`)
- **Output GLB:** `public/assets/models/rider_bike.glb`
- **Review Outputs:** `blender/rider/review_compare.png` (rear 3/4 view matching `$IR_REFERENCE_DIR/crops/rider_f06.png`), `blender/rider/review_turnaround.png`, `blender/rider/stats.json`.
- **Scale & Pivot (Three.js space):**
  - Pivot at `(0, 0, 0)` = ground contact midpoint directly under the rear wheel contact patch (or wheelbase center; explicitly: **wheelbase midpoint at ground `Y=0`**, bike facing `-Z`).
  - Realistic bicycle proportions: wheelbase `1.04 m`, wheel outer radius `0.35 m` (700c wheel), handlebar height `1.02 m`, rider standing/seated height `~1.62 m` above ground.
- **Hierarchy / Named Pivot Nodes (CRITICAL for Runtime Procedural Animation!):**
  Rather than baking rigid static geometry, the GLB must expose clean named object nodes so the runtime physics/IK controller drives every moving part smoothly at 120fps:
  - `BikeRoot` (origin at ground wheelbase center, facing `-Z`)
    - `FrameGroup` (diamond cobalt frame, saddle, chainstays, rear rack/stays)
      - `ForkGroup` (pivots around steering headtube axis `steerAngle`)
        - `FrontWheel` (spins around local X axis `wheelSpin`)
      - `RearWheel` (spins around local X axis `wheelSpin`)
      - `CrankGroup` (pivots around bottom bracket X axis `pedalPhase`)
        - `PedalLeft` (counter-rotates to stay level)
        - `PedalRight` (counter-rotates to stay level)
    - `RiderRoot` (positioned over saddle; leans/crouches/pumps dynamically)
      - `Pelvis` -> `Torso` -> `Head` (with tousled blonde hair)
      - `ArmLeft` (`UpperArmL` -> `ForearmL`, reaches to left grip)
      - `ArmRight` (`UpperArmR` -> `ForearmR`, reaches to right grip)
      - `LegLeft` (`ThighL` -> `ShinL` -> `BootL`, IK-solved or driven to `PedalLeft`)
      - `LegRight` (`ThighR` -> `ShinR` -> `BootR`, IK-solved or driven to `PedalRight`)
      - `CapeAnchorLeft`, `CapeAnchorCenter`, `CapeAnchorRight` (Empty nodes on shoulders/collar where the runtime Verlet cloth cape attaches!)
- **Material Names (exact):**
  - `Bike_FrameCobalt`, `Bike_TireGum`, `Bike_TireTread`, `Bike_MetalAlloy`, `Bike_DarkTrim`
  - `Rider_SuitWhite`, `Rider_Skin`, `Rider_Hair`, `Rider_Boots`

### Asset D: Western Alpine Range & Spruce Impostor (`blender/mountains/`)
- **`public/assets/models/alpine_range.glb`** (`build_mountains.py`): one primitive, ~50k triangles, material `Alpine_Mountain`, embedded 2K albedo + erosion normal. Three.js bounds `X -1800..0`, `Y 0..531`, `Z -4200..600`, pivot at the range foot. `COLOR_0` is linear data: `R` cavity / sky visibility, `G` snowfield, `B` depth tier (`0 / 0.5 / 1`).
  - **Runtime (`src/render/objects/Mountains.ts`):** origin at world `(-2150, 150, 120)` (`ALPINE.origin`), sheared `+0.08 m` of height per metre of local `+Z` so the foot follows the valley's fall and stays buried under the plain. Drawn twice in **one** instanced draw call: the second instance is mirrored about the far end and swung 18 degrees to close the head of the valley. The painted sky-shader ridges, foothills and spruce teeth are gone; nothing in `skyColor.ts` draws a horizon feature.
- **`public/assets/impostors/pine_impostor_{albedo_alpha.png, normal_depth.png, data.json}`** (`bake_tree_impostors.py`): 8 x 8 upper-hemisphere octahedral atlas of one four-tree copse, 256 px cells, 2048 px atlases, top-left origin (`flipY = false`, never premultiplied). Albedo is sRGB with linear coverage in alpha; the geometry atlas is linear `RGB = 0.5 + 0.5 * normal` (glTF Y-up) with axial depth in alpha.
  - **Runtime (`src/render/objects/PineForest.ts`):** `PINES.count` (600) copses = 2,400 trees in **one** instanced draw call, cut into the baker's eight strips, three-capture barycentric blend with two depth-parallax steps per capture, alpha-to-coverage under the scene pass's 4x MSAA. Copses stand on the GPU terrain height west of the rideable meadow (`x -215 .. -1900`) and wrap toroidally along the valley, so the Descent and Endless share them.

---

## 4. Technical Stack & Application Architecture

- **Runtime:** Vite 6 + TypeScript + Three.js (`three/webgpu` + `three/tsl`) — pure TypeScript/Three.js architecture (zero React overhead in the 120fps frame loop, optional minimal crisp DOM/CSS HUD overlay for razor-sharp typography).
- **Physics & Riding Feel:** Custom deterministic high-rate fixed-timestep (`120 Hz`) downhill bicycle + flow-arcade physics engine (explicit terrain heightfield + analytic/BVH collider support for aqueducts, ramps, grind parapets, and wall-ride surfaces, plus trajectory-assisted landing/grind snapping inspired by Shopify's skate game!).
- **Cape Simulation:** Real-time Verlet/XPBD spring cloth mesh (`14x10` subdivided silk cape attached to `CapeAnchor*`) driven by rider world velocity, turn bank centrifugal pull, jump updraft, and procedural wind gusts, shaded with custom translucent backlit vermilion TSL shader.
- **Audio Engine (as shipped: real recorded CC0 samples only, no synthesis; see `public/assets/audio/CREDITS.md`. Original plan:)** Procedural Web Audio API synthesizer + layered ambient wind/grass-tire foley/freehub clicks/grind stone-scrape/jump whoosh/uplifting harmonic synth pad that breathes dynamically with speed, air time, and flow combo multiplier.
- **Verification Harness:** Automated headless Edge/Playwright WebGPU screenshot & telemetry capture script (`scripts/verify_ground_truth.mjs`) that captures 1080p frames (establishing shot matching `frame_01.png`, close action shot matching `frame_06.png`, mid-air/grind shot, wide alpine shot matching `frame_11.png`), measures real frame times / FPS / draw calls, and asserts zero console/WebGPU errors.

---

## 5. Quality Gates (Definition of Done)

1. **Pillar 1 (Visual Bar):** Side-by-side comparison of our live 1080p WebGPU establishing frame against `frame_01.png` and `frame_06.png` matches the sky clarity & pale horizon, monumental Citadel detail & cobalt-shadow alabaster glow, fortress wall/turret/cliff contrast, wind-streaked wildflower meadow, and vivid billowing red-orange cape.
2. **Pillar 2 (Gameplay & Feel):** Not a boring passive infinite runner. Features tactile downhill speed-carving, terrain crest pumping, bunny-hop/ramp launches, mid-air style tricks & grabs, stone parapet grinding, fortress wall-riding, wind-boost flow chains, and a curated multi-zone **Descent to the Citadel** course (with both **Flow Run / Time Attack** through scenic hillside zones into the Citadel Gate AND **Endless Free-Ride** mode) where every control feels crisp, forgiving, and kinetic.
3. **Pillar 3 (Performance):** Sustains >= 90–120 FPS at 1080p on RTX 4070 with WebGPU active, clean draw-call budget (< 120 draw calls), zero hitching, lean asset footprint.
