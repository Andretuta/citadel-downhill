# Audio credits

Every world and bike sound in Citadel Downhill is a real recording. Nothing in `src/audio` synthesizes sound.

## World and bike recordings (CC0 1.0)

All of these are released under CC0 1.0 (https://creativecommons.org/publicdomain/zero/1.0/): free to use, modify and ship, no credit required. They are credited here anyway.

Downloaded on 2026-12-06 as the Freesound high-quality previews (128 kbps MP3) or the Wikimedia Commons original. Each was trimmed, crossfade-looped where it loops, filtered and leveled with ffmpeg and numpy (loops to about -20 LUFS, one-shots peak-normalized), then encoded as Ogg Vorbis.

| File(s) | Recording | Author | Source | Edit |
|---|---|---|---|---|
| `bike/freehub_loop.ogg` | bike-wheel-free-looped.flac | yurkobb | [freesound.org/people/yurkobb/sounds/274481](https://freesound.org/people/yurkobb/sounds/274481/) | Real freehub ratchet of a free-spinning bicycle wheel (~53 clicks/s). Re-looped on a click-aligned seam. |
| `bike/chain_pedal_loop.ogg` | BMX, Rotating Chain and Wheels, Mechanical, Mono.wav | hisoul | [freesound.org/people/hisoul/sounds/442382](https://freesound.org/people/hisoul/sounds/442382/) | Real BMX drivetrain turning (Nagra IV tape). 12.5 s steady section, crossfade-looped. |
| `bike/tire_grass_loop.ogg` | Bike tire on dirt road.wav | SpliceSound | [freesound.org/people/SpliceSound/sounds/218301](https://freesound.org/people/SpliceSound/sounds/218301/) | Real bicycle tyre rolling on a dirt road. 15 s section, 60 Hz high-pass, pebble pings peak-limited, crossfade-looped. |
| `bike/tire_stone_loop.ogg` | BMX, Continuous Ride, Detail, Mono.wav | hisoul | [freesound.org/people/hisoul/sounds/442375](https://freesound.org/people/hisoul/sounds/442375/) | Real BMX rolling on hard ground, close detail. Crossfade-looped. |
| `bike/skid_dirt_loop.ogg` | tire_rolling_1.wav | mhad | [freesound.org/people/mhad/sounds/390798](https://freesound.org/people/mhad/sounds/390798/) | Real tyre crunching over gravel; played faster and louder with drift angle as the slide texture (no CC0 recording of a true bike skid on dirt was found). |
| `bike/skid_stone_loop.ogg` | bike-skid.wav | gerfaut83 | [freesound.org/people/gerfaut83/sounds/185346](https://freesound.org/people/gerfaut83/sounds/185346/) | Real mountain-bike skid on concrete (1.2 s). Slices of the sustained part re-ordered and crossfaded into a 3.4 s loop. |
| `bike/grind_stone_loop.ogg` | METAL SFX & FOLEY, Long Screeching metal scrapes on stone.wav | Alexbuk | [freesound.org/people/Alexbuk/sounds/392050](https://freesound.org/people/Alexbuk/sounds/392050/) | Real metal scraped on stone. The loud sustained parts of the scrapes re-ordered and crossfaded into a 4.6 s loop. |
| `bike/landing_soft.ogg`<br>`bike/landing_soft_2.ogg`<br>`bike/landing_soft_3.ogg` | BMX, Outdoor, Bunny Hop Trick, Jump and Land, Mono.wav | hisoul | [freesound.org/people/hisoul/sounds/442379](https://freesound.org/people/hisoul/sounds/442379/) | Three real BMX bunny-hop landings (at 1.24 s, 7.86 s, 13.55 s), round-robin. |
| `bike/landing_hard.ogg`<br>`bike/landing_hard_2.ogg`<br>`bike/landing_hard_3.ogg` | BMX, Indoor, Ride Wooden Ramp, Approach Jump Land, Mono.wav | hisoul | [freesound.org/people/hisoul/sounds/442380](https://freesound.org/people/hisoul/sounds/442380/) | Three real BMX ramp-jump landings (at 9.71 s, 1.66 s, 19.5 s), round-robin. |
| `bike/hop_pop.ogg` | BMX, Outdoor, Bunny Hop Trick, Jump and Land, Mono.wav | hisoul | [freesound.org/people/hisoul/sounds/442379](https://freesound.org/people/hisoul/sounds/442379/) | Real BMX bunny-hop take-off (at 16.98 s). |
| `bike/bike_bell.ogg` | Bicycle-bell-1.wav | Wikimedia Commons contributor | [commons.wikimedia.org/wiki/File:Bicycle-bell-1.wav](https://commons.wikimedia.org/wiki/File:Bicycle-bell-1.wav) | Real handlebar bicycle bell ring. |
| `world/wind_loop.ogg` | Wind blowing in an antenna on the High Atlas mountain (Morocco). | felix.blume | [freesound.org/people/felix.blume/sounds/160469](https://freesound.org/people/felix.blume/sounds/160469/) | Real mountain wind, 29.4 s section, 35 Hz high-pass, crossfade-looped. |
| `world/cloth_flap_loop.ogg` | A flag flapping in the wind, at the small village of Assem Souk, in the High Atlas (Morocco). | felix.blume | [freesound.org/people/felix.blume/sounds/154794](https://freesound.org/people/felix.blume/sounds/154794/) | Real flag flapping in mountain wind, 20 s section, 90 Hz high-pass, crossfade-looped. |
| `world/birds_ambience_loop.ogg` | Ambiance montagne printemps oiseaux.wav | indieground | [freesound.org/people/indieground/sounds/223818](https://freesound.org/people/indieground/sounds/223818/) | Real spring mountain birds at Villard-de-Lans (French Alps), 35 s section, 250 Hz high-pass, crossfade-looped. |
| `world/bell_gate.ogg` | Church Clock Strikes 12.wav | JarredGibb | [freesound.org/people/JarredGibb/sounds/219044](https://freesound.org/people/JarredGibb/sounds/219044/) | The final strike of a real church clock bell, with its decay. Pitched along a pentatonic scale in game. |
| `world/bell_deep.ogg` | temple bell 001.wav | tec_studio | [freesound.org/people/tec_studio/sounds/668646](https://freesound.org/people/tec_studio/sounds/668646/) | A real 1200 lb bronze temple bell (cast 1532), first 14 s of the strike. Used for zone changes. |
| `world/bird_flush.ogg`<br>`world/bird_flush_2.ogg` | birds taking off to fly.mp3 | Hope-Sounds | [freesound.org/people/Hope-Sounds/sounds/499570](https://freesound.org/people/Hope-Sounds/sounds/499570/) | Real doves taking off, two takes from one recording, 120 Hz high-pass. |

## UI sounds (`ui/`)

**Not included in this repository.** The live build at [bike.daracloud.uk](https://bike.daracloud.uk) uses the **Vector** UI library by Ocular Sounds (www.ocularsounds.com), licensed by the project owner. Those files are not CC0 and the licence does not allow redistributing them, so they are git-ignored and never committed. A fresh clone plays with the UI slots silent; everything else in the repository is CC0 audio or MIT code.

For reference, the live build maps the slots like this (converted from the 24-bit/96 kHz WAVs to 48 kHz Ogg Vorbis and peak-leveled):

| File | Vector source |
|---|---|
| `ui/hover_01.ogg` | Simple Hover 01 |
| `ui/hover_02.ogg` | Simple Hover 02 |
| `ui/hover_03.ogg` | Simple Hover 03 |
| `ui/click_01.ogg` | Woodblock Click |
| `ui/click_02.ogg` | Stylized Click |
| `ui/confirm.ogg` | Marimba Dampened Hit |
| `ui/callout_01.ogg` | Glass Tap Tiles 01 |
| `ui/callout_02.ogg` | Glass Tap Tiles 02 |
| `ui/callout_03.ogg` | Glass Tap Tiles 03 |
| `ui/tierUp.ogg` | High Chinese Bell Resonance |
| `ui/driftBoost_01.ogg` | Airy Whoosh 01 |
| `ui/driftBoost_02.ogg` | Airy Whoosh 03 |
| `ui/lineBank.ogg` | Percussive Tonal Tiles 01 |
| `ui/finish.ogg` | High Marimba Long |
| `ui/transition.ogg` | Airy Transition Fast |
| `ui/thread.ogg` | Fast Whoosh |

To add your own UI sounds, see [`ui/README.md`](ui/README.md): drop files named after a slot (`hover`, `click`, `confirm`, `callout`, `tierUp`, `driftBoost`, `lineBank`, `finish`, `transition`, `thread`) into `ui/`. Variants like `click_02.wav` round-robin. No code change is needed.

## Compromises and empty slots

No requested world or bike slot is empty. The compromises are listed in the Edit column: `skid_dirt_loop` is a tyre rolling over gravel rather than a true skid, and `skid_stone_loop` and `grind_stone_loop` are short real recordings rearranged into longer loops. To replace one, drop a better recording over the file with the same name.
