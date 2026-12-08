---
name: plush-toy-3d
description: Plush toy 3D (ตุ๊กตา 3D) from a JSON spec with Blender - cute stuffed animal or jelly/gummy toy renders, squish physics, a 9:16 story clip (wireframe -> plush -> jelly -> physics, agent-role tags) and a playable web page. Use when the user asks for a 3D plush/stuffed/jelly toy or mascot, a new animal for it, a clip like the "agent swarm builds a jelly shark" reel, or to change a toy's shape, colours, wag or squish.
---

# Plush toy 3D

A toy is one JSON **spec**; `scripts/toy.py` turns it into everything else. The spec is the only file you edit for a new animal: write new specs in the user's folder (`specs/<toy>.json` there), run `toy.py` by its path inside this skill, and outputs land in `./toys/<toy>/`. Read [references/spec-format.md](references/spec-format.md) before writing or changing one.

```
python3 scripts/toy.py build  specs/<toy>.json             # toys/<toy>/toy.blend (in the current folder)
python3 scripts/toy.py still  specs/<toy>.json --variant plush|jelly|chrome|wire [--angle 20] [--quick]
python3 scripts/toy.py story  specs/<toy>.json [--quick]   # 4 segments + toys/<toy>/<toy>_story.mp4
python3 scripts/toy.py web    specs/<toy>.json             # toys/<toy>/<toy>.html (one file, playable)
python3 scripts/toy.py rig    specs/<toy>.json [--write]   # ears and closed-eye lines for the page's ear physics and blinking eyes
python3 scripts/toy.py match   specs/<toy>.json --ref pic.png [--angle 40 --span 60]   # the picture's camera + outline overlap (about 2 s)
python3 scripts/toy.py compare specs/<toy>.json --ref pic.png [--matched | --angle 0] [--quick]   # reference | render sheet, body + face
```

Needs Blender 5.2+ (found on PATH, in /Applications, or `BLENDER_EXE`); `story` also needs ffmpeg, and Pillow for its labels. `toy.py` prints one JSON line per step: read it, it carries the numbers you report.

## Steps

1. **Spec.** For a new animal copy the closest spec in `specs/` and change it:
   - shark: swimming fish, lofted `body`, fins, side-to-side tail
   - whale: round lofted body, flippers, flukes, `"axis": "vertical"` tail
   - cat: sitting animal from `blobs` (head, cheeks, paws), legs, a curved `path` tail, `paint` stripes and patches, `arcs` for closed eyes and mouth, `sticks` for whiskers

   Face points to +X, up is +Z, about 1.5-2 m in its longest size. From a reference picture: list what you see (proportions, every part, each colour region, the face) before writing numbers, and take colours from the picture as hex. Done when every part and colour region the user named or the picture shows has a line in the spec.
2. **Look loop.** `build`, then `still --quick`, then open the PNG and look at it yourself. Name what is wrong before changing numbers; change the spec, never the scripts, for shape and colour. Repeat until all of these hold in the image:
   - silhouette reads as the animal at a glance; parts are chunky and rounded (plush, not real-animal thin)
   - with a reference picture: run `compare --matched` and look at the sheet (whole toy, face close-up, and the toy's outline on the picture with a difference map). `--matched` first runs `match`: it finds the orbit angle and camera height where the toy's silhouette overlaps the picture's best, so both are seen from the same camera, and prints `iou` (1.0 = same outline) with `picture_only_pct` and `toy_only_pct`. Report `iou` each round; in the difference map red is where the picture is bigger, blue where the toy is. `match` needs a picture with a plain background or transparency, and scores the outline only: face, pattern and colour are still judged by eye. Run `match` again after a shape change (delete `match.json` or call it directly). Fix one group per round, in this order: camera and pose (`stage.yaw_deg`, `head` turn/tilt) -> silhouette -> colours (sample the picture's pixels for hex, never guess) -> face -> fur and material. Name each difference before changing numbers; stop when none is left that a viewer would notice
   - colours look pastel or salmon instead of the picture's: the scene is overexposed, lower `stage.exposure` (default -1.5) before touching the colours
   - eyes sit on the surface, both visible from the 3/4 view; the smile stays inside the head's outline
   - belly colour line is clean, follows the body, tail stays main colour
   - nothing floats or pokes through (render `--angle 60` and `--angle -60` too)
3. **Surface check** after any body or part change: `still --variant chrome --quick`. Stripes in the reflection must run in smooth curves; wobbly or saw-tooth stripes mean ripples (see troubleshooting).
4. **Finals.** `still --variant plush` and `--variant jelly` (1080x1350, 384 samples). Report tris and dimensions from the build line and the file paths.
5. **Clip and web** when asked: `story` (run `--quick` first, check one frame of each segment, then the full run; full is about 2 h on an M-series Mac because jelly and physics are path traced), and `web`. The web page is one self-contained HTML file; publish it as is.

## Agent roles

With a reference picture, run a team of subagents instead of judging your own work. Reviewers get images (and for physics also the spec), never the code or the history, and a fresh reviewer each round so no one defends an earlier verdict.

| Role | Gets | Returns |
|---|---|---|
| Builder (you) | everything; the only one who edits the spec and renders | renders, `compare` sheets, the views below |
| Likeness auditor | reference, turnaround views, `compare` sheet | ranked differences (where on the image, how far off) and a likeness score 0-10 |
| Anatomy auditor | the same images + renders at `--angle -60 0 60` and from the back | anatomy faults for a stylised animal of this kind: part count (4 legs, 2 ears, toes per paw), proportions, joint and limb placement, symmetry, what the hidden side must look like; score 0-10 |
| Physics and pose agent | renders from 3 angles + a side view + the spec's `stage`, `wag`, `physics` | balance (centre of mass over the paws or body contact), floor contact without floating or sinking, a pose the body could hold, weight and squash that suit the material; then `wag` / `physics` / `stage` values to change; score 0-10 |
| Colour and texture agent | reference, turnaround views, `plush` renders and the spec's `colors`, `paint`, `material` | colour faults per part (fur pattern, eyes, nose, inner ears, whiskers, paw pads; e.g. whiskers in the body colour), hex values sampled from the reference, material and texture changes; score 0-10 |

Work in two phases. **Form first**: render `--variant clay` and send the likeness (shape only), anatomy and physics reviewers in parallel each round; merge their top issues, fix at most three, render again, until every score is 8 or more or after 4 rounds. Every part must be present and placed before any colour work. **Colour last**: then switch to `plush` and run the colour and texture agent the same way (at most 3 rounds). Show the user the final sheet. Without a reference, run only anatomy, physics and colour.

## Physics

`story`'s squish segment is real Blender physics: a 6x4x4 lattice cage around the toy carries a soft body, and the toy follows the cage through a Lattice modifier, so a ~400k-triangle toy jiggles for the cost of 96 simulated points. Landing squash and rebound stretch are timed from the fall (free fall, g = 9.81) and keep the volume. The script prints `squash_min` and `stretch_max`: about 0.85 and 1.11 is right; `physics.squish` (0-1) scales it. The web page runs its own real-time version: gravity, floor bounce with restitution, and a damped squash spring you can poke.

The web page also moves the face, all driven by how each part's root moves (drop, landing, squash, sway):
- **Whiskers** (any `Whisker` strands, nothing to set): each strand is a cantilever spring; the tip swings most. Tapping near them makes them boing.
- **Ears** (`ears` in the spec): each ear turns about its base on a soft spring, twitches by itself every 4-10 s, and flicks when tapped.
- **Blinking eyes** (`eyes_open`): open glossy eyes where the toy's closed-eye lines were. `web` takes those lines off the page's copy of the toy (the paint, and the sculpted lid: the patch is refilled with the smoothest surface that meets the skin around it, then repainted from the fur around it), and the page draws the same line shape back only while an eye is shut. Blinks come about every 3 s, sometimes twice, and the eyes squint shut when the toy is squeezed. Stills and clips from Blender keep the closed eyes.

Open the page with `#mascot` at the end of its address to embed the toy in an app or a desktop widget: no buttons, a transparent background, the toy sitting still with its feet on the bottom edge, drawing only while something moves (asleep in between, woken by the next blink, twitch or tap), and `window.__mascot.pause(true)` to stop it. With `#mascot&debug` the page also exposes `__toy.exportRig()`: everything its setup worked out (mesh, colours, ear and whisker bindings, tail chain, eye frames, camera, lights) as JSON, for a native player of the same toy.

`toy.py rig` finds the ears (the top of the body splits into two pieces) and the closed-eye lines (the darkest painted spots; of the three biggest, the two farthest apart) on the web GLB, and writes `rig.json` and `rig_check.png`. Look at the picture first: red markers on the ear tips, blue on the ear bases, green on the eye centres and line ends. Then run it with `--write` to put the result into the spec, and `web` again. `rig` reads the lines from an export that still has them, so it can be run again after `web`. Eyes need painted closed-eye lines (a toy made with `mesh.project`); for a toy with open `eyes` leave `eyes_open` out.

## References

- [references/spec-format.md](references/spec-format.md): every spec field, units, and what each changes in the picture.
- [references/troubleshooting.md](references/troubleshooting.md): symptom -> cause -> fix, for every failure met while building this skill.
