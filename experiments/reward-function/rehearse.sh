#!/usr/bin/env bash
# One-host CPU exercise only. Keep the newly created stores private.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
assets=$(cd "$1" && pwd -P)
scratch=$(mktemp -d "$PWD/local-review.XXXXXXXX")
echo "Private rehearsal folder $scratch"
cp "$here/setup.sh" "$here/live.py" "$scratch"
cp -R "$here/reward-separation" "$scratch"
ln -s "$assets" "$scratch/assets"
cd "$scratch"
bash setup.sh
python3 -B live.py
