#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Starts the SaGa 2 player that setup.sh built. Extra arguments go to the runner (nds_runner --help lists them).
# SAGA2_DIR picks a build folder other than build/ (the --dir given to setup.sh).
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
DIR=${SAGA2_DIR:-$HERE/build}
PLAYER=$DIR/work/player/nds_runner
[ -x "$PLAYER" ] || { echo "run: no player at $PLAYER - run ./setup.sh first" >&2; exit 1; }
[ -f "$DIR/rom-path" ] || { echo "run: $DIR/rom-path is missing - run ./setup.sh again" >&2; exit 1; }
ROM=$(cat "$DIR/rom-path")
STATE=$DIR/state
mkdir -p "$STATE"

# Display settings: start from the defaults once, then keep the settings menu's choices. Every launch starts on the
# main screen (the swap and a "Bottom only" single screen are not meant to stick).
SET=$STATE/settings.ini.display
[ -f "$SET" ] || cp "$HERE/settings.ini.display.default" "$SET"
sed -i -e 's/^display\.swap=.*/display.swap=0/' -e 's/^display\.layout=4$/display.layout=3/' "$SET"
grep -q '^display\.internal=' "$SET" || echo 'display.internal=4' >>"$SET"

# --performance-governor off: the game's boot always runs slowly for ~4 s, and the governor answers that by dropping
# to native resolution for the whole session. Turn it back on (remove the flag) only on a machine that can't hold
# 60 fps at the chosen 3D resolution.
# --gamepad-bindings: positional layout like other DS emulators: DS A = right face button, B = bottom, X = top,
# Y = left.
cd "$DIR"
exec "$PLAYER" "$DIR/work/inputs" --interactive --rom "$ROM" --config "$HERE/game.toml" \
    --firmware-path "$DIR/work/inputs/firmware.bin" \
    --save-path "$STATE/saga2.sav" --firmware-state-path "$STATE/firmware-state.bin" \
    --runtime-settings-path "$STATE/settings.ini" --diagnostics-dir "$STATE/diagnostics" \
    --savestate-dir "$STATE/savestates" \
    --gamepad-bindings "12,13,14,15,2,1,4,3,10,11,7,5" --performance-governor off \
    "$@"
