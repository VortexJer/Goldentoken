#!/usr/bin/env bash
set -u
BIN="/c/Users/Joaquin ERE/Desktop/goldentokens/bin/refprep.py"
DIR="/c/Users/Joaquin ERE/Desktop/goldentokens/scratch_refprep"
cd "$DIR"

run() {
  local label="$1"; shift
  local t0 t1 ms
  t0=$(date +%s%N)
  out=$(python "$BIN" "$@" 2>&1)
  rc=$?
  t1=$(date +%s%N)
  ms=$(( (t1 - t0) / 1000000 ))
  echo "=== $label (rc=$rc, ${ms}ms) ==="
  echo "$out"
  echo
}

declare -A CORRECT_BG=(
  [01_green_studio]=green
  [02_white_studio]=white
  [03_gray_studio]=gray
  [04_dark_studio]=dark
  [05_low_contrast]=auto
  [06_white_with_shadow]=white
  [07_vignette_gray]=auto
  [08_green_uneven]=green
  [09_green_subject_greenish]=green
  [10_textured_noisy_bg]=gray
)

for name in 01_green_studio 02_white_studio 03_gray_studio 04_dark_studio 05_low_contrast 06_white_with_shadow 07_vignette_gray 08_green_uneven 09_green_subject_greenish 10_textured_noisy_bg; do
  img="$DIR/${name}.png"
  cbg="${CORRECT_BG[$name]}"
  run "silhouette:${name}:auto" silhouette "$img" --bg auto -o "$DIR/${name}.sil_auto.png"
  run "silhouette:${name}:correct(${cbg})" silhouette "$img" --bg "$cbg" -o "$DIR/${name}.sil_correct.png"
  run "measure:${name}:auto" measure "$img" --scale-mm-px 1.0 --bg auto
  run "measure:${name}:correct(${cbg})" measure "$img" --scale-mm-px 1.0 --bg "$cbg"
done
