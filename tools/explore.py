#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Headless SaGa 2 driver: boot the runner with its debug server, feed a key
script, save PNG screenshots + a coverage manifest.

script: whitespace-separated steps "<vblanks>:<keys>" where keys is a '+'
joined list of A,B,X,Y,L,R,START,SELECT,UP,DOWN,LEFT,RIGHT or '-' for none.
'shot' as a step saves a screenshot. 'touch:x,y,frames' taps the touch screen. 'save:<file>'/'load:<file>' = savestates.
The debug "keys" mask is 12 bits active-low: KEYINPUT 0-9 + X (bit 10) and
Y (bit 11) from EXTKEYIN. 0xFFF = all released (0x3FF would HOLD X+Y).
"""
import argparse, json, os, socket, struct, subprocess, sys, time, zlib
from pathlib import Path

BITS = dict(A=0, B=1, SELECT=2, START=3, RIGHT=4, LEFT=5, UP=6, DOWN=7, R=8, L=9, X=10, Y=11)


def png(path, w, h, rgb):
    raw = b"".join(b"\x00" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--framework", type=Path, required=True)
    ap.add_argument("--rom", type=Path, required=True)
    ap.add_argument("--game-toml", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--save", type=Path, help="cartridge save file to use (copied)")
    ap.add_argument("--script", required=True)
    a = ap.parse_args()
    sys.path.insert(0, str(a.framework / "oracle"))
    from _client import DebugClient
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cmd = [str(a.player), str(a.work / "inputs"), "--serve", "--port", str(port), "--rom", str(a.rom),
           "--config", str(a.game_toml), "--firmware-path", str(a.work / "inputs/firmware.bin"),
           "--firmware-state-path", str(out / "firmware-state.bin"), "--diagnostics-dir", str(out / "diagnostics")]
    if a.save:
        sav = out / "game.sav"
        sav.write_bytes(a.save.read_bytes())
        cmd += ["--save-path", str(sav)]
    else:
        cmd += ["--no-save"]
    env = dict(os.environ, NDS_DEEP_TRACE="0", NDS_HOSTPROF="off")
    log = (out / "runner.log").open("wb")
    p = subprocess.Popen(cmd, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT)
    c = None
    try:
        for _ in range(300):
            if p.poll() is not None:
                raise SystemExit("runner exited early")
            try:
                c = DebugClient(port=port, timeout=1800)
                break
            except OSError:
                time.sleep(.1)
        shot = 0
        frame = 0
        t0 = time.monotonic()
        for step in a.script.split():
            if step == "shot":
                for e in ("A", "B"):
                    w, h, rgb = c.framebuffer(e)
                    png(out / f"f{frame:06d}-{shot:03d}-{e}.png", w, h, rgb)
                shot += 1
                continue
            if step.startswith("save:") or step.startswith("load:"):
                verb, f = step.split(":", 1)
                print(step, c.cmd("state_save" if verb == "save" else "state_load", path=str(out / f) if "/" not in f else f))
                if verb == "load":
                    frame = c.cmd("event_counts")["vblank9"]
                continue
            if step.startswith("touch:"):   # touch:x,y,frames  (tap then release)
                x, y, n = (int(v) for v in step[6:].split(","))
                c.cmd("touch", x=x, y=y, down=True)
                frame += n
                c.cmd("run_to_event", event="vblank9", count=frame, stall=600000)
                c.cmd("touch", x=x, y=y, down=False)
                continue
            n, keys = step.split(":")
            mask = 0xFFF
            if keys != "-":
                for k in keys.split("+"):
                    mask &= ~(1 << BITS[k])
            c.cmd("keys", mask=mask)
            frame += int(n)   # run_to_event counts are ABSOLUTE vblank numbers
            r = c.cmd("run_to_event", event="vblank9", count=frame, stall=600000)
            if not r.get("reached") or r.get("terminal"):
                print("STOP", frame, r)
                break
        el = time.monotonic() - t0
        c.cmd("keys", mask=0xFFF)
        cov = c.cmd("static_coverage")
        c.cmd("coverage_manifest", path=str(out / "coverage.json"))
        rep = {"frames": frame, "seconds": el, "fps": frame / el if el else 0, "coverage": cov}
        (out / "report.json").write_text(json.dumps(rep, indent=1))
        print(json.dumps(rep))
    finally:
        if c:
            c.close()
        if p.poll() is None:
            p.terminate()
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()


if __name__ == "__main__":
    main()
