#!/bin/sh
# review_set.sh SPEC WORKDIR [variant]  -> WORKDIR/review/a<angle>.png + sheet.png (EEVEE, fast)
SPEC=$1; W=$2; V=${3:-clay}; D=$(dirname "$0"); mkdir -p "$W/review"
for a in 0 -60 60 90 180; do
  TOY_PLAIN=$([ "$V" = clay ] && echo 1) python3 "$D/toy.py" still "$SPEC" --variant "$V" --angle $a --engine eevee --work "$W" >/dev/null 2>&1
  mv "$W/$V.png" "$W/review/a$a.png"
done
python3 - "$W/review" <<'PY'
import sys; from PIL import Image, ImageDraw
d=sys.argv[1]; A=[0,-60,60,90,180]; ims=[Image.open(f"{d}/a{a}.png").convert("RGB").resize((432,540)) for a in A]
S=Image.new("RGB",(432*5,560),"white"); g=ImageDraw.Draw(S)
for i,(a,im) in enumerate(zip(A,ims)): S.paste(im,(i*432,20)); g.text((i*432+6,4),f"angle {a}",fill="black")
S.save(f"{d}/sheet.png")
PY
echo "$W/review/sheet.png"
