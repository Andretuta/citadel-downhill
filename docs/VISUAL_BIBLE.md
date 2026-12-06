# Visual Bible: Citadel Downhill

This document defines the complete visual architecture, color math, lighting rules, architectural grammar, and asset production pipeline for recreating and expanding the world of the reference video (`@hi_personality`, "feeling free", 1920x1080 60fps). Every shader, 3D asset, terrain slope, and post-processing pass in the game must satisfy the numbers and structural rules here.

---

## 1. Visual Hierarchy and Composition

Every camera frame in the game is built on a four-layer depth stack. If any layer is flattened, desaturated, or poorly separated in value, the scene loses its sense of scale.

| Layer | Screen Share | Value Range | Temperature | Role |
|---|---|---|---|---|
| 1. Sky dome + alpine horizon | 30% to 45% | Mid-high saturated zenith to pale luminous horizon | Pure cool cobalt to ice-lavender | Clean negative space that makes the white citadel glow |
| 2. Grand White Citadel | 20% to 35% | Blazing alabaster highlights (`#FAF8EF`) vs vivid cobalt shadows (`#385CE6`) | Warm-white lit / electric-blue shadow | Monumental focal landmark and destination |
| 3. Dark cliff + fortress retaining wall | 15% to 25% | Deep dark rock (`#172315`) + weathered blue-shadowed masonry (`#2E3B91`) | Cool dark anchor | High-contrast right-side frame that leads the eye into the citadel |
| 4. Sunlit meadow + hero rider | 25% to 40% | Warm yellow-green sunlit grass (`#6E9B2F` to `#99B54B`) + dark crisp shadows (`#1E3010`) + vermilion cape (`#EF5622`) | Warm foreground + single red-orange accent | Speed cue, kinetic foreground, immediate player readability |

### Composition Rules

1. **Diagonal leading lines.** The fortress retaining wall and the slope of the meadow sweep diagonally from the right foreground toward the lower center-left horizon, aiming straight at the base of the Citadel.
2. **Dark-against-bright silhouette framing.** The shadowed cliff face on the right acts as a dark curtain behind the retaining wall so the blazing white Mega-Arch of the Citadel snaps out with maximum luminance contrast.
3. **One warm accent rule.** The rider's vermilion-orange cape (`#EF5622`) and amber gumwall tires (`#C98A32`) are the only saturated warm-orange hues in the world. Nothing in the environment (no red flags, no orange rocks, no warm buildings) may compete with the cape.
4. **Scale through repetition and birds.** Tiny white birds wheeling around the Mega-Arch and upper spires, plus hundreds of stacked foothill buildings descending to the left, sell the kilometer-scale height of the Citadel.

---

## 2. Exact Color Palette (Sampled from Reference 1080p Frames)

All hex values below were measured directly from `frame_01.png`, `frame_06.png`, `frame_11.png`, and `frame_14.png`.

### Sky and Atmosphere
- **Sky zenith (top):** `#2548E5` (saturated ultramarine cobalt, zero grey cast)
- **Sky mid-altitude:** `#305CEA` to `#3E72EE`
- **Sky lower band:** `#5D96F1` to `#7BAEF8`
- **Horizon haze band (bottom 12% of sky):** `#B8C7FC` to `#D8DDFE` (pale, clean, luminous ice-periwinkle)
- **Distant cirrus wisp (sparse, 1 to 2 streaks max on left):** `#E5E8FF` at 35% to 55% opacity
- **Distant alpine mountains (far left):** `#7E97DB` (shadow faces) to `#C6CCFA` (haze-merged ridges)

### Grand White Citadel
- **Sunlit alabaster stone:** `#FAF8EF` to `#FFFDF8` (warm cream-white, never sterile blue-white)
- **Dome golden-cream highlight:** `#FFF9DC` (subtle warm sunlit crown bloom)
- **Primary shadow face (sky-filled):** `#385CE6` to `#4465EA` (vivid royal cobalt, matching mid-sky!)
- **Deep arch recessed shadow:** `#3155E8` to `#3A60EC` (luminous blue, never black)
- **Foothill haze fade (left base):** blends smoothly from `#FFFFFF` / `#5A7AF0` into `#C8CEFA`

### Fortress Wall and Sheer Cliff
- **Wall sunlit limestone rim (merlons, turret crowns):** `#EAE3E4` to `#F5EFEF`
- **Wall weathered stone midtone:** `#4E5A8A` to `#7881A8`
- **Wall mortar and deep shadow faces:** `#25327A` to `#2E3B91` (strong cobalt sky fill)
- **Cliff dark rock core:** `#172315` to `#1E2B2E`
- **Cliff vertical sky-lit rock striations:** `#2E3B91` to `#4150B5`

### Meadow, Grass, and Wildflowers (Volumetric Canopy Depth)
- **Deep canopy root occlusion (critical for volumetric feel!):** `#1C340B` to `#2B4D12` inside the lower 35% of the grass canopy so blades sit in rich shaded depth rather than flat neon turf
- **Sunlit meadow mid-body:** `#48761D` to `#659228` (rich saturated alpine emerald, darker and deeper than flat lime)
- **Sunlit yellow-green curved blade tips & swells:** `#82A933` to `#98B744` (only on upper sunlit curved tips & wind crests)
- **Dappled hillside shade troughs:** `#2B4E12` to `#3C6619`
- **Cast shadows on grass (wall, turrets, rider) & parted tire furrow:** `#142408` to `#1E330D` (crisp, deep pine-black exposing shaded roots behind the wheels)
- **Wildflowers (tucked inside grass depth, partially shaded):** `#F5F6D8` (white daisies) and `#EBE065` (buttercup yellow)
- **Wall & cliff moss color grade (reference-matched, NEVER neon green):** `#15250B` (deep damp core) to `#2E4D15` (muted olive-pine cushion highlight)
- **Far-left ridge spruce silhouettes:** `#2F5019` to `#3E6622`

### Hero Rider, Bicycle, and Cape
- **Cape sunlit core:** `#EF5622` to `#F56835`
- **Cape fold shadow:** `#A83A08` to `#C4430F`
- **Rider white jersey and pants (lit):** `#F2F6FF`
- **Rider white kit (shadow side):** `#96A3D6` to `#A8B3DE` (picks up blue sky bounce)
- **Rider hair:** `#8C6232` (lit golden-brown) / `#4A3114` (shadow)
- **Rider boots and saddle:** `#2A2118`
- **Bicycle frame:** `#2957D8` (cobalt blue) with crisp `#D8E6FF` specular edge
- **Bicycle gumwall tires:** `#C98A32` (warm amber-tan sidewall) with `#2C2822` tread

---

## 3. Lighting, Shadow, and Shading Formula

Standard PBR with neutral grey ambient light or ACES tone mapping will **fail** this look. It turns the Citadel into dull grey concrete, shifts `#2548E5` cobalt toward purple, and makes the grass look muddy. Our WebGPU Three Shading Language (TSL) shaders enforce five exact rules (see `docs/GAME_DESIGN_AND_SHADER_DIRECTION.md` §1 for the full node graphs and 13-stop sky LUT):

1. **Directional Sun Key (Corrected from Reference Cast Shadows):**
   - Direction vector (world space, Y-up, -Z forward toward Citadel): `normalize(0.79, 0.47, 0.39)` (low raking afternoon sun from the upper-right and slightly behind the viewer at ~28° elevation; it was `normalize(0.60, 0.66, 0.45)`, ~41°, until the reference's long shadows were measured). This casts the rider's shadow long to screen-left, puts the fortress wall's meadow-facing masonry wholly into rich cobalt shadow while throwing a 24–32 m shadow down the right of the meadow, lights turret crowns on their right, and splits the Citadel cleanly into ~50% sunlit alabaster and ~50% sky-blue shadow!
   - **Cliff shadow exclusion:** `Cliff_Basalt` never casts shadows onto the meadow; only the fortress wall, turrets, and foreground structures cast shadows on the grass.
   - **No tone mapper (`NoToneMapping`):** Render to linear `rgba16float`, apply a channel-wise soft knee only above `0.90`, and finish with triangular +/-1 LSB dither + 1.2% blue-noise grain so `#2548E5` cobalt reaches the screen pure and band-free.
2. **Shadow Is Sky (The Core Secret):**
   - The Citadel's shadow band samples the exact `skyColor(viewDir)` directly behind it at every elevation, so shadowed stone reads as a luminous window into the sky (`#385CE6` at the arches, lightening to `#7883EC` down at the foothills).
   - Every dark in the picture (cliff crevices, fortress mortar, grass shadows, rider shadow) is **green-black (`#18280F`–`#1C2C2B`)**, never neutral black.
   - The vermilion cape (`#EF5622`) is exempt from blue sky fill; its folds darken warm red-brown (`#A83A08`), never cobalt.
3. **Crisp Shadow Terminators + High-Resolution Ground Shadows:**
   - Ground shadows from the retaining wall, turrets, and rider use a tight 2048x2048 player-following dynamic shadow map blended into a pre-baked static sun-ceiling height texture (`r16float`) for long-range wall/turret shadows across the entire 3.2 km hillside.
   - Shadow tint on grass multiplies into deep saturated pine-olive (`#1B2D0B`–`#243A11`).
4. **Sky Hue Path & Height-Stratified Aerial Perspective:**
   - The sky stays flat cobalt (`#2548E5`) above 28° elevation, swings through clean saturated azure (`#4883EF`) around 9° (avoiding muddy grey midtones), and drops steeply into ice-periwinkle (`#C2CEFE`) at 1.2° and a thin **lilac horizon kiss (`#CDC6FA`)** at 0°.
   - Altitude-decayed valley haze hugs the lower foothill town and distant alpine ridges while upper spires punch razor-sharp into the zenith.
5. **Ground-Only Motion Blur & Selective Dome Bloom:**
   - Only sunlit `Citadel_DomeCream` and peak alabaster highlights exceed the `0.95` bloom threshold (strength `0.18`).
   - At speed, **only the meadow blurs** (blade velocity-stretching + ground-masked 8-tap reprojection blur, suppressed around the rider). The Citadel, fortress wall, sky, and rider remain razor sharp.

---

## 4. Architectural Design Grammar (How to Build the Citadel and Expand the World)

To hit the visual bar on the Citadel AND generate cohesive gameplay landmarks (aqueducts, sky-arches, waystation shrines, fortress gates, viaduct ramps), every piece of masonry in this civilization obeys a strict modular grammar inspired by **Romanesque drum fortifications + High Gothic soaring arches + Mediterranean stepped hilltop cities**.

### The Five Architectural Tiers of the Grand Citadel

1. **Tier 0: Foothill Cluster Town (Elevation 0% to 28% of Citadel height)**
   - Dense terraced cascade spilling diagonally down the left flank at a `36°` to `42°` slope.
   - Composed of 250+ clustered white masonry volumes: rectangular stepped houses, buttressed retaining walls, narrow vaulted arcades, and 25+ varied small hemispherical domes.
   - Must read as dense, organic, irregular cluster steps (never a smooth cone or uniform grid!).

2. **Tier 1: Mid-Citadel Palaces and Hero Basilica Dome (Elevation 22% to 48%)**
   - Multi-story palatial blocks with recessed vertical blind-arch bays (3 to 7 arches per facade), stringcourse cornices, crenellated walkways, and a prominent bright cream-lit **Ribbed Basilica Dome** sitting right in front of the lower central triumphal arch.

3. **Tier 2: The Hero Fluted Drum Keep (Center-Left Anchor, Elevation 35% to 70%)**
   - Massive cylindrical shaft wrapped in 24 to 32 deep vertical pilasters/flutes.
   - Crowned by a strongly cantilevered **corbeled machicolation collar** (deep shadowed arches between projecting stone brackets) topped by a parapet ring and a smooth pale-cream hemispherical dome.

4. **Tier 3: Stacked Twin Triumphal Mega-Arches (Center-Right Hero Silhouette, Elevation 32% to 100%)**
   - **Lower Arch Bridge:** Tall semicircular arch with coffered/stepped soffit, topped by a horizontal colonnaded gallery bridge connecting left and right citadel wings.
   - **Upper Colossal Mega-Arch:** Spans roughly 35% of the entire Citadel width! Features **5 concentric stepped recessed archivolts** (creating crisp concentric shadow rings!), flanked left and right by towering vertical lancet blind-arcades and crowned by a tall vertical colonnade frieze spanning above the arch keystone.
   - **Inner Recessed Cathedral Spire:** Positioned *behind* the Mega-Arch void so it floats dramatically in the blue arch opening, delivering unmistakable 3D parallax as the player rides across the hillside!

5. **Tier 4: Needle Spire Cluster and Upper Twin Towers (Elevation 55% to 115%)**
   - Left cluster: 3 staggered soaring Gothic towers (outer lower spire, middle tall main spire, inner mid-height buttressed tower) with clustered corner pinnacles, steep pyramidal roofs, and ultra-slender vertical finial needles piercing the sky.
   - Upper-right flanking towers: Colossal fluted rectangular piers rising above the Mega-Arch frieze, framing the upper edge of the silhouette.

### Reusable World-Asset Vocabulary (Same Civilization, Gameplay-Ready)
Using `blender/common/arch_kit.py`, every gameplay structure across the hillside shares these exact architectural signatures:
- **Fortress Retaining Wall (`fortress_wall`):** Coursed ashlar/rubble limestone with recessed mortar relief, tooth-like crenellations, and alternating large machicolated round turrets + small watch turrets.
- **Ancient Viaduct / Aqueduct Bridges (`aqueduct_segment`):** Stepped concentric semicircular arches with flat rideable stone decking, low parapet grind-rails, and fluted piers.
- **Waystation Arch Gates (`gate_arch`):** Miniature echo of the Citadel's stepped archivolt + flanking lancet ribs; acts as flow-line boost/checkpoint gates across the meadow.
- **Cliffside Bastion Ramps & Stone Ledges (`ramp_bastion`):** Weathered sloped stone buttresses jutting from the fortress wall so players can launch off them, wall-ride the retaining wall, or grind the crenellated parapets!

---

## 5. Adapting the AnyMachine Pipeline for World Assets

Following `apekshik/anymachine` Part 2 (`PIPELINE.md`), we enforce a strict code-driven Blender 5.3 asset pipeline:

1. **No raw image-to-3D slop.** Every hero asset is generated by a deterministic headless Blender Python script (`blender -b --factory-startup --python build_<asset>.py`) built on `blender/common/arch_kit.py`.
2. **Real silhouette geometry + baked micro-detail.** Anything visible in silhouette (archivolts, flutes, corbels, merlons, dome ribs, spokes, handlebars) is true 3D geometry. Fine stone courses, bevel edges, and ambient cavity shading are baked using Blender 5.3 Cycles OptiX on the local RTX 4070 (`AO` + `Normal` + `Albedo/Roughness` maps or crisp vertex-color AO + tiling stone normal maps).
3. **Mandatory Reference Comparison & Multi-Pass Critique.** Every asset script outputs:
   - `review_compare.png`: side-by-side comparison of the asset rendered from the **exact reference camera angle & sun angle** right next to the cropped reference frame (`$IR_REFERENCE_DIR/crops/*.png`, default `blender/ref/crops/`, not distributed), PLUS a 4-view orthographic/3Q turntable sheet.
   - `stats.json`: exact triangle count, bounding box in meters, material count, and export verification.
4. **Ruthless Defect Loop.** Pass 1 is expected to be too plain or too regular. We inspect `review_compare.png` directly, write a numbered defect list (missing arch depth, insufficient foothill density, wrong turret corbel ratio, etc.), and re-run Pass 2 and Pass 3 until the asset genuinely matches the reference bar.

---

## 6. Performance Architecture (Targeting 4K/1080p 120fps WebGPU)

Inspired by Shopify's 4K 120fps WebGPU browser skate game (`@pushmatrix`), we keep the visual bar high while staying rock-solid at 120fps:

- **WebGPU + Three.js (`three/webgpu` + TSL):** Native WebGPU backend with automatic WebGL2 fallback only if WebGPU is unavailable; zero hand-written GLSL/WGSL duplication via Three Shading Language (TSL).
- **Low Draw Calls via Instancing & Merging:**
  - **Meadow Grass:** 100,000+ GPU-instanced stylized grass blades + wildflower tufts in a player-centered streaming ring (zero CPU per-frame matrix uploads; blade positions, terrain height sampling, wind wave, rider-bend trail, and velocity-streaking computed entirely in a TSL vertex shader!).
  - **Citadel & Fortress:** Clean merged static sub-meshes per material (under 10 draw calls for the entire Citadel, instanced turrets/wall bays for the 2 km fortress retaining wall).
  - **Birds:** Single `InstancedMesh` (80 to 120 animated flapping birds circling the Citadel arch and cliff updrafts).
- **Compressed / Lightweight Assets:** Total runtime asset payload kept lean (under 25 MB), clean GLB exports, procedural/baked hybrid textures with triplanar stone detail where appropriate so close-up walls never look blurry.
- **Crisp Shadow Budget:** Focused 2048x2048 directional shadow frustum tracking the player + secondary broad frustum (or baked AO + sun-ray analytical shadow on distant Citadel/cliff) so shadow cost stays under 0.5 ms!

---

## 7. Procedural Moss, Lichen, and Wall-Flora Growth Model

Random noise blobs on stone look synthetic immediately. Real alpine limestone walls are colonized by bryophytes (cushion moss), dark cyanobacteria runoff streaks, and crevice-rooted meadow grass according to five physical microclimate rules. Both our Blender asset generators and our WebGPU TSL `StoneMaterial` implement this growth field `M(p, N)`:

1. **Mortar-First Seeding (`mortar = 1 - COLOR_0.g`, `crevice = 1 - COLOR_0.r`):**
   - Spores lodge in recessed porous lime mortar and concave corners before creeping outward onto stone faces.
   - Base colonization potential starts along joints and bleeds outward across block margins using ridged cellular growth noise (`cellEdge`), leaving stone centers cleaner until saturation exceeds `0.7`.
2. **Capillary Base Wick (`0` to `2.6 m` above local meadow height):**
   - Rain splash and soil moisture wick upward from the meadow into the battered wall foot and turret plinths.
   - Thickest inside wall-to-turret concave junctions (`AO < 0.55`), tapering irregularly upward with `exp(-h / 1.4)` modulated by vertical mortar channels.
3. **Drip-Line Runoff Streaks (Merlon Gaps, Corbels, Arrow Slits):**
   - Rain sheds off the parapet walkway through merlon embrasures, machicolation slots, and cornice lips, pulling dark damp cyanobacteria and moss down in tapered vertical plumes.
   - Modeled directly from periodic merlon/corbel spacing along the wall tangent: broad under the drip lip, breaking into thin vertical rivulets down the lower courses.
4. **Solar Desiccation vs Sky-Dew Survival:**
   - Direct afternoon sun (`dot(N, SUN_DIR) > 0.25`) bleaches and dries limestone clean; shaded sky-facing surfaces (`dot(N, SUN_DIR) < 0.15`) and upward-tilted ledges (`N.y > 0.35`, collecting morning dew) multiply growth weight by `2.2x`.
   - Result: sunlit turret crowns and merlon tops gleam bright `#F5EFEF` limestone while the shaded meadow-facing wall and under-corbel bays carry rich mossy patina.
5. **Biological Two-Zone Palette & Wind-Swaying Crevice Tufts:**
   - **Damp shadow core:** velvety green-black `#15240B` to `#1E3410` (locking seamlessly into the reference's green-black darks).
   - **Cushion rim & sunlit moss tips:** olive-emerald `#3F691A` to `#5D8827` (catching grazing light on curved moss pillows).
   - **Ledge-rooted grass tufts (`Fortress_Moss` + instanced wall tufts):** where horizontal ledges (`N.y > 0.55`) trap windblown soil along the battered base, stringcourse ledges, and cliff rock shelves, actual 3D grass blades sprout from the masonry and share the runtime's `windDir` / `windBand` sway function so wall flora ripples in sync with the meadow.
