# Game Design & Shader Direction: Citadel Downhill

Creative direction, look-dev, game feel and module boundaries for the WebGPU build (`three/webgpu` + `three/tsl`).

**Precedence.** `SPEC.md` owns contracts (units, axes, asset paths, node and material names). `VISUAL_BIBLE.md` owns the palette and the architectural grammar. This document owns shading behaviour, camera, game design, physics feel and `src/` layout. Where this document corrects the Bible (§1.2), the correction comes from re-measuring the reference frames and should win.

**Conventions.** All hex values are sRGB display values. Elevation angles are degrees above the horizon. Shader listings are node-graph pseudocode, not final TSL; the TSL names to verify against the installed `three` version are listed in §3.6. Numbers in the tuning tables are starting values, to be tuned by riding, and all of them live in `config/tuning.ts` and `config/look.ts`.

---

## 0. Read this first: one blocking correction

**The canonical sun direction in `SPEC.md` §2 contradicts the reference frames.** `SPEC.md` gives `normalize(-0.62, 0.72, -0.32)`: sun ahead and to the left. Every frame shows the opposite:

| Evidence in the frames | What it implies |
|---|---|
| Rider's shadow falls to screen-left and slightly away from the camera (frames 01, 11, 14) | Sun is to the right (+X) and behind the camera (+Z) |
| The fortress wall's meadow-facing face is in cobalt shadow, and the wall casts a band of shadow onto the meadow | Sun is on the cliff side of the wall (+X) |
| Turret crowns and the camera-facing right half of each turret drum catch warm light; the left half is blue | Sun from the right, slightly behind the viewer |
| The drum keep's left third is cobalt, its right two-thirds white; the Mega-Arch's left inner reveal is white and its right inner rings are periwinkle | Same |
| Rider shadow length is about 1.1x rider height | Sun elevation is about 41 degrees |

**Use `SUN_DIR = normalize(0.60, 0.66, 0.45)`** (vector toward the sun; elevation 41 degrees, 37 degrees behind the +X axis). With the SPEC vector the wall would render sunlit cream and the Citadel's camera-facing facades would be in shadow, which inverts the whole picture. The runtime reads the sun from one constant in `config/look.ts`, so this is a one-line change, but the Blender comparison renders use the same vector and need the same fix.

**The cliff never casts a shadow.** Physically, a 240 m cliff on the sun side would put the whole meadow in shade. In the reference only the wall and turrets shade the grass. Exclude `Cliff_Basalt` from every shadow path (dynamic map and baked ceiling). The cliff face itself is correctly in shadow because it faces away from the sun.

---

## 1. Pillar 1: Look-Dev & Shader Direction

### 1.1 Why frames 01 and 06 feel transcendent

These are the properties that separate the reference from a competent engine scene. Each one is a rule the build must obey.

1. **It is a painting, not a render.** Flat value blocks, hard edges, no gradient ambient occlusion, no soft penumbra, no specular glints. The look is poster-colour gouache. Every lighting decision is a choice between two or three flat tones.
2. **Shadow is sky.** The Citadel's shadow tone (`#3858E4`) matches the sky seen through its arch (`#3358EA`) almost exactly, and its foothill shadows lighten to `#5076EE`-`#7883EC` exactly as the sky behind them lightens toward the horizon. Shadowed stone reads as a window into the sky, so the building appears to be made only of its sunlit planes. About half of the Citadel's area is this sky-blue.
3. **Four value zones, never mixed.** Sky is mid-value saturated blue. The Citadel is high-key (white to mid-blue, nothing darker than `#3155E8`). The cliff and wall hold every dark in the picture. The meadow is saturated mid-high green. The image reads at thumbnail size because these zones never borrow each other's values.
4. **Every dark is green-black.** Cliff core, wall mortar, grass shadow and rider shadow are all `#18280F`-`#1C2C2B`. There is no neutral black and no blue-black anywhere.
5. **One warm accent, and it is exempt from the blue.** The cape's shadows shift toward red (`#A83A08`), never toward cobalt. The rider's white kit, by contrast, takes cobalt shadow exactly like the Citadel: the rider is a small moving piece of the Citadel carrying the only flame in the world.
6. **The sky is clean because of its hue path.** It runs cobalt, then azure, then a sudden thin lilac band at the horizon. It does not blend straight from cobalt to pale; the azure swing in the middle is what keeps it clean.
7. **The horizon sits low in the frame.** In the chase frames the horizon is 63-70% of the way down the frame; in the establishing frame it is 88% down. The camera is low and pitched up. Sky plus Citadel own more than half of every frame.
8. **Only the ground blurs.** At speed the meadow smears into long radial streaks, while the Citadel, wall, sky and rider stay razor sharp. This selective blur is the entire speed language of the reference.
9. **The wall is an arrow.** Wall crest, wall base, shadow edge and the sunlit grass strip under the cliff are four diagonals converging on the Citadel's foot. Keep the wall straight for long stretches so this holds.

### 1.2 Blind spots in `VISUAL_BIBLE.md`

| Topic | Bible says | Frames show | Do this |
|---|---|---|---|
| Sun direction | Upper-left, shadows fall down-right | Upper-right and behind the camera, shadows fall left | `normalize(0.60, 0.66, 0.45)`, see §0 |
| Cliff shadow | Not addressed | Cliff casts nothing on the meadow | Cliff is excluded from shadow casting |
| Horizon colour | Ice-periwinkle `#B8C7FC`-`#D8DDFE` (green above red) | Lilac, red at or above green: `#C9C1FC`, `#CDC6FA`, `#D4C8F9` | Lilac `#CDC6FA` at 0 degrees, `#C2CEFE` at 1.2 degrees |
| Sky gradient | Three bands | Flat cobalt above 28 degrees, slow azure ramp to 6 degrees, steep pale shelf in the last 4 degrees | Stop table in §1.4 |
| Tone mapping | "Soft ACES/AgX-like roll-off" | Palette is display-referred and fully saturated | No tone mapper. ACES pushes `#2548E5` toward purple and AgX desaturates it. See §1.3 |
| Citadel lit stone | Uniform `#FAF8EF` | Three values: warm white 25% of area, lavender half-tone 20%, sky-blue shadow 50% | Three-band ramp, §1.5 |
| Citadel shadow | Fixed `#385CE6`, converging to sky with distance | Tracks the sky colour behind it at every height, at all distances | Sample the sky LUT along the view ray, §1.5 |
| Ground bounce | Olive `#3D5C1A` hemisphere term on stone | No green on any Citadel surface | No ground bounce on the Citadel; a little on the wall's battered base only |
| Fortress midtone | Greyish `#4E5A8A`-`#7881A8` | Saturated `#283669`, `#35428D`, `#4F59B4` block faces over green-black gaps | Two-tone shadow: cobalt faces, green-black mortar |
| Far meadow | Highlights `#8AB03E`-`#9CB84B` | Lime-gold at grazing angles: `#AFBE24`, `#B5C353`, `#C5CC6E` | View-angle sheen term, §1.6 |
| Motion blur | "Subtle" streaking in the grass shader | Heavy, ground-only, lower third of frame | Blade stretch plus ground-masked blur, §1.6 and §1.9 |
| Camera | FOV range only | Low camera pitched up, 6-15 degrees of roll, long lens for grandeur and wide lens for speed | §1.8 |
| Thin features | Not addressed | Needle spires are 1-2 px wide | At 1100 m one 1080p pixel covers about 0.95 m. MSAA 4x and a minimum finial thickness of 0.7 m |
| Warm-accent rule | Environment only | Applies to effects and UI too | Sparks, dust, rings and HUD are white or lilac, never orange |
| Tyre trail | Mentioned as a feature | A dark parted line trails the rear wheel in frames 11 and 14 | Required, not optional |

### 1.3 Colour pipeline rules

These rules exist so that an authored hex value reaches the screen unchanged.

- `renderer.toneMapping = NoToneMapping`, sRGB output. Scene renders to a linear `rgba16float` target so sunlit domes can exceed 1.0 for bloom.
- **Display transform** (last pass, per channel): identity below 0.90, then `0.90 + 0.10 * tanh((c - 0.90) / 0.10)`. Nothing below 0.90 is altered, so palette values are exact.
- **Dither**: add triangular noise of +/-1 LSB before 8-bit output. The sky's red channel moves only 56 code values across about 400 px, which bands visibly without it.
- **Grain**: 1.2% luminance grain, static blue-noise texture, offset per frame. It reads as print texture and hides residual banding. No vignette, no chromatic aberration, no film-grade LUT.
- **Antialiasing**: MSAA 4x on the scene pass. No temporal AA; it would smear the hard edges and fight the ground blur.
- Shader colour math runs in linear. The sky LUT is the exception: its stops were measured in display space, so interpolate between stops in sRGB and convert the result to linear.

### 1.4 (a) Sky dome, horizon, cirrus, ridges

One node function `skyColor(dir)` drives `scene.backgroundNode`, the stone shadow fill, and the haze colour. Because all three read the same function, silhouettes dissolve into the sky with no seam.

**Elevation curve.** Bake these stops into a 256x1 LUT at boot, using monotone cubic interpolation, indexed by `sqrt(saturate(elevation / 90))` so the horizon gets most of the resolution.

| Elevation | Colour | Note |
|---|---|---|
| 90 | `#2140DE` | Very slight deepening overhead |
| 40 | `#2445E3` | |
| 28 | `#2548E5` | Zenith cobalt is fully reached here and holds above |
| 23 | `#2B52E8` | |
| 18 | `#3361EA` | |
| 13 | `#3E74ED` | |
| 9 | `#4883EF` | Azure swing: green channel leads |
| 6 | `#5D96F1` | |
| 4 | `#7AA5F6` | |
| 2.5 | `#98AEF6` | |
| 1.2 | `#C2CEFE` | Ice-periwinkle |
| 0 | `#CDC6FA` | Lilac kiss on the horizon line |
| below 0 | `#CDC6FA` | Matches valley haze |

Closed-form approximation, for reference and for tests: above 6 degrees, `mix(zenith, #5D96F1, pow(saturate((28 - e) / 22), 1.4))`; below 6 degrees, `mix(#5D96F1, #CDC6FA, pow(saturate(1 - e / 6), 1.6))`.

**Why this avoids grey banding.** A direct blend from cobalt to pale passes through dull periwinkle (`#7987F0` at the midpoint). The measured sky instead goes through saturated azure (`#4883EF`) and confines all the pale to the last 4 degrees. With no tone mapper and with dither, there is no step at which chroma drops.

**Cirrus.** One or two long horizontal brushstrokes, never more.
- Mask: 3-octave fbm on `(azimuth * 14, elevation)` (14:1 stretch), `smoothstep(0.62, 0.78)`.
- Elevation window 3-11 degrees. Azimuth window: only the valley side (left of the Citadel). Hard exclusion within 12 degrees of azimuth of the Citadel, so the sky behind the silhouette is always pure.
- Colour `#E5E8FF` at 35-55% opacity, underside tinted `#D4C8F9`. Crisp top edge, soft bottom edge. Drift 0.002 rad/s.

**Alpine ridges.** Draw them inside the sky function as 1D ridge profiles over azimuth, so they cost no geometry and antialias perfectly with `fwidth`.

| Layer | Peak elevation | Lit facet | Shadow facet |
|---|---|---|---|
| Far | 2.2 | `#C6CCFA` | `#B4BEF8` |
| Mid, with snow above 70% height `#F1EEFF` | 3.5 | `#A1AFF7` | `#7E97DB` |
| Near | 2.5 | `#779AF3` | `#4F6ED2` |
| Spruce line (tiny teeth) | 0.6 | `#3E6622` | `#2F5019` |

Facet lighting is the sign of the ridge profile's azimuth derivative relative to the sun azimuth: two flat tones, hard edge. Shift each layer's base by `cameraY * k` (k from 0.00002 far to 0.0001 near) for a trace of parallax during the 300 m descent. Ridges appear only on the valley side; the cliff owns the other side.

### 1.5 (b) Cobalt-shadow stone: Citadel, fortress, cliff

One material family, `PainterlyStone`, with a variant per SPEC material name.

**Shared inputs**
- `N`: world normal (plus triplanar detail normal on fortress and cliff).
- `ao`: `COLOR_0.r`.
- `sunVis`: 0 or 1 with a 1.5 px antialiased edge. Sources: static Citadel shadow map (rendered once at load, 4096 squared, fitted to the Citadel bounds, never updated); dynamic 2048 squared player-following map for the kit pieces; baked sun ceiling (§1.6) beyond the dynamic range.
- `sky = skyColor(viewDir)` with elevation clamped to 2-35 degrees.

**Diffuse ramp.** Three flat bands with antialiased edges (band edge width = `fwidth(ndl)`, clamped to 0.02-0.06).

```
ndl   = dot(N, SUN_DIR)
k     = ndl * sunVis                      // cast shadow forces band C
bandA = step_aa(0.30, k)                  // sun
bandB = step_aa(0.02, k) - bandA          // grazing half-tone
bandC = 1 - bandA - bandB                 // shadow
```

| Material | Band A (sun) | Band B (half-tone) | Band C (shadow) |
|---|---|---|---|
| `Citadel_Limestone` | `#FFFDF6` x 1.03 | `#DAD8F2` | sky fill, below |
| `Citadel_DomeCream` | `#FFF9DC` x 1.15 (blooms) | `#EFE6D8` | sky fill + 8% lightness |
| `Citadel_DarkRecess` | n/a | n/a | constant `#3155E8`. Windows are sky, never dark |
| `Fortress_TrimLight` | `#F5EFEF` | `#C9BFD6` | `#4F59B4` |
| `Fortress_Stone` | `#EAE0D2` | `#8E86B4` | two-tone, below |
| `Cliff_Basalt` | `#C9C2D8` (top rim only) | n/a | striated, below |

**Citadel sky fill (band C).**

```
fill = mix(#385CE6, sky, 0.60)
fill = mix(fill, #858EF1, 0.35 * saturate(N.y))      // up-facing shadow is lighter
fill = mix(fill, #3155E8, 0.55 * (1 - ao))           // crevices go deeper and more saturated
```

Target distribution inside the Citadel's shadow: about half `#3858E4`, a quarter `#586EE8`, a fifth `#858EF1`. AO never darkens toward black; it only deepens the blue. In band A, AO is reduced to 30% strength: sunlight burns out crevices.

**Fortress stone (band C).** The reference wall is cobalt block faces over wide green-black gaps, with dark moss.

```
face   = masonry mask (1 on block face, 0 in mortar)   // baked mask if available, else world-space brick function
facing = saturate(dot(Ndetail, SKY_KEY))               // SKY_KEY = normalize(-0.5, 0.75, 0.35): open sky over the valley
tone   = posterize3(facing) -> #232F67, #2E3B91, #4F59B4
moss   = smoothstep(0.55, 0.70, noise(worldPos * 0.35)) * (0.4 + 0.6 * (1 - ao))
col    = mix(#18280F, tone, face * (1 - moss))
```

Band A appears only on merlon tops, turret crowns and the sun-catching side of each turret drum. Allow a 12% mix toward `#1C2C2B` on the lowest 1.5 m of the battered base as meadow bounce.

**Cliff (band C only).**

```
streak = ridgedNoise(triplanar(worldPos * vec3(0.9, 0.11, 0.9)))   // stretched 8:1 vertically
tone   = posterize4(streak * facing) -> #1C2B13, #263160, #2B3483, #3238AE
rare   = step(0.95, streak) -> #4150B5                            // about 5% coverage
```

Blue should cover 30-45% of the cliff in long vertical drips. The rest is green-black.

**Aerial perspective.** Two terms, applied after the ramp.

```
// 1. Altitude-decayed valley haze (analytic exponential height fog)
H0 = citadelBaseY - 30;  Hs = 60;  beta = 1 / 900
tau = beta * dist * Hs * (exp(-(camY - H0)/Hs) - exp(-(fragY - H0)/Hs)) / (fragY - camY)   // guard near-zero denominator
tau *= smoothstep(150, 600, dist)                 // nothing within 150 m is hazed
haze = skyColor(viewDir with elevation floored at 0.5)
col  = mix(haze, col, max(exp(-tau), 0.08))

// 2. Shadow-to-sky convergence
conv = 1 - exp(-dist / 1400)
col  = mix(col, sky, conv * (bandC * 1.0 + bandB * 0.4 + bandA * 0.1))
```

Expected result from 1100 m: foothill town about 40% dissolved into the horizon, mid-Citadel about 30%, upper spires under 8%. Lit planes stay warm white at every distance. Because the haze colour is the sky directly behind each fragment, the foothill melts into the horizon band exactly as in frame 01.

**Bloom contribution.** Only band A of `Citadel_DomeCream` and the 1.03 limestone exceed the bloom threshold. Nothing else in the world blooms.

### 1.6 (c) Wildflower meadow

**Principle: light the field, not the blade.** Every blade uses the terrain normal for lighting. No per-blade specular or translucency. This is what makes the meadow painterly instead of sparkly.

**Layers and budgets**

| Layer | Instances | Patch | Geometry | Notes |
|---|---|---|---|---|
| Blades | 160,000 | 56 m square, centred 20 m ahead of camera | 5 verts, 3 tris; 5.5 cm wide, 0.28-0.50 m tall | Yaw toward camera within +/-60 degrees so no blade is edge-on |
| Tufts | 90,000 | 200 m square, centred 80 m ahead | 7 verts, 3-blade fan; 22 cm wide, 0.4-0.7 m tall | Fade in from 40 m, out by 180 m |
| Flowers | 24,000 | 120 m square, centred 45 m ahead | Hex disc, 6 tris; 5-9 cm | Density-masked; rejected instances scale to zero |
| Terrain surface | n/a | Whole course | Chunked grid | Carries the look alone beyond 180 m |

About 0.9M triangles, three draw calls, zero per-frame CPU uploads.

**World-stable wrap placement** (vertex stage):

```
cell = vec2(hash(i), hash(i + N)) * L             // fixed per instance
c    = camXZ + camFwdXZ * k                       // patch centre
p.xz = c + mod(cell - c + L/2, L) - L/2           // toroidal wrap; position is stable in world space
fade = 1 - smoothstep(0.42 * L, 0.50 * L, max(abs(p.x - c.x), abs(p.z - c.y)))
```

**Terrain sampling.** One fetch of the terrain texture gives height and normal.
- A half-float texture cannot store 300 m of height at centimetre precision. Store the residual against the analytic mean descent plane (residual within +/-32 m gives about 3 cm precision), or use `r32float` with manual bilinear.
- The CPU physics sampler and the terrain mesh use the same Float32 height array and the same triangulation, so the wheels sit exactly on the rendered ground.
- A second texture, the course map (RGBA8, 1 m per texel), holds: R grass mask (0 on stone decks and paths), G flower density, B line-hint mask (§2.7).

**Colour model** (`t` is height along the blade, 0 at the root):

```
patch = noise(p.xz / 38) * 0.65 + noise(p.xz / 9) * 0.35         // dappled sun patches
root  = mix(#3D661A, #4A751E, patch)
body  = mix(#5E8D2A, #769F34, patch)
tip   = mix(#8AB03E, #9CB84B, patch)
col   = mix(root, body, smoothstep(0.0, 0.5, t));  col = mix(col, tip, smoothstep(0.5, 1.0, t))

sheen = pow(1 - saturate(dot(V, terrainN)), 3)                    // grazing view shows blade tips
col   = mix(col, #B1BE2E, 0.75 * sheen)

gust  = windBand(p.xz, time)                                      // 0..1 travelling wave
col  += #C5CC6E * 0.22 * gust * t                                 // bent blades flash their glossy side

col   = mix(mix(#1B2D0B, #243A11, t), col, sunVis)                // hard, saturated shadow
```

The terrain surface uses the same function evaluated at `t = 0.35`, so there is no visible ring where blades end. Dark low-frequency patches (`#36511A`) at 15% coverage give the mottled depth visible in frame 06.

**Shadows on grass.** Blades do not cast. They receive from two sources, blended at 40-48 m.
- Dynamic map: 2048 squared orthographic, 64 m wide, texel-snapped, tight 2x2 PCF. Casters: rider, bike, cape, nearby wall bays, turrets, aqueducts, gates.
- Baked sun ceiling: at load, sweep the static colliders along the sun direction and store, per terrain texel, the height above ground below which a point is shaded. One `r16float` texture. Any point at world position `p` is shaded if `p.y - terrainH(p.xz) < ceiling(p.xz)`.

The ceiling test works for anything, so the rider, flowers and birds also turn cobalt when they pass into the wall's shadow. That transition, white kit going periwinkle and the cape deepening, then bursting back into sun, is one of the best images the game can produce. With the corrected sun the wall throws a continuous shadow lane about 12.7 m wide.

**Wind.**

```
windDir  = normalize(-0.35, 0, -0.94)                             // prevailing wind blows down-valley
windBand = smoothstep(0.55, 0.9, noise(p.xz * 0.045 - windDir.xz * time * 5.5))
bend     = (0.10 + 0.30 * windBand) * t*t                         // metres at the tip, along windDir
flutter  = 0.02 * sin(time * 9 + hash(i) * 6.28) * t
```

Bands 15-25 m wide sweep across the hillside at 5.5 m/s. They are both displacement and the colour flash above, so the wind is visible as travelling light.

**Velocity streaking.** Two parts, both required.
- Vertex: displace blade and flower tips opposite the camera-relative ground motion by `clamp(speed * 0.022 * flowGain, 0, 0.8 m) * t * edgeWeight`, where `edgeWeight` rises toward the screen periphery and near field. Flowers stretch into white dashes; these dashes are the strongest speed cue in frames 11 and 14.
- Post: ground-masked motion blur, §1.9.

**Tyre trail and wake.**
- Trail map: 512 squared RGBA8, 64 m square, camera-centred, toroidal addressing. Each frame, stamp a segment between the previous and current wheel contacts: RG = trail direction, B = intensity. A decay pass fades it over 8 s.
- Blades read the trail: bend flat and outward across the trail direction, darken toward `#2F4A12`. The result is the dark parted line of frames 11 and 14.
- Landings stamp a 1.2 m disc that springs back over 1.5 s.
- Wake: blades within 1.5 m of the rider lean radially away, scaled by speed.

**Flowers.** 70% daisy `#F5F6D8`, 30% buttercup `#EBE065`. Clumped: `smoothstep(0.55, 0.75, noise(p.xz / 14))` times the course map's flower channel. Heads sit 3 cm above the local blade tip and share the wind function. Daisies show a yellow centre only within 6 m.

### 1.7 (d) Cape

**Shape language.** A short cape, about 1.05 m from collar to hem, 0.42 m wide at the collar and 0.78 m at the hem. It flies as a banner with two or three large folds. No fine wrinkles. From 9 m/s upward it streams horizontally, as in frame 06; at rest it hangs and sways.

**Simulation** (CPU, XPBD, world space, `sim/cape/ClothSim.ts`).
- 11 x 15 particles (10 x 14 quads). Two substeps per 120 Hz tick, four solver iterations.
- Constraints: structural (compliance 0), shear (1e-4), bend across two cells (5e-3). Top row pinned along a shallow arc through `CapeAnchorLeft`, `CapeAnchorCenter`, `CapeAnchorRight`.
- Colliders: torso capsule, head sphere, saddle sphere, rear-wheel disc, terrain.
- Aerodynamics per triangle: `F = 0.5 * rho * Cd * A * dot(vRel, n) * n` with `vRel = wind - particleVelocity`. Tune `Cd` so the cape is horizontal at 9 m/s.
- Turbulence: a travelling wave along the cape's length; wavelength 0.5 m, frequency `3 + 0.25 * speed` Hz, amplitude growing from zero at the collar to 12 cm at the hem. Keep spatial frequency low.
- Because the simulation is in world space with moving anchors, carve inertia and jump lag come for free. Exaggerate them: scale the vertical component of apparent wind by 1.5.

**Behaviour by state**

| State | Cape response |
|---|---|
| Carving | Swings to the outside of the turn; lag about 0.15 s |
| Tuck (Heavy) | Flattens along the back, flutter amplitude -50% |
| Take-off | Snaps down, then floats up to full spread at the apex |
| Glide (Light held in air) | Shape-matching constraint toward a delta-wing rest pose (compliance 2e-3), plus pressure along normals; hem corners pull wide |
| Glide charge nearly spent | Trailing edge flutter rises to 14 Hz and the shape starts collapsing. This is the only glide timer |
| Updraft | Balloons upward, full spread |
| Grind | Hem whips at 10 Hz |
| Stillness (endless mode, flow at zero) | Droops and hangs |

**Shader.** Hard two-tone with a transmission term. No cobalt in the shadow, ever.

```
k     = dot(N, SUN_DIR) * sunVis                       // two-sided: flip N toward the viewer first
lit   = step_aa(0.05, k)
fold  = crease value per vertex from the sim (bend-constraint compression), 0..1
col   = mix(#A83A08, #D94A14, 1 - fold)                // unlit and folds: red-brown, never blue
col   = mix(col, #F25C27, lit * (1 - 0.6 * fold))      // sunlit
col   = mix(col, #7A3206, underside * (1 - lit) * 0.6) // deep underside
trans = pow(saturate(dot(-V, SUN_DIR)), 2) * (1 - lit) // looking through the cloth toward the sun
col  += #FF7E3A * 0.55 * trans                         // backlit silk glows orange
col   = mix(col, #FF8A4A, hemMask * lit * 0.5)         // 1 cm bright hem line
```

In the wall's shadow lane the whole cape dims 22% and shifts to `#C23F12`; it does not take sky fill. Saturation never falls below 0.85 (HSV). The crease value gives hard fold-shadow lines without any normal-map noise.

### 1.8 (e) Camera and motion language

**Two lenses, two meanings.** A wide lens says speed. A long lens says grandeur: narrowing the field of view while pulling the camera back keeps the rider the same size and makes the Citadel swell. The camera director blends between them.

**Chase rig**

| Parameter | Rest | 16 m/s | 26 m/s | 34 m/s |
|---|---|---|---|---|
| Vertical FOV | 50 | 60 | 70 | 76 |
| Distance behind (m) | 4.4 | 5.0 | 5.5 | 5.8 |
| Height above ground (m) | 1.05 | 1.15 | 1.25 | 1.30 |
| Look-ahead along velocity (m) | 4 | 9 | 14 | 16 |
| Rider screen height (fraction of frame) | 0.40 | 0.28 | 0.22 | 0.20 |

- **Framing targets, not pitch angles.** Solve the rig so the rider's hips sit at 72% of frame height from the top (78% at top speed) and the flat-ground horizon falls at 62-70%.
- **Roll**: `0.35 * bikeLean + 0.25 * crossSlope`, clamped to 14 degrees, smoothed over 0.18 s.
- **Position spring**: critically damped, 9 rad/s horizontally.
- **Vertical filter**: follow terrain height through a 0.35 s low-pass, not directly. The rider must visibly rise and fall on screen over rollers; that is how pumping reads.
- **FOV easing**: 0.6 s when widening, 1.2 s when narrowing.
- **Lateral lead**: shift the rider up to 8% of frame width toward the outside of a carve so the turn's inside opens up.
- **Barrel distortion**: `k = -0.04` at FOV above 65, folded into the blur pass. Optional setting.

**Director states**

| State | Trigger | Behaviour |
|---|---|---|
| Chase | Default | Table above |
| Carve cam | Lean above 70% for 0.6 s at 16 m/s or more | Swings 25 degrees to the outside rear, drops to 0.8 m, closes to 3.2 m. Recreates frame 06. Releases in 0.4 s |
| Crest hero | 0.5 s before a crest apex, Citadel within 40 degrees of travel | Drops to 0.7 m and lags 1 m so the rider crests against sky with the Citadel behind |
| Air | Predicted airtime above 0.6 s | Rises 1.2 m, pulls back 1.5 m, FOV +4, look target blends 30% toward the predicted landing point so the landing sits at 75-80% of frame height |
| Grandeur | Authored vista volumes, air apex above 1.2 s airtime | FOV narrows to 40-44, distance grows to hold rider size, Citadel bias doubles |
| Grind / wall-ride | Mode | Offsets 1.5 m away from the rail or wall, rolls 8 degrees toward it |
| Finish | Gatehouse crossed | Low side shot looking up through the Mega-Arch at the inner spire |

**Citadel bias.** When the Mega-Arch's bearing is within 35 degrees of travel, add up to 9 degrees of yaw (eased over 1.5 s) to keep the arch within screen x 0.30-0.66 and y 0.10-0.50. It never overrides the landing view or steering visibility.

**Composition budget.** On zones 1, 2 and 4, sky plus Citadel should cover at least 55% of the frame in at least 80% of grounded frames. `debug/telemetry.ts` reports this so the harness can assert it.

**Readability versus a low camera.** A low camera hides what is behind the next crest. Three counters: authored camera-hint volumes raise the rig up to 1.2 m before blind features; the Air state shows landings; `C` toggles a Classic rig at 2.4 m height for players who prefer it.

**Shake.** Trauma model: `shake = trauma^2 * noise`. Landing trauma is `clamp(impactSpeed / 14, 0, 1)`; grind adds a constant 0.15 at 28 Hz. Limits: 0.8 degrees and 4 cm. Settings slider, including off.

**Opening.** The run starts on the frame 01 composition (recipe in §4.3) and swings behind the rider over 1.6 s. Input is live from the first frame; pressing anything starts the swing early.

### 1.9 Rider, effects and post

**Rider and bike.** Same two-band ramp as stone, at smaller scale.
- `Rider_SuitWhite`: sun `#F2F6FF`, shadow `mix(#A8B3DE, sky, 0.35)`.
- `Rider_Skin`, `Rider_Hair`, `Rider_Boots`: flat lit and shadow pairs from the Bible. Shadow pairs for skin and hair stay warm.
- `Bike_FrameCobalt`: `#2957D8`, with a 1 px `#D8E6FF` edge line on the sun side (the only specular-like mark in the game).
- `Bike_TireGum`: `#C98A32` lit, `#8A5A1E` shadow. Wheels above 12 m/s swap spokes for a 20%-opacity disc.

**Birds.** One instanced mesh, 80-120 white two-triangle birds. They circle the Mega-Arch and, in gameplay, mark every updraft (§2.6).

**Effects palette.** Grass and petal spray on hard carves and landings; stone dust `#DAD8F2` and pinpoint chips `#FFF6D8` on grinds; thin wind lines `#EAF0FF`. Nothing warm.

**Post chain**

1. Scene pass, MSAA 4x, `rgba16float`, with a second attachment holding ground mask and linear depth.
2. Ground motion blur: reproject ground-mask pixels with the previous view-projection; 8 taps along the motion vector, sampling only ground-mask pixels. Strength `smoothstep(14, 28, speed)`, length capped at 9% of frame height, suppressed within a 0.18 radius of the rider's screen position.
3. Bloom at half resolution: threshold 0.95, knee 0.10, three mips, strength 0.18.
4. Display transform, grain, dither.

---

## 2. Pillar 2: A thrilling, replayable game

### 2.1 Design thesis

**Heavy and Light.** The whole game is played with steering and two buttons that mean the same thing everywhere.

| | Heavy (hold) | Light (press or hold) |
|---|---|---|
| On the ground | Tuck: less drag, pump downslopes, charge the hop | Hop, or pop if charged |
| In the air | Dive: fall faster to reach a downslope | Glide: spread the cape and float |
| On a rail | Crouch: faster on descending rails | Hop off |
| On a wall | Hold a lower, faster line | Kick off |

The skill is rhythm: heavy down the faces, light over the crests, heavy again to stomp the landing onto the next downslope. A player who never learns more than this still has a complete game. Tricks, grinds, wall-rides and gates are layers on top.

**Flow is the only currency.** Good riding raises Flow. Flow raises the speed cap, opens the music, and energises the cape. Braking, bailing and dawdling drain it. Speed is both the reward and the risk.

**No death.** A bail is a 0.8 s tumble and a rolling respawn. The punishment is lost time and lost Flow.

**Priority order.** If time runs short, cut from the bottom. Each tier must feel right before the next is started.
1. Carve, pump, pop, land, camera, wind audio.
2. Grind, wall-ride, glide, gates and rings.
3. Tricks, manual, ghosts, endless mode.

### 2.2 Controls

| Action | Keyboard | Gamepad | Notes |
|---|---|---|---|
| Steer | A / D, Left / Right | Left stick X | |
| Sprint; nose down in air | W, Up | Left stick up | Rider auto-pedals up to 12 m/s when upright; sprint reaches 16 m/s |
| Brake; nose up in air | S, Down | LT (stick down for trim) | |
| Heavy | Shift (either) | RT, analog | |
| Light | Space | A or RB | |
| Trick (bike) | E | X | On the ground: manual |
| Style (rotation) | F | B | On the ground: ring the bell |
| Restart run | R | View | Instant, see §2.9 |
| Back to last gate | Backspace | Y | Clock keeps running |
| Camera style | C | Right stick click | Hero / Classic |
| Hide HUD | H | D-pad down | |
| Pause | Esc | Menu | |

The bell on `F` scatters nearby birds and a puff of petals. It has no gameplay function and should ship anyway.

### 2.3 Riding physics

Simulation is deterministic, fixed at 120 Hz, in `sim/` with no rendering imports. The bike is a point mass with heading, lean and pitch, and two terrain samples 0.52 m fore and aft of centre. One gravity constant, `G = 14 m/s^2`, is used everywhere.

**Speed bands**

| Band | Speed |
|---|---|
| Auto-pedal ceiling | 12 m/s |
| Sprint ceiling | 16 m/s |
| Upright terminal on the mean 9% grade | about 16 m/s |
| Tucked terminal on 9% | about 23 m/s |
| Soft cap (extra quadratic drag above) | 26 m/s, +2 per Flow tier, maximum 34 |

Drag: `a = 0.15 + ca * v^2`, with `ca` 0.0043 upright, 0.0021 tucked, 0.0080 sitting up on the brake.

**Carving**
- Lean target `steer * leanMax`; `leanMax` is 42 degrees up to 14 m/s, falling to 36 at 30 m/s, times 0.7 when tucked. Lean follows at 9 rad/s.
- Turn rate `G * tan(lean) / speed`, capped at 2.4 rad/s. At 20 m/s and 40 degrees this is a 34 m radius.
- Grip: lateral demand `speed * turnRate` against `mu * G`. `mu` is 1.15 upright on grass, 0.95 tucked, 1.3 on stone. Over the limit the rear slides, speed scrubs at 0.6x the excess, and grass sprays.
- **Carve snap**: holding 80-100% of the grip limit charges carve energy (full in 0.8 s). Reversing lean through zero within 0.25 s releases it as +0.8 to +2.2 m/s. Linked S-turns therefore generate speed.

**Pumping.** Let `c` be tuck amount (0-1, 0.16 s to engage, 0.12 s to release) and slope be measured along heading.
- Downslope: slope pull is multiplied by `1 + 0.55 * c`.
- Upslope: multiplied by `1 + 0.30 * c` (a penalty), or by 0.80 for 0.5 s after releasing Heavy.
- Correct rhythm on a six-roller set gains roughly 4-5 m/s. Wrong rhythm loses about half that.
- Each correctly pumped roller plays a rising tick. Three in a row is a Rhythm bonus.

**Crests.** Compute slope relative to the local mean grade (40 m low-pass). A crest apex is where that relative slope crosses from positive to negative; authored kicker lips are also apexes.

**Hop and pop**
- Hop: 5.0 m/s along `0.7 * surfaceNormal + 0.3 * up`. Apex 0.89 m, enough to mount a 0.75 m parapet.
- Charge: Heavy held 0.25 s or more adds up to +3.5 m/s.
- Crest Pop: a hop within +/-0.14 s of an apex multiplies the impulse by 1.25 and adds 5% forward speed. Within +/-0.06 s is Perfect: another 5%.
- Releasing Heavy at an apex without pressing Light gives a small pop (`2.5 * charge` m/s), so the rhythm works with one button.
- Jump buffer 130 ms; coyote time 110 ms.

**Air**
- Gravity 14 rising, 17.5 falling, 23.8 while diving (Heavy).
- Steer: 4 m/s^2 of lateral air control. W / S: +/-12 degrees of pitch trim.
- A trajectory predictor integrates the arc up to 2.5 s ahead every tick and returns landing point, landing normal and time to land. The landing assist, camera, grind magnet and audio all read it.

**Landing.** Let `alpha` be the angle between velocity and the landing surface.

| Grade | Condition | Result |
|---|---|---|
| Butter | alpha at most 9, bike aligned within 15 | Keep all speed, convert 35% of normal velocity to forward speed, Flow +6 |
| Clean | alpha at most 22 | Keep tangential speed |
| Heavy | alpha at most 38 | Lose up to 30% speed |
| Slam | alpha above 38 | Lose 45%; bail if normal velocity exceeds 15 m/s or misalignment exceeds 55 |

- **Stomp**: Heavy held at touchdown on a downslope converts a further 10% of normal velocity. Dive, stomp, hold is the fastest way to carry speed.
- **Landing assist**: from 0.4 s before predicted touchdown, bike pitch and roll ease 70% toward the landing surface. The player supplies the rest with trim or by choosing a downslope.
- **Flare**: releasing Light within 0.25 s of touchdown softens `alpha` by 6 degrees.

**Glide.** Light held after 0.18 s of airtime, while cape charge remains.
- Gravity 0.30 G, sink capped at 3.2 m/s, +1.2 m/s^2 forward while sinking, capped at entry speed +2.
- Banked steering at 40 degrees/s.
- Charge 1.6 s plus 0.2 s per Flow tier. Refills after 0.3 s on the ground, and at 1 s per second inside updrafts.

**Grind**
- Rails are polylines: aqueduct parapets, the rampart's merlon line, ruin walls, colonnade tops.
- Magnet: if the predicted path passes within `1.2 + 0.05 * speed` m (maximum 2.6) of a rail in the next 0.35 s, within 50 degrees of its tangent, and the rider is not holding brake, the arc is bent toward it (lateral correction capped at 30 m/s^2). On contact, velocity projects onto the tangent.
- Clean Latch: within 0.3 m and 15 degrees at contact gives +3% speed.
- On the rail: `a = slopePull * (1 + 0.4 * c) - 0.35`. Below 5 m/s the rider drops off. There is no balance meter.
- Exit: Light hops off at 5.5 m/s up, aimed up to 25 degrees by steer. A hop in the last 2 m of a rail is an End Pop: +20%.
- When the magnet engages, a thin `#EAF0FF` chalk line lights 20 m of the rail ahead.

**Wall-ride**
- Surfaces: the retaining wall's face from 1.5 m to 9 m, and bastion flanks.
- Entry: airborne or leaving a bastion lip at 14 m/s or more, within 2.2 m of the wall, approach angle 8-40 degrees.
- On the wall: gravity starts at 0.35 G and rises to 1.0 G over 1.6 s, so the path is an arc. Steer moves the line up or down. Heavy holds low and fast.
- Kick off (Light): 6 m/s along the wall normal plus 4 m/s up.
- **Rampart Crown**: enter from a bastion with 10 m/s of upward speed and the reduced gravity carries the rider about 10 m up the wall, enough to kick onto the 14 m walkway. From there the merlon line is a rail.
- Wall draft: riding within 3 m of the wall at speed gives 5% less drag and a small score trickle.

**Tricks.** All procedural on the SPEC rig nodes.

| Input (in air) | Trick | Time | Rig |
|---|---|---|---|
| E + Left or Right | Barspin | 0.38 s | `ForkGroup` spins 360 about the steering axis |
| E + Up | Tailwhip | 0.55 s | `FrameGroup` spins 360 about the steering axis; fork and rider counter-rotate |
| E + Down | Tabletop | hold | `BikeRoot` rolls 80 |
| E | X-up | hold | `ForkGroup` to 170 |
| F + Left or Right | 360, then 720 | 0.85 s each | `BikeRoot` yaw |
| F + Down | Backflip | 0.9 s | `BikeRoot` pitch |
| F + Up | Frontflip | 1.0 s | `BikeRoot` pitch |
| F | Banner | hold | Arms wide, cape at full spread |

- A trick within 0.15 s of finishing at touchdown is sped up to complete.
- Rotations within 35 degrees of a full turn snap.
- Landing mid-trick is Sketchy (-25% speed, the trick does not score). Only gross misalignment bails.
- Repeating a trick within one line scores 0.7x each time.

**Manual.** E held on the ground above 6 m/s. It keeps a line alive across flats. Costs: no pedalling, +10% drag, -40% steering. Looping out on a pitch change above 18 degrees ends it with a Sketchy.

**Bail.** Causes: hitting a wall, turret or pier head-on above 6 m/s, a Slam past the limits, leaving bounds. Response: 0.8 s tumble, respawn rolling 15 m back on the last safe ground at 60% of the pre-bail speed (minimum 10 m/s), 1 s of immunity, Flow -40, the unbanked line is lost.

### 2.4 Forgiveness table

| Assist | Value |
|---|---|
| Jump buffer | 130 ms |
| Coyote time (ledges, rail ends, wall ends) | 110 ms |
| Crest Pop window | +/-140 ms; Perfect +/-60 ms |
| Grind magnet | 0.35 s look-ahead; 1.2-2.6 m radius |
| Wall magnet | 2.2 m |
| Landing alignment | 70%, from 0.4 s out |
| Trick completion | 0.15 s |
| Rotation snap | 35 degrees |
| Ground stick over bumps | Airtime under 0.12 s is suppressed unless popped |
| Gate funnel | Up to 6% yaw nudge within 4 m lateral and 25 m ahead; never against steer input |

A "Pure" setting turns off the gate funnel and halves the magnets.

### 2.5 Flow and scoring

**Flow meter**, 0-100, four tiers at 25 / 50 / 75.

| Tier | Speed cap | Music | Cape and world |
|---|---|---|---|
| 0 | 26 | Wind and tyres only | Calm |
| 1 | 28 | Pad enters | Flutter up, wind lines appear |
| 2 | 30 | Arpeggio enters | Hem line brightens, ground blur at full |
| 3 | 32 | Full harmony, bell layer | Petals trail the bike |
| Full | 34 | Counter-melody | Birds fly alongside |

Gains: Butter +6, Crest Pop +4 (Perfect +6), grind +5/s, wall-ride +6/s, glide +3/s, gate +8, ring +5, trick +3 to +10, carve snap +2, rhythm bonus +5. Drains: 4/s under 12 m/s or while braking, Heavy landing -5, Sketchy -10, bail -40.

**Lines.** A line is a chain of actions with no more than 1.4 s of plain grounded riding between them (a manual bridges gaps). Line score is the sum of action values times a multiplier of `1 + 0.5 * distinctActionKinds` (cap 8), plus the Flow tier. It banks on a clean finish and is lost on a bail.

| Action | Value |
|---|---|
| Airtime / glide | 10 per s / 15 per s |
| Crest Pop / Perfect | 50 / 100 |
| Butter / Clean landing | 150 / 50 |
| Grind | 30 per s, scaled by speed / 20; Clean Latch +50; End Pop +75 |
| Wall-ride / Rampart Crown | 60 per s / 200 |
| Named gap | 250-1000 |
| Gate / ring | 100 x chain index / 75 x chain index |
| Thread (pass within 1.2 m of a pier or turret above 18 m/s) | 100 |
| Barspin / Tailwhip / Tabletop / X-up | 150 / 250 / 100 + 80 per s / 80 |
| 360 / 720 / Backflip / Frontflip / Banner | 300 / 800 / 400 / 500 / 100 + 100 per s |
| Manual / wall draft / carve snap | 20 per s / 15 per s / 25 |

### 2.6 World primitives

All are data in `world/` and can be placed by both the authored course and the endless generator.

- **Gate arches** (`gate_arch.glb`, 18 m opening). Passing through adds +3 m/s over 0.5 s and raises the speed cap by 2 for 4 s. Each gate in a chain rings the next note of a pentatonic scale. Missing one resets the scale. A full chain plays a complete phrase.
- **Wind rings.** Thin drawn wind lines forming a 5 m loop, `#EAF0FF` at 60% opacity, visible within 250 m. They hang in the air along jump and glide arcs. Each gives +2 m/s, +0.5 s of glide charge and the next note. They are faint by design: the sky stays clean.
- **Updrafts.** Columns of 10-14 m radius that add +10 m/s^2 of lift, only while gliding. Every updraft is marked by circling white birds, and nothing else.
- **Bastion ramps** (`bastion_ramp.glb`). Launchers for the wall line.
- **Line hints.** Daisy drifts are densest along the fast meadow line, and buttercups cluster on the downslope face before each good crest. This is the only route guidance on the ground.

### 2.7 The Descent to the Citadel

A 3.2 km bench on a mountainside. Travel is along -Z. The cliff and retaining wall are uphill on the right (+X); the valley falls away on the left. Total drop 300 m, mean grade 9.4%. Gold-pace run about 2:25.

**Topology creates the risk-reward.** The wall line is uphill of the meadow, so reaching it costs speed or needs a launch. The aqueduct line is the straight chord across terrain the meadow has to go around.

**Citadel placement.** Pivot at about `(-70, -25, -3520)`, sunk 25 m so the foothill town sits in haze. The nearest rideable point stays 180 m or more from the Citadel mesh, which is built to be seen from distance.

| Zone | Z range | Elevation | Character |
|---|---|---|---|
| 0 Knoll | 0 to -120 | 300 to 294 | Standing start. Citadel is a jewel on the horizon, 8 degrees tall |
| 1 The Swells | -120 to -700 | 294 to 238 | Open meadow, pump rhythm, first gates |
| 2 The Rampart | -700 to -1400 | 238 to 172 | Wall and cliff close on the right; the frame 06 world |
| 3 Viaduct Gorge | -1400 to -2050 | 172 to 112 | The bench breaks into a ravine crossed by a ruined aqueduct |
| 4 The Reveal | -2050 to -2750 | 112 to 38 | Crest, then the steepest, fastest slope, straight at the Citadel |
| 5 Causeway and Gatehouse | -2750 to -3200 | 38 to 0 | White stone, stairs, colonnades, the finish arch |

**Zone 0, Knoll.** No text tutorial. The rider starts on a rise facing three small rollers with buttercups on each downslope face. The first control prompt (§2.10) appears only if the player has not pressed Heavy after 4 s.

**Zone 1, The Swells.** 120 m wide. Nine rollers (amplitude 0.8 m, wavelength 16 m) in two sets, a three-gate chain between them, and a low ruined parapet (0.75 m, 30 m long) as the first grind. One kicker with a wind-ring arc over a hollow. The wall rises out of the hillside on the right from z = -300.

**Zone 2, The Rampart.** Three lines.

| Line | Route | Payoff |
|---|---|---|
| Meadow (safe) | Rollers and a five-gate chain down the centre | Par time, low score |
| Shadow Lane (skill) | Inside the wall's 12.7 m shadow, threading four turret bases | Wall draft, Thread bonuses, about 2 s faster |
| Rampart (hero) | Bastion ramp at z = -760, wall-ride, Rampart Crown onto the walkway, grind the merlons for 300 m, hop each turret, drop back with a glide | Highest score in the game, about 2 s slower |

Three more bastions (z = -900, -1080, -1250) give later entries and re-entries.

**Zone 3, Viaduct Gorge.** Three lines.

| Line | Route | Payoff |
|---|---|---|
| Gorge floor (safe) | Drop into the ravine: four berms, a stream bed, rollers; pass under the arches (Arch Thread) | Slowest by about 5 s, steady score |
| Aqueduct (skill) | Hop the parapet at z = -1430 and grind 290 m straight across, with two gaps: Broken Span (12 m) and Fallen Arch (20 m, needs a glide) | Fastest by about 4 s; a fall costs 6-8 s |
| The Leap (hero) | Stay on the rampart; at z = -1520 a bastion launches across a 60 m gap with an updraft at midpoint; land on the far rampart | 1000-point named gap |

**Zone 4, The Reveal.** A blind crest at z = -2050 with a Grandeur volume: the lens narrows as the rider tops it and the Citadel fills the frame. Then a 10.6% open slope with the wall dead straight on the right, pointing at the Citadel. Long carves, two large kickers with ring arcs, a six-gate slalom. The frame 01 composition occurs at about z = -2450. All lines converge here; this zone is about raw speed.

**Zone 5, Causeway and Gatehouse.** The meadow gives way to alabaster. Three lines again: the Pilgrim Stairs (four stair sets with landings, safe), the Colonnade (rail grind along column tops, skill), and the Rooftops (four roof-to-roof gaps, the last needing a glide, hero). They join on a 150 m causeway of aqueduct spans. The finish is the Gatehouse arch at z = -3200. On crossing it: the bell phrase resolves, birds burst from the arch, the camera cuts to the Finish shot.

**Named beats** (score callouts and landmarks): First Swell, Bell Gate, Rampart Crown, Shadow Lane, Broken Span, Fallen Arch, Arch Thread, The Leap, The Reveal, Pilgrim Stairs, Rooftops, Gatehouse.

**Terrain authoring.** There is no terrain asset. `world/course/descent.ts` defines a centre spline, a cross-section profile and a list of feature stamps; `world/stamps.ts` rasterises them into the height array at load, in a worker. Stamp vocabulary: `roller`, `rollerSet`, `kicker`, `tabletop`, `hollow`, `berm`, `bench`, `gorge`, `crest`, `flatten` (under structures), `bowl`. Every tunable feature is one line of data.

**Asset reuse in Zone 5.** No new GLBs are strictly needed: wall bays, aqueduct spans, gate arches and ramps are instanced with the `Citadel_Limestone` shading parameters, and the Gatehouse is `gate_arch.glb` at 1.5x. A dedicated gatehouse model would be better if an asset builder has time.

### 2.8 Endless Alpine Flow

A seeded, infinite traverse along the same mountainside. The Citadel hangs on the horizon and never arrives (it moves with the player at 0.985x along Z, so it shows slow parallax).

- **Phrases.** Terrain is stitched from authored templates of 80-220 m: Roller Set, Big Kicker, Gate Slalom, Bastion Run, Aqueduct Crossing, Gorge Gap, Turret Thread, Breather. Each declares entry and exit slope, width and a difficulty tier. A Breather follows every third phrase. Heights are generated on the CPU and written into a scrolling region of the terrain texture, time-sliced so no frame pays for a whole chunk.
- **The wind dies.** Flow drains constantly at `1.5 + 0.5 * minutesElapsed` per second. At zero there is a 3 s Stillness: the music thins to a single note and the cape droops. Any Flow action revives the run. Otherwise the rider coasts to a stop among the flowers and the results appear.
- **Bails** cost Flow but do not end the run.
- **Score**: distance plus banked lines. A daily seed gives everyone the same mountain.

### 2.9 Modes, restart, replay value

- **Descent: Time Attack.** Clock from first movement to the Gatehouse. Zone splits against personal best. Medals are provisional until the course is rideable: set Gold at 1.08x the best development run, then Silver 1.2x, Bronze 1.4x, and a hidden fourth medal at 1.0x.
- **Descent: Flow Score.** Same course, banked line total. Time and score favour different lines, so the two boards pull the player through all 27 route combinations.
- **Endless Alpine Flow.** §2.8.
- **Restart.** `R` restarts the run within 150 ms: no fade, no confirmation, a six-frame white wipe. The start state is cached. The opening camera move is skipped after the first run of a session.
- **Ghost.** Personal-best ghost recorded as state samples at 30 Hz. Drawn as a pale lilac ground line and a small white silhouette with no cape.
- **Persistence.** Bests, splits, medals, ghost and settings in `localStorage`.

### 2.10 HUD

The upper 70% of the screen is never touched. All HUD is DOM over the canvas, white with a `#2E3B91` shadow, never black.

| Element | Position | Behaviour |
|---|---|---|
| Run clock and split delta | Bottom-left | Time Attack only. Delta shows for 2 s after each zone |
| Flow hairline | Under the clock, 120 px by 2 px | Tier ticks at 25 / 50 / 75 |
| Line total and multiplier | Bottom-right | Only while a line is open; fades 1.5 s after banking |
| Callouts ("BUTTER", "CREST POP", "RAMPART 300 m") | World-anchored beside the rider, in the lower third | Small caps, 0.9 s, at most two at once |
| Control prompt | Bottom-centre | A single key glyph, only when a mechanic has not been used and is needed |

There is no speedometer, minimap, trick list or objective marker. Speed is read from field of view, ground blur and wind. Glide charge is read from the cape. Landing height is read from the rider's shadow, which is why that shadow must be crisp.

**Type.** One family: a geometric sans with tabular numerals (Jost 500 or similar, self-hosted subset), tracked +6%, labels in small caps. Title card "CITADEL DOWNHILL" bottom-left on the opening shot.

### 2.11 Audio

> **As shipped:** the game uses real recorded samples only (CC0 world and bike recordings, listed in [`public/assets/audio/CREDITS.md`](../public/assets/audio/CREDITS.md)); nothing in `src/audio` synthesizes sound. The "Synthesis" column below was the original plan and is kept for the mixing intent: each layer is now the matching recording, driven by the same parameters. UI sounds are an optional drop-in folder ([`public/assets/audio/ui/`](../public/assets/audio/ui/README.md)) and are not in the public repository.

Procedural Web Audio; the context resumes on first input. Everything is driven by events and continuous parameters from the sim.

| Layer | Synthesis | Driven by |
|---|---|---|
| Wind | Band-passed noise, centre `300 + 60 * speed` Hz | Gain rises with speed squared |
| Tyres on grass | High-passed noise | Speed, grounded, slip (louder and lower when sliding) |
| Freehub | Clicks at wheel rate | Coasting only; silent when pedalling |
| Cape | Short noise bursts | Hem particle speed |
| Grind | Band-passed noise 900-2400 Hz plus a resonant ping per merlon | Rail speed |
| Landing | Sine 70 to 40 Hz over 120 ms plus a grass swish | Impact speed. Butter adds a soft major-third chime |
| Bells | FM bell, D major pentatonic | Gates and rings, ascending with chain index |
| Pad | Four detuned saws through a low-pass | Cutoff 400 Hz to 4 kHz with Flow; layers per §2.5 |
| Bike bell | Two-partial ding | F on the ground |

**The air hush.** On take-off, tyre noise cuts within 30 ms, wind drops an octave and the pad opens. On landing everything returns with the thump. This contrast is the most important sound in the game.

**Gate chains raise the music**, not the pitch of the whole mix: the arpeggio moves up a register and the filter opens for the 4 s boost.

### 2.12 Juice table

| Moment | Visual | Camera | Audio |
|---|---|---|---|
| Pumped roller | Flowers puff at the trough | n/a | Rising tick |
| Crest Pop | Cape snap, petals lift | Crest hero | Whoosh, hush |
| Perfect | One wind line rings the rider | FOV +2 for 0.3 s | Tick an octave up |
| Butter landing | Grass parts in a V, no dust | No shake | Chime |
| Heavy landing | Grass burst, trail disc | Trauma 0.4-0.7 | Thump |
| Gate | Arch's lit bands pulse 10% brighter for 0.3 s | FOV +3 for 0.5 s | Bell |
| Grind | Stone dust, pale chips, chalk line | Offset and roll | Scrape, pings |
| Wall-ride | Dust line along the wall | Roll 8 | Scrape, wind doubles |
| Glide | Cape at full spread, wind lines off the hem | Air state | Airy whistle |
| Entering wall shadow | Kit turns periwinkle, cape deepens | n/a | Wind low-passed slightly |
| Flow tier up | Hem brightens | n/a | Music layer enters on the bar |
| Bail | Tumble, cape wraps | Trauma 0.8 | Thud, music ducks 1 s |

---

## 3. Module blueprint

### 3.1 Layout

```
src/
  main.ts                    boot, WebGPU check, start loop
  app/
    Game.ts                  state machine: Boot, Title, Run, Finish, Results
    loop.ts                  fixed 120 Hz sim, interpolated render, pause on blur
    settings.ts              persisted options
    save.ts                  bests, splits, medals, ghosts
  config/
    look.ts                  every hex, SUN_DIR, haze constants, sky stops
    tuning.ts                every physics, assist, camera and score number
    controls.ts              default bindings
  core/
    math.ts  spring.ts  rng.ts  events.ts  pool.ts
  input/
    Input.ts                 produces one InputFrame per sim tick
    keyboard.ts  gamepad.ts  buffer.ts
  sim/                       pure TypeScript, deterministic, no three imports
    RiderState.ts
    step.ts                  step(state, input, world, dt)
    modes/  ground.ts  air.ts  grind.ts  wallride.ts  bail.ts
    pump.ts  jump.ts  landing.ts  glide.ts  tricks.ts  manual.ts
    trajectory.ts            ballistic predictor
    assist.ts                magnets, landing alignment, gate funnel
    flow.ts  scoring.ts
    cape/ClothSim.ts
  world/
    Heightfield.ts           Float32 heights; the one sampler used by sim and GPU
    stamps.ts
    course/  descent.ts  endless.ts  phrases.ts
    Rails.ts  WallSurfaces.ts  Gates.ts  WindRings.ts  Updrafts.ts
    SpatialIndex.ts
    placement.ts             course data to kit-piece instances
    sunCeiling.ts            static shadow bake
  render/
    Renderer.ts              WebGPURenderer, MSAA, dynamic resolution, resize
    assets.ts                GLB loading; material name to stylized material
    tsl/
      palette.ts  skyColor.ts  aerial.ts  ramp.ts  sunVisibility.ts
      wind.ts  noise.ts  dither.ts
    materials/
      SkyMaterial.ts  StoneMaterial.ts  TerrainMaterial.ts  GrassMaterial.ts
      FlowerMaterial.ts  CapeMaterial.ts  RiderMaterial.ts  FxMaterials.ts
    objects/
      Terrain.ts  Meadow.ts  TrailMap.ts  Citadel.ts  Fortress.ts
      RiderView.ts  CapeView.ts  Birds.ts  WindFx.ts  Particles.ts  Ghost.ts
    post/Pipeline.ts
    camera/
      CameraDirector.ts  shake.ts  shots.ts
      rigs/  chase.ts  carve.ts  air.ts  hero.ts  rail.ts  finish.ts
  audio/
    AudioEngine.ts  mixer.ts
    wind.ts  tyres.ts  freehub.ts  cape.ts  grind.ts  impacts.ts  bells.ts  pad.ts
  ui/
    Hud.ts  callouts.ts  title.ts  results.ts  hud.css
  debug/
    panel.ts                 live tuning sliders
    overlay.ts               frame time, draw calls
    shots.ts                 ?shot= reference recipes
    telemetry.ts             window.__telemetry for the verify harness
    replay.ts                input recording and deterministic playback
```

### 3.2 Boundary rules

1. **`sim/` and `world/` import nothing from `render/`, `audio/` or `ui/`.** They run headless, which is how ghosts, replays and physics tests work.
2. **Data flows one way.** Input to sim to an immutable render snapshot. Render, audio and UI read snapshots and never write to sim state.
3. **Events for moments, snapshots for continuous values.** `core/events.ts` carries typed events (`pop`, `land`, `latch`, `gate`, `tierUp`, `bail`, ...). Audio, effects, HUD and camera subscribe.
4. **`render/tsl/` holds pure node functions; `render/materials/` composes them.** `skyColor`, `aerial` and `sunVisibility` are each defined once and shared by every material.
5. **No literal colours or tuning numbers outside `config/`.**
6. **Rendering interpolates between the last two sim states**, so motion is smooth at any refresh rate.
7. **Zero allocations per frame** in sim, render and audio update paths.

### 3.3 Performance budget

Targets for an RTX 4070 at 1080p, 120 fps (8.33 ms). These are budgets to measure against, not measurements.

| CPU | ms | GPU | ms |
|---|---|---|---|
| Sim step (120 Hz) | 0.15 | Dynamic shadow map | 0.4 |
| Cloth | 0.05 | Scene pass (sky 0.15, terrain 0.3, meadow 1.2, stone 0.5, rider and effects 0.3) | 2.5 |
| Camera, animation, snapshots | 0.15 | Trail map stamp and decay | 0.1 |
| Scene update and draw submission | 1.5 | Ground blur | 0.4 |
| Audio parameters, HUD | 0.1 | Bloom | 0.5 |
| | | Display transform | 0.15 |
| **Total** | **about 2.0** | **Total** | **about 4.1** |

**Draw calls, target under 100** (SPEC limit 120): sky 1, terrain chunks up to 12, meadow 3, Citadel up to 8, cliff 2, wall bays 2, turrets 4, aqueducts 2, gates 2, ramps 1, rider and bike about 14, cape 1, birds 1, rings 1, particles 2, ghost 2, plus about 25 shadow-pass casters.

**Scaling.** Dynamic resolution between 0.7 and 1.0 keeps frame time under 7.5 ms. At 4K drop MSAA to 2x first, then blade count to 100,000, then tufts to 50,000.

**Hitching.** Compile every material and warm every pipeline behind the title card. Generate terrain in a worker. Pre-bake the Citadel shadow map and sun ceiling before the first frame of control.

### 3.4 Shared GPU resources

| Resource | Format | Size | Updated |
|---|---|---|---|
| Sky LUT | RGBA8 | 256 x 1 | Boot |
| Terrain height and normal | `rgba16float` (residual height) or `r32float` | 4096 x 1024 | Load; scrolling writes in endless |
| Course map | RGBA8 | 4096 x 1024 | Load |
| Sun ceiling | `r16float` | 2048 x 512 | Load |
| Citadel shadow | depth | 4096 squared | Once |
| Dynamic shadow | depth | 2048 squared | Per frame |
| Trail map | RGBA8 | 512 squared | Per frame |
| Blue noise | R8 | 64 squared | Static |

### 3.5 Verification hooks

- `?shot=establishing|chase|wide|air` places the rider and camera deterministically using the recipes in §4.3 and freezes time, for `scripts/verify_ground_truth.mjs`.
- `window.__telemetry` exposes frame times, draw calls, sim tick time, sky-plus-Citadel frame coverage, and the last 200 events.
- `debug/replay.ts` replays a recorded input stream so a feel regression can be reproduced exactly.

### 3.6 TSL and renderer facts to verify on day one

These are written from memory of the API and names drift between releases. Check each against the installed `three` before building on it.

1. **How a custom material obtains `sunVis`.** Preferred: a custom lighting model whose direct-light hook receives the light colour already attenuated by the shadow node; recover visibility from that. Fallback: render the depth passes ourselves and sample them with our own comparison and PCF. The fallback is more code and gives full control. Decide this before writing any material.
2. MSAA on the post-processing scene pass together with multiple render targets.
3. The post-processing entry class and `pass()` / `mrt()` / bloom node import paths.
4. Whether `float32-filterable` is available; otherwise use the residual-height scheme.
5. `scene.backgroundNode` rendering after opaque geometry at far depth.
6. Per-material exclusion from shadow casting (for the cliff).
7. A one-time static shadow render that never updates (for the Citadel).

---

## 4. Build order, acceptance, reference shots

### 4.1 Build order

Each stage ends with a check made by riding or by looking at the frame.

| Stage | Build | Gate |
|---|---|---|
| M0 Spike | §3.6 items 1-3 on a test scene | A custom material shows a hard-edged cast shadow under MSAA |
| M1 Grey-box feel | Heightfield, stamps, sim tier 1, chase camera, wind and tyre audio, flat-shaded terrain | With no art at all, 30 seconds of pumping rollers is fun and the rhythm is learnable without text |
| M2 Look slice | Sky, stone family, Citadel, wall, cliff, static shadows, post chain | `?shot=establishing` beside `frame_01.png`: same value structure at thumbnail size, same sky ramp, shadows read as sky |
| M3 Meadow and motion | Blades, tufts, flowers, shadows on grass, wind, trail, ground blur, cape | `?shot=chase` beside `frame_06.png` and `?shot=wide` beside `frame_14.png`; 120 fps holds |
| M4 Lines | Grind, wall-ride, glide, gates, rings, updrafts, camera states | Rampart Crown and Broken Span can each be landed three times in a row by a new player within ten minutes |
| M5 The Descent | All six zones, HUD, scoring, restart, full audio | A full run start to Gatehouse; restart under 150 ms; time and score lines differ |
| M6 Depth | Tricks, manual, ghost, endless, settings, performance scaling | Endless run of five minutes with no hitch over 12 ms |

### 4.2 Acceptance, as a player would notice it

- The sky has no visible bands and no grey anywhere from zenith to horizon.
- From the Reveal crest, the Citadel's shadows are indistinguishable in colour from the sky beside them.
- The wall is cobalt on its meadow face and throws a shadow lane the rider can ride in and out of; the kit changes colour as it crosses the edge.
- At top speed the near meadow streaks and the Citadel does not blur at all.
- The cape is the only orange thing on screen at all times, including effects and HUD.
- Holding Heavy down a face and tapping Light at the crest produces a jump that feels larger than expected.
- A rail approached roughly right is caught. A rail the player steers away from is not.
- After a bail the player is moving again within one second.
- `R` restarts before the finger leaves the key.
- With the HUD hidden, nothing needed to play is missing.

### 4.3 Reference shot recipes

Estimated from the frames; tune each until the overlay matches.

| Shot | Matches | Rider course position | Camera relative to rider | vFOV | Roll | Rider on screen (x, y, height) |
|---|---|---|---|---|---|---|
| `establishing` | `frame_01.png` | z about -2450, 45 m left of the wall | 20 m behind-left, 0.9 m high, looking down-course | 38 | 0 | 0.24, 0.87, 0.12 |
| `chase` | `frame_06.png` | Zone 2, 12 m left of the wall, carving left on a cross-slope | 2.3 m behind-right, 0.8 m high, yawed 25 toward the valley | 70 | -14 | 0.65, 0.50, 0.56 |
| `wide` | `frame_14.png` | z about -2300, mid-meadow | 5.5 m behind, 1.6 m high | 68 | +3 | 0.51, 0.80, 0.22 |
| `air` | n/a | Second kicker in Zone 4, apex | Air state defaults | 66 | by lean | 0.50, 0.60, 0.20 |

In `establishing`, the horizon should sit at 88% of frame height, the wall should run from the right edge at 33% height down to the Citadel's foot, and the cliff should occupy the top-right 38% of the width.

---

## 5. Open items for the orchestrator

1. **Sun vector.** `SPEC.md` §2 and the Bible's lighting rule 1 need the correction in §0, and the Blender comparison renders need re-running with it. Until then asset reviews are being judged under inverted light.
2. **Masonry mask.** The fortress shader wants a block-face versus mortar mask. A baked texture channel or `COLOR_0.g` from the fortress builder is best; the fallback is a world-space brick function, which will not line up with the modelled relief.
3. **Finial thickness.** Citadel needle spires should be at least 0.7 m thick so they survive at 1100 m.
4. **Gatehouse.** Zone 5 can be built from re-shaded kit pieces. A dedicated gatehouse and a few alabaster stair and roof modules would make the finish stronger.
5. **Citadel yaw.** Once the Citadel is in engine under the corrected sun, rotate it until roughly half its visible area is in shadow and the Mega-Arch's left reveal is lit, as in frame 01.
