#!/usr/bin/env bash
# One original five-second fal generation, then publish it in the website intro.
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
cd "$repo/backend-django"
demo_dir="$HOME/MotionMagicAi-public-demo"
mkdir -p "$demo_dir"
chmod 700 "$demo_dir"
git show origin/dev:scripts/create-intro-sample.py > "$demo_dir/create-intro-sample.py"
if [ ! -f "$demo_dir/intro-original.mp4" ]; then
  cp studio/static/motion_web/studio-intro.mp4 "$demo_dir/intro-original.mp4"
fi
docker compose -f compose.aws.yaml run --rm --no-deps \
  --user "$(id -u):$(id -g)" \
  -v "$demo_dir:/demo" api python /demo/create-intro-sample.py
test -s "$demo_dir/studio-intro.mp4"
test -s "$demo_dir/studio-intro-poster.webp"
cp "$demo_dir/studio-intro.mp4" studio/static/motion_web/studio-intro.mp4
cp "$demo_dir/studio-intro-poster.webp" studio/static/motion_web/studio-intro-poster.webp
docker compose -f compose.aws.yaml up -d --no-deps --build api
printf '%s\n' 'Published: Google button fix and an original AI output at the start of the intro.'
