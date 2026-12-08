# Troubleshooting

Every row happened while building this skill. Find the symptom, check the cause, apply the fix.

| Symptom | Cause | Fix |
|---|---|---|
| Wavy or saw-tooth stripes in the chrome check; zig-zag lines inside the jelly | the loft before remeshing was too coarse and the remesh copied its facets (wave length about 4 cm) | keep `rings` 360 and 192/128 points per ring (the build default); after hand edits to `build.py` re-run the chrome check |
| A groove ring around the snout | the nose rounding did not meet the body smoothly | use `snout` (an elliptic envelope multiplied into the whole profile), not a separate nose shape |
| Thin blade-like fins with sharp edges | thickness too small, plain ellipse section | thickness about a third of the width, `section` 2.7, `tip_round` 0.72 |
| Square-cut part tips | the tube is capped flat | `tip_round` < 1 rounds the last stretch |
| Colours pale, pastel or salmon instead of the picture's orange | the studio is overexposed and the tone mapper bleaches highlights toward white | lower `stage.exposure` (default -1.5, the cat needs -1.9) and `material.sheen`; sample hex colours from the picture |
| The toy never looks like the picture however the shape is changed | it is being compared from another camera: the angle was picked by eye, and the camera height cannot be set with `--angle` | `toy.py match --ref`, then `compare --matched` / `still --matched`: the cat's by-eye angle (30) overlapped the picture 0.79, the matched camera (44, lower) 0.95 |
| `match: could not separate the subject from the background` | the picture's background is not plain (a checkerboard, a scene) | use a transparent PNG or a version on a plain background |
| A face looks wrong but you cannot say why | judging one render alone | `toy.py compare --ref`: the side-by-side and the face close-up make each difference nameable |
| Eyes look metallic grey | they mirror the grey backdrop | eye specular 0.35, coat 0.5 (build default) |
| Smile sticks out past the nose | `pitch_deg` too high | lower it (more negative) until the corners sit inside the outline at `--angle 0` and `--angle 60` |
| Blush lands under the jaw | the cheek ray points down too much | `cheeks.dir` z near 0 |
| `ray missed the body` error | a face ray origin is outside the body | move `origin` inward (toward x of the head centre, y = 0) |
| `KeyError ... "Jelly" not found` when rendering | a material no object uses is dropped on save | the build sets `use_fake_user` on Plush, Jelly and Chrome |
| First render takes about 4 minutes | Metal compiles its kernels once | wait; later renders are fast |
| Vertical clip cuts the toy off, or the backdrop's edge shows | lens too long for 9:16, backdrop too small for the orbit | the story uses a horizontal sensor fit and a 60 m wide backdrop |
| Physics: the toy hardly moves, cage points stay behind | lattice points carry no soft-body goal weight, so the goal is 0 | pin it: `goal_min = goal_max = goal_default` (physics.py does) |
| Physics: the toy collapses to half height or sticks above the floor | goal too weak (below about 0.85) or collider fighting the goal | keep goal 0.85, spring 0.55, friction 0.3; squash comes from the timed squash and stretch, not from softer springs |
| Physics: no visible squash | soft body alone gives only about 6 % | the timed squash on landing is scaled by `physics.squish`; 0.5 gives about 0.85 |
| Web page shows nothing | the GLB failed to parse, or the page was opened from a sandbox that blocks the CDN | check the browser console; the page loads three.js from cdn.jsdelivr.net |
| Thai labels missing in the clip | no Thai font found, or Pillow missing | install Pillow; on Linux install fonts-noto (NotoSansThai) |
| AI-mesh colours shifted or doubled against the picture | the mesh outline differs from the picture's, so no scaling or warping of the picture lines up | render the model itself as clay from 4 orthographic sides (`scripts/blender/ortho_views.py`), have the image model paint those renders keeping every contour, project them back with `project.fit "box"`; check by laying the orthographic render over the painted view |
| Web page shows a projected toy pale pink | the viewer read the colours as belly/blush masks | the viewer treats `mesh.project` toys as painted (fixed); `stage.web_yaw_deg` turns the face to the first view |
| Whiskers or stripes come out as raised ridges on an AI mesh | the image-to-3D model sculpts every line it sees | remove whiskers (and fade stripes) in the input picture first; add whiskers as `sticks` and stripes in the colour pass |
