#!/usr/bin/env bash
# Rebuild rooms/world_cars.glb: build123d wheels (cars.py) + Blender curved bodies (car_bodies.py), packed by pack_glb.py.
# Needs the cad server (`cad server start`) and Blender.   BLENDER=/path/to/blender bash tools/world_assets/cad/exports_cars.sh
set -euo pipefail
SITE="$(cd "$(dirname "$0")/../../.." && pwd)"
BLENDER="${BLENDER:-/home/zhiyi/Softwares/blender-5.2.1-linux-x64/blender}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/wheels" "$TMP/cars"
cd "$SITE/tools/world_assets/cad"
cad run cars.py
# document ids are fixed by script path + function name
declare -A ID=([suv]=769511b5-a692-57e1-8c4f-e8249e54ca42 [sedan]=b72ce619-b238-53db-99f0-5c53224bb308
               [hatchback]=aa479842-9674-5e58-8acc-ceb69c05dee0 [van]=4b39e17c-0f05-58dd-8e25-4da2b4848aed)
for n in suv sedan hatchback van; do
  cad model export "${ID[$n]}" "$TMP/wheels/$n.glb" --tolerance 3 --angle 15
done
"$BLENDER" -b -P car_bodies.py -- "$TMP/cars" "$TMP/wheels" | grep -E '^BODY|Error|Traceback'
cd "$TMP/cars"
"$BLENDER" -b -P "$SITE/tools/world_assets/pack_glb.py" -- "$SITE/rooms/world_cars.glb" car_ suv.glb sedan.glb hatchback.glb van.glb | grep -E '^PACK'
# budget: the World page's extra models; cars get ~1 MB meshopt-compressed
BYTES=$(stat -c %s "$SITE/rooms/world_cars.glb")
echo "world_cars.glb: $BYTES bytes"
[ "$BYTES" -le 1000000 ] || { echo "FAIL: world_cars.glb over the 1,000 KB budget" >&2; exit 1; }
