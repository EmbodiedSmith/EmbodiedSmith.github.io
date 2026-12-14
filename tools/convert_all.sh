#!/usr/bin/env bash
# Bake dataset scenes into the site's three web models:
#   rooms/<id>_hi.glb  (all the triangles, 8192 atlas: loaded for the room you are in)
#   rooms/<id>_lo.glb  (0.3, 2048 atlas)   rooms/<id>_lo2.glb  (0.06, 512 atlas: shown first)
#   BLENDER=/path/to/blender tools/convert_all.sh USDZ_DIR [ID ...]
# USDZ_DIR holds <NN>_<name>_v01.usdz from ES-Lab/ESEnv-2k; IDs default to every file there (es<NN>).
# Each room's front wall (the side the dataset's overview camera looks from; south when there is no camera) is cut
# away and turned to face +z, where the World page puts the street or plaza.
# Exposure per room is built in (03 bright: -0.6; Arena scenes 11, 13-16 dim: 1.5; others 0). Extra convert.py options
# per room: EXTRA_es03="..."; for every room: CONVERT_OPTS (default "--device OPTIX", GPU bake; "" for CPU).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
B="${BLENDER:-blender}"
SRC_DIR="$1"; shift
ids=("$@")
if [ ${#ids[@]} -eq 0 ]; then
  for f in "$SRC_DIR"/*_v01.usdz; do ids+=("es$(basename "$f" | cut -c1-2)"); done
fi
# 04: eight washer towers of 310k triangles each; at the usual 200k for the whole room they crumple (torn panels,
# smeared doors). 700k leaves each about 60k. --outwards: their casings are double skins that cross once decimated, see face_outwards.
: "${EXTRA_es04:=--tris 700000 --outwards 1}"
# 16 (V24 rebuild, white tile walls): 1.5 clips the walls; 1.0 sits with 13-15 (convert.py takes the last --exp).
# --crop: the brick facing (Masonry0-5) stands at y -3.146, 3 cm proud of the inner wall line the default cut is
# measured from, so the default cut (-3.147) left its inward faces standing as a closed front wall in the World.
: "${EXTRA_es16:=--fill 150 --exp 1.0 --crop -3.12}"
# 13-16 ship with one weak lamp or none: a 150 W ceiling panel (convert.py --fill) lights them like the other rooms.
for n in 13 14 15 16; do v=EXTRA_es$n; [ -n "${!v:-}" ] || printf -v "$v" %s "--fill 150"; done
exp_of() { case $1 in 03) echo -0.6 ;; 11|13|14|15|16) echo 1.5 ;; *) echo 0 ;; esac; }
R="$HERE/../rooms"
for id in "${ids[@]}"; do
  nn="${id#es}"
  src=$(ls "$SRC_DIR"/${nn}_*_v01.usdz)
  if [ -f "$R/${id}_hi.glb" ]; then echo "skip $id (done)"; continue; fi
  extra_var="EXTRA_${id}"; extra="${!extra_var:-}"
  echo "== $id <- $src exp $(exp_of "$nn") $extra"
  # shellcheck disable=SC2086
  "$B" -b -P "$HERE/convert.py" -- "$src" "$id" --fit 0 --extras 0 --amb 0.2 --res 8192 --exp "$(exp_of "$nn")" \
    ${CONVERT_OPTS---device OPTIX} $extra > "$HERE/work_${id}.out" 2>&1 \
    || { echo "FAIL $id (see tools/work_${id}.out)"; continue; }
  for t in "lo2 0.06 512" "lo 0.3 2048" "hi 1 8192"; do
    set -- $t
    "$B" -b --python "$HERE/make_room_lo.py" -- "$R/${id}.glb" "$R/${id}_$1.tmp.glb" "$2" "$3" nonormals >> "$HERE/work_${id}.out" 2>&1
  done
  for k in lo2 lo hi; do mv "$R/${id}_$k.tmp.glb" "$R/${id}_$k.glb"; done   # all three or none: a half-done room never shows
  ls -la "$R/${id}"_*.glb
done
