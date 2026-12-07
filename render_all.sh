#!/bin/sh
# Re-render every animation from the .blend models and rebuild sprites/GIFs/icons.
# needs: pip install bpy pillow   (bpy matches a specific Python version, see pypi.org/project/bpy)
set -eu
cd "$(dirname "$0")/.."
OUT="${OUT:-/tmp/fwmc-frames}"
for c in fuwa moco; do
  blend=$( [ $c = fuwa ] && echo models/fuwawa.blend || echo models/mococo.blend )
  for a in idle sit wag bounce excited sleepy wave; do
    echo "rendering $c $a"
    python3 tools/render_anim.py "$blend" "$OUT/${c}_$a" "$a" 48 256 >/dev/null
  done
done
python3 tools/make_assets.py "$OUT" app gifs
python3 tools/icon.py "$OUT/fuwa_idle/f000.png" "$OUT/moco_idle/f000.png" app/icons
cp app/icons/icon-512.png packaging/fuwamoco-tracker.png
echo "done: app/assets/sprites, app/icons, gifs/"
