# plush-toy-3d: make 3D plush toys with Claude Code

**English** | [ภาษาไทย](README.th.md)

<p align="center"><img src="docs/shark.png" width="300" alt="Pink plush shark"> <img src="docs/cat.png" width="300" alt="Orange plush cat"></p>

This skill lets Claude Code build a 3D stuffed-animal toy from a plain-language request. You don't open Blender yourself, you don't need to know 3D, and you don't calculate anything.

What you get from one animal:

- Two still images: soft fabric (Plush) and clear jelly (Jelly)
- A vertical 9:16 story clip in 4 stages: wireframe → fabric → jelly → bouncy physics, with agent-role tags
- A playable 3D web page: rotate it, switch materials, make it swim, drop it, and tap it to squish. Tails, ears and whiskers swing with real spring physics, and the eyes blink

Both pictures above were made with this skill. The shark is built from basic shapes; the cat was sculpted by a local AI model from one picture.

<p align="center"><img src="docs/cat_face_demo.gif" width="360" alt="The cat on its web page: it blinks, squints when squeezed, its ears flop when it lands and its whiskers spring"></p>

On the web page the cat blinks, squints when you squeeze it, and its ears and whiskers swing with spring physics when it lands or when you tap them. [Watch the clip in full quality (mp4)](docs/cat_face_demo.mp4).

## Install (once)

1. Install [Claude Code](https://claude.com/claude-code)
2. Put the skill in `~/.claude/skills/plush-toy-3d` (Windows: `%USERPROFILE%\.claude\skills\plush-toy-3d`), either way:
   - `git clone https://github.com/PanithanNanti/plush-toy-3d ~/.claude/skills/plush-toy-3d`
   - or click Code → Download ZIP and unpack it into that folder
3. Open Claude Code and paste this, so it prepares your machine:

```
Check whether this machine is ready for the plush-toy-3d skill: it needs Blender 5.2 or newer, ffmpeg and Python Pillow.
For anything missing, tell me how to install it and ask before installing.
```

## Ready-made prompts

Copy these into Claude Code. Change only the words in square brackets.

**1. Try the example first (shark)**

```
Use the plush-toy-3d skill to build the shark from specs/shark.json, then render it as plush and as jelly.
Open the images and look at them yourself before sending them to me.
```

**2. Make a new animal**

```
Use the plush-toy-3d skill to make a plush [seal], [light grey] with a [white] belly.
It has [2 front flippers and a flat two-lobed tail], big round eyes, pink cheeks and a wide smile.
Make it chubby, round and huggable like a fabric toy.
Loop: render with --quick, open the image yourself, say what looks wrong before you change anything, and repeat until it passes the checklist in the skill.
Then render the final plush and jelly images.
```

**2.1 Sculpt from a picture (attach a picture of a toy or animal you like)**

```
Use the plush-toy-3d skill to make a toy that matches the attached picture.
Start by listing what you see: proportions, every body part, the colour of each region, the face.
Then write a new spec based on specs/cat.json (for a sitting animal) or shark.json (for a swimming one).
Sample colours from the picture's pixels; do not guess.
Loop: toy.py compare --ref <picture> --matched --quick, then open the comparison sheet (whole body + face close-up + outline overlay).
Tell me the outline overlap score (iou) every round.
Fix one group at a time: pose/angle -> shape -> colour -> face -> fabric, until nothing is left that a viewer would notice.
```

**3. Change one thing at a time**

```
[Make the dorsal fin about 20% smaller] / [Make the eyes a little bigger] / [Change it to pastel mint green]
/ [Wag the tail more slowly] / [Make it softer and bouncier]
Change only the spec, then render with --quick so I can compare it with the last round.
```

**4. Story clip**

```
Make the story clip of the [seal]. Try --quick first and show me a frame from each stage.
If it looks right, run the full version in the background and tell me where the MP4 is when it's done.
```

**5. Playable web page**

```
Make the web page for the [seal] with toy.py web. Open it in a browser and check there are no errors,
then publish it so I get a link to share.
```

For a toy with ears and closed-eye lines (like the cat), add the ear physics and blinking eyes:

```
Run toy.py rig on the [cat] and show me rig_check.png. If the markers sit on the ear tips and the eye lines,
run it again with --write, rebuild the web page, and check that the ears swing and the eyes blink.
```

**6. Let a team of agents work at once**

```
Use the plush-toy-3d skill to make a [seahorse], splitting the work between subagents by the role table in the skill:
Shape builds the form, Skin does the colours and face, Physics sets the bounce, Audit checks images from 3 angles.
Audit decides whether it passes. Then combine the results into images, a clip and a web page.
```

**7. Go further**

```
Add [2 ears] to the [rabbit] by adding a new part to the spec ([flat "x", mirror true])
```

```
Export this toy as GLB so I can use it in [Unity / Roblox / my website]
```

## Tips

- **A rough first round is normal:** the example shark went through 6 rounds of fixes. Have Claude open the image itself every round and name what is wrong before it changes anything.
- **Always use `--quick` first:** a small image takes a few seconds. A full clip takes about 2 hours on a Mac M4, because jelly and physics need real light calculation.
- **Describe, don't give numbers:** say "chubbier" or "rounder fins". Claude turns that into spec values.
- **Compare from the same camera:** `toy.py match --ref <picture>` finds the camera the picture was taken from in about 2 seconds and scores how well the toy's outline overlaps it (1.0 = identical). Comparing from a camera picked by eye cost us many rounds on the cat. The picture needs a plain background or transparency.
- **To learn what each value does:** see `references/spec-format.md`
- **If something goes wrong:** see `references/troubleshooting.md`. Every problem we hit has its fix there.
- **Labels are in Thai:** the buttons on the web page and the labels in the story clip are written in Thai. Ask Claude to change them to your language (they are in `assets/viewer.html` and `scripts/toy.py`).

## What's in the pack

| File | What it does |
|---|---|
| `SKILL.md` | The guide Claude reads: steps, checklist, agent roles |
| `scripts/toy.py` | The main command: build, still, story, clip, web, compare, match, rig |
| `scripts/blender/*.py` | The workers inside Blender: shaping, rendering, swimming, physics, export |
| `scripts/gpu/*.py` | Image-to-3D with Hunyuan3D, for a machine with an NVIDIA GPU (mode 2) |
| `assets/viewer.html` | Template for the 3D web page (three.js) |
| `specs/shark.json`, `specs/whale.json`, `specs/cat.json` | 3 example animals: a swimming fish, a whale, and a sitting cat (with stripes and whiskers) |
| `references/` | What every spec value means, and how to fix problems |

License: MIT. Use it, change it and share it.

## Mode 2: match a picture closely, with image-to-3D AI on your own machine

Use this when the character has a complex face (a cat, a dog, a cartoon character) and you want it to look like the original picture. You need a machine with an NVIDIA GPU with about 8 GB of memory or more (sculpting used about 7.6 GB and 1.5 minutes per toy in our runs). There is no usage fee.

What Claude does for you (type "sculpt this picture with the AI mesh"):
1. Removes whiskers and other thin lines from the picture first. Otherwise the AI sculpts them as raised ridges.
2. Sculpts the shape with Hunyuan3D-2.1 from the single picture (`scripts/gpu/gen21.py`), 2–3 variants, and picks the best one.
3. Renders the model as plain clay from 4 sides (`scripts/blender/ortho_views.py`), has an image AI paint those renders to match the original without touching the outlines, then projects the colours back (`mesh.project`). The colours then line up with the shape.
4. Adds whiskers as 3D strands (`sticks`) and tail physics (`scripts/blender/tail_chain.py` + `tail_chain` in the spec), then ear physics and blinking eyes for the web page (`toy.py rig`).
5. Has a team of reviewers (likeness, anatomy, physics, colour) look at the images every time before saying it is done.

`specs/cat_ai_example.json` is the spec of the orange cat in the picture above. Read it as a model for the values. The `shape.glb` and the 4 painted views it points to are not included; make your own from your picture with steps 2–3.

The values are explained in `references/spec-format.md`, and the problems we met with their fixes are in `references/troubleshooting.md`.

## Sources and credits

This skill collects and builds on the work of several people. Thank you all.

| Source | What it gave |
|---|---|
| The clip "ปล่อยฝูง Agent ปั้นน้องฉลามเยลลี่" (a swarm of agents builds a jelly shark) by HiSodium | The inspiration, and the idea of several agents building together |
| [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills) | Base skills for driving Blender (installed separately; works alongside this one) |
| [gokayfem/image-to-sculpt](https://github.com/gokayfem/image-to-sculpt) | The principle that the reference picture decides, and measuring results against it |
| [nanocle/Charakuru](https://github.com/nanocle/Charakuru) | Stopping for a check at each step, and the idea of sculpting head and body separately (tried, not used) |
| [grapeot/image-to-figure-skill](https://github.com/grapeot/image-to-figure-skill) | The step structure: turnaround → check the picture → sculpt → compare |
| [Hunyuan3D-2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) by Tencent | The image-to-3D model that runs locally (download it yourself under its own license) |
| [EL4CTEO/rust-blender-mcp](https://github.com/EL4CTEO/rust-blender-mcp) | The idea of laying the model's outline over the photo and keeping one Blender open for many fast looks; `match` does this in plain Blender, so nothing extra to install |
| Blender, three.js | The tools for sculpting, rendering and the 3D web page |

All code in this repo was written new; none was copied from the projects above.
