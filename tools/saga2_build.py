#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the SaGa 2 (CSGJ, English patch) ndsrecomp player.

Adapted from the SMTDSDSRecomp kit installer (MIT). Real retail BIOS boot,
static banks for ARM9 main + ITCM, ARM7 (+ its WRAM copy) and all five ARM9
overlays, then copied-code coverage promotion rounds.

Stages are resumable: every finished stage leaves a stamp in <work>/stamps.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, socket, subprocess, sys, time, tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha1(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


class Build:
    def __init__(self, a):
        self.a = a
        self.work = a.work.resolve()
        self.fw = a.framework.resolve()
        self.ui = a.ui.resolve()
        self.bank_dir = self.work / "banks"
        self.title_dir = self.work / "title-banks"
        self.rc = self.work / "recompiler" / "nds_recompile"
        self.log = self.work / "build.log"
        self.rom = a.rom.resolve()
        self.rom_sha1 = sha1(self.rom)
        self.game_toml = a.game_toml.resolve()
        self.stamps = self.work / "stamps"

    # -- helpers ----------------------------------------------------------
    def run(self, *cmd, env=None):
        print("+", Path(str(cmd[0])).name, " ".join(str(x) for x in cmd[1:4]), flush=True)
        with self.log.open("ab") as log:
            log.write(("\n+ " + " ".join(str(x) for x in cmd) + "\n").encode())
            log.flush()
            subprocess.run([str(x) for x in cmd], check=True, stdout=log, stderr=subprocess.STDOUT, env=env)

    def done(self, name):
        return (self.stamps / name).exists()

    def stamp(self, name):
        (self.stamps / name).write_text(time.ctime())

    def generate(self, config, image, bank, out, shards=2, live=True):
        cmd = [self.rc, "--config", config, "--bin", image, "--out", out,
               "--bank", bank, "--shards", str(shards)]
        if live:
            cmd.append("--validate-live-bytes")
        self.run(*cmd)

    def configure(self, d, frontend):
        cmd = ["cmake", "-S", self.fw / "runner", "-B", d, "-G", "Ninja",
               "-DCMAKE_BUILD_TYPE=RelWithDebInfo", "-DNDS_BOOTSTRAP_FIRMWARE=ON",
               f"-DNDS_ENABLE_COMPUTE_RENDERER={'ON' if frontend and self.a.compute else 'OFF'}",
               f"-DNDS_GENERATED_DIR={self.bank_dir}",
               f"-DNDS_RECOMP_UI_ROOT={self.ui}", f"-DNDS_TITLE_BANK_DIR={self.title_dir}",
               f"-DNDS_TITLE_ROM_SHA1={self.rom_sha1}",
               f"-DNDS_SDL_BACKEND={'SDL3' if frontend else 'NONE'}",
               "-DCMAKE_EXE_LINKER_FLAGS=-static-libstdc++ -static-libgcc"]
        if shutil.which("ccache"):  # optional; makes rebuilds after the first one take minutes
            cmd += ["-DCMAKE_C_COMPILER_LAUNCHER=ccache", "-DCMAKE_CXX_COMPILER_LAUNCHER=ccache"]
        if self.a.prefix:
            cmd.append(f"-DCMAKE_PREFIX_PATH={self.a.prefix}")
        self.run(*cmd)

    def build_runner(self, d):
        self.run("cmake", "--build", d, "--target", "nds_runner", "-j", self.a.jobs)

    def capture(self, player, name, vblanks):
        sys.path.insert(0, str(self.fw / "oracle"))
        from _client import DebugClient
        folder = self.work / "captures" / name
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = os.environ.copy()
        env.update(NDS_DEEP_TRACE="0", NDS_HOSTPROF="off")
        cmd = [str(player), str(self.work / "inputs"), "--serve", "--port", str(port),
               "--rom", str(self.rom), "--config", str(self.game_toml),
               "--firmware-path", str(self.work / "inputs" / "firmware.bin"),
               "--no-save", "--firmware-state-path", str(folder / "firmware-state.bin"),
               "--diagnostics-dir", str(folder / "diagnostics")]
        client = None
        with (folder / "runner.log").open("wb") as log:
            p = subprocess.Popen(cmd, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if p.poll() is not None:
                        raise RuntimeError(f"runner exited; see {folder / 'runner.log'}")
                    try:
                        client = DebugClient(port=port, timeout=1800)
                        break
                    except OSError:
                        time.sleep(.1)
                if client is None:
                    raise RuntimeError("runner debug server did not start")
                t0 = time.monotonic()
                res = client.cmd("run_to_event", event="vblank9", count=vblanks, stall=300000)
                elapsed = time.monotonic() - t0
                manifest = folder / "coverage.json"
                client.cmd("coverage_manifest", path=manifest.as_posix())
                fbs = {e: client.framebuffer(e) for e in ("A", "B")}
                report = {"event": res, "seconds": elapsed, "coverage": client.cmd("static_coverage"),
                          "rgb_sha256": hashlib.sha256(b"".join(f[2] for f in fbs.values())).hexdigest()}
                (folder / "report.json").write_text(json.dumps(report, indent=2))
                for e, f in fbs.items():
                    (folder / f"screen{e}.rgb").write_bytes(f[2])
                if not res.get("reached") or res.get("terminal"):
                    raise RuntimeError(f"hardware event not reached: {res}")
                return manifest, report
            finally:
                if client:
                    client.close()
                if p.poll() is None:
                    p.terminate()
                p.wait(timeout=15)

    def promote(self, manifests, gen):
        ingest = self.work / f"coverage-{gen}"
        if ingest.exists():
            shutil.rmtree(ingest)
        self.run(sys.executable, self.fw / "tools/ingest_coverage_manifests.py", *manifests,
                 "--out", ingest, "--images", self.work / "images", "--rom-sha1", self.rom_sha1,
                 "--bank-prefix", "saga2")
        rep = json.loads((ingest / "ingest-report.json").read_text())
        print("ingest:", {k: rep[k] for k in rep if not isinstance(rep[k], (list, dict))}, flush=True)
        if rep["manifests_rejected"] or rep["problems"]:
            raise RuntimeError(f"coverage failed provenance verification: {rep['problems']}")
        for cfg in sorted((ingest / "images").glob("*.toml")):
            bank = tomllib.loads(cfg.read_text())["program"]["id"]
            self.generate(cfg, cfg.with_suffix(".bin"), bank, self.title_dir)

    # -- pipeline ---------------------------------------------------------
    def go(self):
        self.work.mkdir(parents=True, exist_ok=True)
        self.stamps.mkdir(exist_ok=True)
        for d in ("inputs", "banks", "title-banks", "captures"):
            (self.work / d).mkdir(exist_ok=True)
        for src, name in ((self.a.bios9, "biosnds9.rom"), (self.a.bios7, "biosnds7.rom"), (self.a.firmware, "firmware.bin")):
            shutil.copyfile(src, self.work / "inputs" / name)
        # Runner patches (idempotent): trimmed-ROM padding, savestate validator
        # fixes, the L3 / right-click / ` screen-swap hotkey, stacked/single
        # screens, and the single-screen playability pack (notice, window
        # resize, picture-in-picture).
        for patch in ("patch_romsize.py", "patch_savestate.py", "patch_swap.py", "patch_screens.py", "patch_hd.py", "patch_smooth.py", "patch_single_screen.py"):
            self.run(sys.executable, "-I", HERE / patch, self.fw)
        if not self.done("configs"):
            self.run(sys.executable, "-I", HERE / "gen_configs.py", self.rom, self.work)
            self.stamp("configs")
        banks = json.loads((self.work / "banks.json").read_text())
        if not self.done("recompiler"):
            self.run("cmake", "-S", self.fw / "recompiler", "-B", self.work / "recompiler", "-G", "Ninja",
                     "-DCMAKE_BUILD_TYPE=Release")
            self.run("cmake", "--build", self.work / "recompiler", "--target", "nds_recompile", "-j", self.a.jobs)
            self.stamp("recompiler")
        if not self.done("bios-banks"):
            sys.path.insert(0, str(self.fw.parent.parent / "tools"))
            from prepare_dependencies import prepare_freebios
            prepare_freebios(self.fw)
            for cpu in (9, 7):
                self.generate(self.fw / f"bios/biosnds{cpu}.toml", self.work / f"inputs/biosnds{cpu}.rom",
                              f"arm{cpu}_bios", self.bank_dir, 1, False)
                self.generate(self.fw / f"bios/freebios{cpu}.toml",
                              self.fw / f"third_party/freebios/drastic_bios_arm{cpu}.bin",
                              f"freebios_arm{cpu}", self.bank_dir, 1, False)
            self.stamp("bios-banks")
        if not self.done("title-banks"):
            for bank in banks:
                name = bank.replace("saga2_arm9_", "").replace("saga2_", "")
                shards = {"arm9": 20, "ov0": 4, "ov1": 4, "ov2": 4, "ov4": 3}.get(name, 2)
                self.generate(self.work / f"images/{name}.toml", self.work / f"images/{name}.bin", bank,
                              self.title_dir, shards)
            order = [b for b in banks if b != "saga2_arm7"] + ["saga2_arm7"]
            (self.title_dir / "registration-order.txt").write_text("\n".join(order) + "\n")
            self.stamp("title-banks")
        if self.a.stop_after == "banks":
            return
        if not self.a.prefix:
            sys.path.insert(0, str(self.fw.parent.parent / "tools"))
            from bootstrap_sdl import prepare_sdl
            if not self.done("sdl"):
                prepare_sdl(self.work / "sdl-sdk", self.a.jobs)
                self.stamp("sdl")
            self.a.prefix = self.work / "sdl-sdk" / "prefix"
        producer = self.work / "producer" / "nds_runner"
        if not self.done("producer"):
            self.configure(self.work / "producer", frontend=False)
            self.build_runner(self.work / "producer")
            self.stamp("producer")
        if self.a.stop_after == "producer":
            return
        # Every captures/*/coverage.json counts, so gameplay runs (explore.py) can be
        # dropped in as captures/<name>/coverage.json before the promotion rounds.
        manifests = sorted(str(p) for p in (self.work / "captures").glob("*/coverage.json"))
        if not self.done("capture-0"):
            m, rep = self.capture(producer, "boot-0", self.a.vblanks)
            print("boot-0:", json.dumps(rep["coverage"]), flush=True)
            manifests = sorted(set(manifests) | {str(m)})
            self.stamp("capture-0")
        if self.a.stop_after == "capture":
            return
        for gen in range(1, self.a.rounds + 1):
            self.promote(manifests, gen)
            self.configure(self.work / "producer", frontend=False)
            self.build_runner(self.work / "producer")
            m, rep = self.capture(producer, f"boot-{gen}", self.a.vblanks)
            cov = rep["coverage"]
            print(f"boot-{gen}:", json.dumps(cov), flush=True)
            manifests = sorted(set(manifests) | {str(m)})
            if cov.get("tier3_insns9", 1) <= 16 and cov.get("tier3_insns7", 1) <= 1:
                break
        player = self.work / "player"
        self.configure(player, frontend=True)
        self.build_runner(player)
        print("player:", player / "nds_runner", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("rom", "bios9", "bios7", "firmware", "work", "framework", "ui", "game_toml"):
        p.add_argument(f"--{k.replace('_', '-')}", dest=k, type=Path, required=True)
    p.add_argument("--prefix", type=Path)
    p.add_argument("--jobs", type=int, default=6)
    p.add_argument("--vblanks", type=int, default=1800)
    p.add_argument("--rounds", type=int, default=4)
    p.add_argument("--compute", action="store_true", help="build the OpenGL compute 3D renderer into the player")
    p.add_argument("--stop-after", choices=["banks", "producer", "capture"])
    Build(p.parse_args()).go()


if __name__ == "__main__":
    main()
