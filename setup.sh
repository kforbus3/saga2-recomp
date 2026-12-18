#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Builds the English SaGa 2 player from your own Japanese ROM, DS BIOS and firmware dumps.
#
#   ./setup.sh --rom JAPANESE.nds --bios9 PATH --bios7 PATH --firmware PATH [--patch TRANSLATION.7z] [--dir DIR] [--jobs N] [-- BUILD-ARGS...]
#
# --rom is the Japanese No-Intro dump (.nds, or a .zip holding it). The English translation is applied for you:
# setup finds the .7z from its romhacking.net page in your Downloads folder, the current folder or beside this
# script, or takes it (or the .xdelta in it) from --patch; see README.md. DIR (default: build/ beside this script)
# receives the English ROM, the framework source, the generated code, the player and, later, your save and
# settings. Everything after "--" goes to tools/saga2_build.py (for example --rounds 6). The build is resumable:
# if it stops, run the same command again and it carries on from the last finished stage.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
# The SMTDSDSRecomp kit (MIT) carries the exact ndsrecomp + recomp-ui source this port is built and tested on.
KIT_URL=https://github.com/NJH-1001/SMTDSDSRecomp.git
KIT_COMMIT=f2671e58a90ba35546ea6daf2581c192b128f4a6

usage() { sed -n '3,12p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
die() { echo "setup: $*" >&2; exit 1; }

ROM='' PATCH='' BIOS9='' BIOS7='' FIRMWARE='' DIR="$HERE/build" JOBS=$(nproc 2>/dev/null || echo 4)
while [ $# -gt 0 ]; do
    case "$1" in
        --rom) ROM=$2; shift 2 ;;
        --patch) PATCH=$2; shift 2 ;;
        --bios9) BIOS9=$2; shift 2 ;;
        --bios7) BIOS7=$2; shift 2 ;;
        --firmware) FIRMWARE=$2; shift 2 ;;
        --dir) DIR=$2; shift 2 ;;
        --jobs) JOBS=$2; shift 2 ;;
        -h|--help) usage ;;
        --) shift; break ;;
        *) echo "setup: unknown option $1" >&2; usage 1 ;;
    esac
done
[ -n "$ROM" ] && [ -n "$BIOS9" ] && [ -n "$BIOS7" ] && [ -n "$FIRMWARE" ] || usage 1

# Tools
for t in python3 git cmake ninja xdelta3; do command -v "$t" >/dev/null || die "$t is not installed (see README.md, Requirements)"; done
command -v c++ >/dev/null || command -v g++ >/dev/null || command -v clang++ >/dev/null || die "no C++ compiler found"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die "Python 3.11 or newer is needed"
command -v ccache >/dev/null || echo "setup: ccache not found - the build works without it, but rebuilds will take as long as the first one"

# Your files: checked, never copied anywhere but DIR, never uploaded
for f in "$ROM" ${PATCH:+"$PATCH"} "$BIOS9" "$BIOS7" "$FIRMWARE"; do [ -f "$f" ] || die "file not found: $f"; done
size() { wc -c <"$1" | tr -d ' '; }
[ "$(size "$BIOS9")" = 4096 ] || die "$BIOS9 is not a 4 KiB ARM9 BIOS"
[ "$(size "$BIOS7")" = 16384 ] || die "$BIOS7 is not a 16 KiB ARM7 BIOS"
[ "$(size "$FIRMWARE")" = 262144 ] || die "$FIRMWARE is not a 256 KiB DS firmware"
mkdir -p "$DIR"
DIR=$(cd "$DIR" && pwd)

# The English patch, found where a browser saves it. romhacking.net refuses downloads by scripts, so it is
# downloaded once by hand; from then on setup finds it by its exact size (a renamed copy still matches) and
# tools/apply_english.py accepts it only if the result is the English ROM this port is built on.
PATCH_PAGE=https://www.romhacking.net/translations/1610/
PATCH_SIZES=" 23544826 30092260 "   # the .7z as downloaded / the .xdelta inside it
find_patch() {
    local d f dl=
    command -v xdg-user-dir >/dev/null && dl=$(xdg-user-dir DOWNLOAD 2>/dev/null || true)
    for d in "$PWD" "$HERE" "$dl" "$HOME/Downloads"; do
        [ -n "$d" ] && [ -d "$d" ] || continue
        for f in "$d"/*.7z "$d"/*.zip "$d"/*.xdelta; do
            [ -f "$f" ] || continue
            case "$PATCH_SIZES" in *" $(size "$f") "*) echo "$f"; return 0 ;; esac
        done
    done
    return 1
}

# The English ROM: your Japanese dump + the translation patch, checked before and after (tools/apply_english.py)
WANT=$(sed -n 's/^sha1 = "\([0-9a-f]*\)"/\1/p' "$HERE/game.toml")
EN="$DIR/saga2-english.nds"
if [ ! -f "$EN" ] || [ "$(python3 -c 'import hashlib, sys; print(hashlib.sha1(open(sys.argv[1], "rb").read()).hexdigest())' "$EN")" != "$WANT" ]; then
    if [ -z "$PATCH" ]; then
        PATCH=$(find_patch) || die "the English patch was not found. Download it once, in a browser, from
  $PATCH_PAGE
  (\"SaGa 2 - Hihou Densetsu - Goddess of Destiny - English Translation.7z\", 23,544,826 bytes) into your
  Downloads folder or this folder, and run setup again: it is found and applied for you. romhacking.net does
  not allow downloads by scripts, so setup cannot fetch it itself."
        echo "setup: English patch: $PATCH"
    fi
    python3 -I "$HERE/tools/apply_english.py" --rom "$ROM" --patch "$PATCH" --out "$EN"
fi
ROM=$EN

# Framework source at the pinned commit
if [ ! -d "$DIR/kit/.git" ]; then
    echo "setup: fetching the framework source (SMTDSDSRecomp ${KIT_COMMIT:0:7})"
    git clone -q "$KIT_URL" "$DIR/kit"
    git -C "$DIR/kit" checkout -q "$KIT_COMMIT"
fi
[ "$(git -C "$DIR/kit" rev-parse HEAD)" = "$KIT_COMMIT" ] || die "$DIR/kit is not at commit $KIT_COMMIT; delete it and run setup again"

# Remember the ROM for run.sh
python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$ROM" >"$DIR/rom-path"

python3 "$HERE/tools/saga2_build.py" --rom "$ROM" --bios9 "$BIOS9" --bios7 "$BIOS7" --firmware "$FIRMWARE" \
    --work "$DIR/work" --framework "$DIR/kit/deps/ndsrecomp" --ui "$DIR/kit/deps/recomp-ui" \
    --game-toml "$HERE/game.toml" --jobs "$JOBS" --compute "$@"

if [ -x "$DIR/work/player/nds_runner" ]; then
    echo
    echo "setup: done. Start the game with ./run.sh"
    echo "setup: work/player/nds_runner contains code generated from your ROM - keep it to yourself."
fi
