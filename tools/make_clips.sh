#!/usr/bin/env bash
# Robot clips for the Environment examples stage (env.html CLIPS): one sped-up, silent loop per room (the whole task) plus a poster.
# Usage: tools/make_clips.sh <dir with the source recordings>. Speeds must match CLIPS[...].x in env.html.
set -euo pipefail
SRC=${1:?source dir}; OUT=$(cd "$(dirname "$0")/.." && pwd)/media
enc() {   # room source start end speed
  ffmpeg -v error -y -ss "$3" -to "$4" -i "$SRC/$2.mp4" -an -vf "setpts=PTS/$5,fps=30,scale='min(1280,iw)':-2" \
    -c:v libx264 -preset slow -crf 26 -pix_fmt yuv420p -movflags +faststart "$OUT/ex_$1.mp4"
  ffmpeg -v error -y -i "$OUT/ex_$1.mp4" -frames:v 1 -q:v 4 "$OUT/ex_$1.jpg"
}
enc es12 3962a93f9538022471d723dc0f004521 0 999 3
enc es13 cb68d1187233a3045a7cfa6ea30b6fc8 0 999 3
enc es14 df6053348034077c76435d4ba1e6a3d4 0 999 3
enc es15 77d5ce2e41bb13529edf306c405d454b 0 25.5 1.5
enc es17 1621bdecaf5e15cc329eba417f9be63e 3 999 3   # the arm jitters in the first frames: skip them
enc es18 7ef9283dcb15fb6e3345dc57786b215e 0 57 4
enc es16 9b825f4c0584ac9e9bf53975e3fe59d0 0 34.9 2
enc es19 e5cd066f35ba7cbb8c0431e89c6c14d1 0 999 4
enc es20 6b0b2d1e1677e366a538193744d588aa 0 999 3
enc es21 9666eff9228b96f22d176b3c64351fa9 0 999 5
# 2-EX7..2-EX16 (re-recorded without arm jitter, replacing EX7..EX16) arrive cut to length: whole file, real speed (no x in CLIPS).
for n in 1 2 3 4 5 6 7 8 9 10; do enc "es$(printf %02d $n)" "2-EX$((n + 6))" 0 99 1; done
# es06 and es07 re-recorded again without object jitter (EX12/EX13-cameras zips, the agentview_left camera; the demo uses the same takes)
enc es06 EX12-agentview_left 0 99 1
enc es07 EX13-agentview_left 0 99 1
# es16 (Repair Workshop) re-recorded: arrives cut to length, real speed (no x in CLIPS)
enc es16 repair-workshop-v2 0 99 1
