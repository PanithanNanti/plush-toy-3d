# Spec format

Units are metres. Axes: +X toward the head, +Y the toy's left side, +Z up. A part with `"mirror": true` is built again with Y negated, so write only the +Y side. Colours are sRGB hex as a designer gives them; the build converts them to linear.

## body

The body is a loft along X: rings from the nose (`nose_x`) back for `length`. `t` runs 0 (nose) to 1 (tail end) and the other lists give a value at each `t`; values in between are interpolated and smoothed.

| Field | Meaning | Typical |
|---|---|---|
| `nose_x`, `length` | where the nose is, how long the body is | 0.8, 1.45 |
| `t` | stations along the body, 0..1, ascending | 8-10 stations |
| `height`, `width` | half-height and half-width of the cross-section at each station | max 0.3-0.37 |
| `center_z` | height of the body's centre line; rising toward the tail gives an upturned tail | -0.03..0.12 |
| `snout` | how much of the front is rounded off into an ellipse (0.14 = 14 %); bigger = blunter | 0.14-0.2 |
| `tail_round` | the same at the tail end; 0 = open stump the tail parts cover | 0 |
| `rings`, `smooth` | resolution and profile smoothing; leave at 360 and 4 | |

A plush is fat: keep the widest section about a quarter of the length.

## parts

Fins, flippers, flukes, ears, legs, horns: each is a lofted tube from `base` to `tip`.

| Field | Meaning |
|---|---|
| `base`, `tip` | start and end points. Put `base` 3-8 cm inside the body so the parts fuse |
| `width` | [at base, at tip] of the flat side |
| `thickness` | [at base, at tip]; plush parts are thick, about a third of the width |
| `flat` | the axis the part is thin along: `"y"` for vertical fins and tails, `"z"` for flat side fins, flippers, flukes, `"x"` for ears facing forward |
| `sweep` | bends the part: added to the middle as sweep x s squared; backward sweep = `[-0.06, 0, 0]` |
| `mirror` | build a copy on the other side |
| `tip_round`, `section` | where the tip starts rounding (0.72) and the cross-section's pillow shape (2.7 = superellipse; 2 = plain ellipse) |

## blobs (heads, bodies, cheeks, paws)

Ellipsoids that fuse with everything else. A toy can be blobs and parts only, with no `body` (the cat is).

| Field | Meaning |
|---|---|
| `center`, `radii` | position and the three half-sizes (x, y, z) |
| `rot_deg` | optional tilt [x, y, z] in degrees |
| `mirror` | build a copy on the other side |

Chibi proportions read as cute: head about 45 % of the height, cheeks as separate blobs low on the head, paws as flat blobs on the floor.

## head pose

`"head": {"pivot": [x, y, z], "yaw_deg": -18, "pitch_deg": 10, "roll_deg": 0}` turns and tilts everything tagged `"group": "head"` (blobs, parts, paint rules) about the neck `pivot`; face features (eyes, smile, arcs, sticks, cheeks) follow it automatically. A head turned toward the camera and tilted up on a body turned away reads as alive. `face_center` (toy coordinates) is where `compare` aims its face close-up.

## curved parts

A part with `path` (a list of 3+ points) follows a smooth curve through them instead of a straight base-to-tip line: tails, curled horns, trunks. `width` and `thickness` still go [start, end]; use `"section": 2.0` and equal width and thickness for a round tube.

## face

| Field | Meaning |
|---|---|
| `eyes.origin`, `eyes.dir` | a ray from a point inside the head toward the eye; the eye sits where it leaves the surface. `dir` is for the +Y eye, the other is mirrored |
| `eyes.radius`, `flatten`, `sink` | eye size, how flat (1 = ball), how deep it is set |
| `smile.origin` | a point inside the head the mouth rays start from |
| `smile.spread_deg`, `pitch_deg`, `lift_deg` | how wide the mouth is, how far down it sits (negative = lower), how much the corners lift into a smile |
| `side_lines` | stitched lines on both sides (gills, stripes, whiskers): `x` list of positions, `z_range` from-to, `bow` curve, `origin_z` |
| `cheeks.origin`, `cheeks.dir` | a ray like the eyes', marks the blush spot; leave out for no blush |
| `arcs` | stitched curves on the surface: closed happy eyes, little mouths, brows; `"vertical": true` runs the stroke up-down (the line from nose to mouth). A ray from `origin` at `yaw_deg` (sideways) and `pitch_deg` (up/down) marks the centre; `spread_deg` is the half-width, `lift_deg` bends it (negative = ∩, positive = ∪). `mirror` makes the pair |
| `sticks` | whiskers: start where a ray (`origin`, `yaw_deg`, `pitch_deg`) hits the face, then go `length` along `out` with a slight droop; mirrored by default |

## paint (patterns)

A list of rules applied in order, each blending a colour into the toy over a soft-edged ellipsoid (`center`, `radii`, `soft` 0..1, `mirror`). With `"type": "stripes"` the rule paints bands across `dir` every `period` metres, `width` 0..1 of each period, slightly wavy (`wobble`). Paint stripes first, then the white patches over them. When `paint` is present it replaces the belly rule; the jelly version is the same paint lightened.

## colours and the belly

`colors`: `main`, `belly` (underside), `blush`, `sheen` (fabric shine tint), `line` (smile and arcs), `side_line`, `whisker`, `eye`, and for the jelly version `jelly_main`, `jelly_belly`, `jelly_tint` (the colour light picks up inside the jelly).

`belly` places the underside colour: everything below the centre line + `offset` that does not face up. `chin_start_x` and `chin_drop` lower the line toward the nose (white chin under the smile); `tail_x` stops the belly colour before the tail. `"enabled": false` gives a one-colour toy.

## stage, wag, physics

| Field | Meaning |
|---|---|
| `stage.hover` | gap between the toy and the floor in the shots (m) |
| `stage.backdrop` | studio background colour |
| `stage.yaw_deg` | turn the toy to face the camera more (the cat uses -30) |
| `stage.exposure` | default -1.5; lower it when bright colours look pastel or salmon (the cat uses -1.9) |
| `material.sheen` | fabric shine 0..1 (default 0.6); lower for saturated colours |
| `motion_label` | the web page's motion button text (ว่าย for fish, โยกตัว for sitting animals) |
| `wag.pivot_x` | where the body starts bending (just behind the head) |
| `wag.angle_deg`, `period_s` | swing size and one swing's time |
| `wag.axis` | `"side"` (fish, default) or `"vertical"` (whales, dolphins: flukes go up and down) |
| `physics.drop_height` | how high the toy hops before falling (m) |
| `physics.squish` | 0 firm .. 1 very soft: landing squash and the web page's spring |

## tail_chain (web tail physics)

`tail_chain` makes the tail a springy chain on the web page. Get it with `blender -b toy.blend -P scripts/blender/tail_chain.py -- tail.json`: the script walks the surface from the tail tip and writes ring centres (tip first, Blender axes). Put them in the spec root first and in glTF axes (x, z, -y), cutting where the rings suddenly widen (the body):

| Field | Meaning |
|---|---|
| `points`, `radius` | chain points root to tip (glTF axes, mesh-local) and the tail radius at each |
| `k_root`, `k_tip` | spring stiffness pulling each point back to its rest pose: stiff root, soft tip (220 / 18) |
| `damping` | how fast a swing dies down (3.2) |
| `wag_deg`, `wag_period_s` | the wag motor behind the "แกว่งหาง" button (35, 1.1) |
| `reach`, `root_ramp` | which vertices follow the tail (within 1.7 radii) and how gradually from the root (first 18 %) |

The page adds inertia from the toy's own motion (drop, landing, sway) and flicks the tail when it is tapped.

## Face on the web page: ears, whiskers, blinking eyes

`toy.py rig specs/<toy>.json --write` fills `ears` and `eyes_open` (glTF axes, mesh-local, the web GLB's own space). Whisker physics needs nothing: every `Whisker` strand gets it. With `eyes_open` in the spec, `web` erases the closed-eye lines (paint and sculpted lid) from the page's copy of the toy; the build and its renders keep them.

| Field | Meaning |
|---|---|
| `ears[].tip`, `base`, `radius` | ear tip, the centre of the ring where the ear meets the head, and that ring's radius. Vertices within the cone follow the ear, weighted by height up the ear |
| `ears_physics.k`, `damping` | the ear spring (90) and how fast a swing dies down (5): lower `k` = floppier ears |
| `ears_physics.gain`, `max_deg` | how strongly body motion swings the ears (0.35) and the largest swing (35) |
| `eyes_open[].center`, `normal`, `right` | the middle of a closed-eye line, the surface direction there and the line's direction |
| `eyes_open[].line_width`, `line_height` | the line's size: the eye is sized from it |
| `eyes_open[].path`, `thickness` | the line's shape (a fitted arc, points across and up the face from `center`) and its thickness: the page draws it while the eye is shut |
| `blink.width`, `height`, `depth` | eye width as a share of the line (0.72), height and dome depth as a share of the width (1.25, 0.13) |
| `blink.lid` | how far above the line's middle the eye's top edge sits, in line heights (0.9): the line then reads as the upper lid |
| `blink.sink` | how far the dome sinks into the surface, as a share of its depth (0.35) |
| `blink.every_s` | the average time between blinks (3.2) |
| `blink.line_width` | thickness of the drawn closed-eye line as a share of the measured one (0.5) |
| `blink.glow`, `glow_color` | the warm glow in the lower half of the eye (on, `#6e3f24`); `false` for plain black eyes |
| `whiskers_physics.k`, `damping`, `gain` | whisker spring (320), damping (3) and how strongly body motion swings them (0.15) |

