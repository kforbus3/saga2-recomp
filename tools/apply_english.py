#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the English ROM this port is built from: your Japanese SaGa 2 dump plus
Crimson Nocturnal's English translation patch (xdelta).

  apply_english.py --rom JAPANESE.nds|.zip --patch TRANSLATION.7z|.zip|.xdelta --out ENGLISH.nds

The Japanese ROM must be the No-Intro dump "SaGa 2 - Hihou Densetsu - Goddess of
Destiny (Japan)" (game code CSGJ). A trimmed copy works too: the 0xFF padding is
put back and the full image is checked. The patch archive is the .7z you download
from the translation's page (a .zip or the bare .xdelta also work); every xdelta
file in it is tried, and only a result with the SHA-1 this port is built and
tested on is accepted. Needs xdelta3, and bsdtar or 7-Zip to open a .7z.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

JP_SIZE = 134217728                                       # 128 MiB, untrimmed
JP_SHA1 = "ab732fb3aedeb11cd932842106fc9d17784d6cf8"      # No-Intro, CRC32 F47920FB
EN_SHA1 = "41bf7f7d912e686d9219117f21184e58a1569040"      # English v2.12 output (trimmed, 125,207,004 bytes)
ENGLISH = {EN_SHA1,
           "b13750effc86369649b8aa999bba59ddaa56b758"}    # v2.12 with the copy-protection check skipped
PATCH_SUFFIXES = (".xdelta", ".xd3", ".vcdiff", ".delta")
VCDIFF_MAGIC = b"\xd6\xc3\xc4"


def fail(msg):
    sys.exit(f"setup: {msg}")


def read_rom(path, tmp):
    """The ROM bytes, from an .nds or a .zip holding one."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".nds")]
            if len(names) != 1:
                fail(f"{path}: expected one .nds inside the zip, found {len(names)}")
            return z.read(names[0])
    with open(path, "rb") as f:
        return f.read()


def archive_tool(path):
    """(list, extract) for a .7z or other non-zip archive: bsdtar, else 7-Zip."""
    tar = shutil.which("bsdtar")
    if tar:
        esc = lambda n: "".join("\\" + c if c in "[]*?\\" else c for c in n)
        return (lambda: subprocess.run([tar, "-tf", path], capture_output=True, text=True, check=True).stdout.splitlines(),
                lambda name, out: subprocess.run([tar, "-xOf", path, esc(name)], stdout=out, check=True))
    for z in ("7zz", "7z", "7za"):
        z = shutil.which(z)
        if z:
            def names(z=z):
                text = subprocess.run([z, "l", "-slt", "-ba", path], capture_output=True, text=True, check=True).stdout
                return [line[7:] for line in text.splitlines() if line.startswith("Path = ")]
            return (names, lambda name, out, z=z: subprocess.run([z, "e", "-so", "-spd", path, name],
                                                                   stdout=out, stderr=subprocess.DEVNULL, check=True))
    fail(f"{path} is a .7z archive; install bsdtar (Debian/Ubuntu: sudo apt install libarchive-tools) "
         "or 7-Zip (sudo apt install 7zip), or extract the .xdelta from it and give that to --patch")


def patches(path, tmp):
    """Candidate xdelta files: the file itself, or every patch inside a .7z or .zip."""
    with open(path, "rb") as f:
        if f.read(3) == VCDIFF_MAGIC:
            return [path]
    found = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for i, name in enumerate(z.namelist()):
                if name.lower().endswith(PATCH_SUFFIXES) and not name.endswith("/"):
                    dest = os.path.join(tmp, f"patch{i}{os.path.splitext(name)[1]}")
                    with z.open(name) as src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    found.append((dest, name))
    else:
        names, extract = archive_tool(path)
        try:
            for i, name in enumerate(names()):
                if name.lower().endswith(PATCH_SUFFIXES):
                    dest = os.path.join(tmp, f"patch{i}{os.path.splitext(name)[1]}")
                    with open(dest, "wb") as out:
                        extract(name, out)
                    found.append((dest, name))
        except subprocess.CalledProcessError:
            fail(f"{path}: could not read the archive (is it the .7z from the translation's page?)")
    if not found:
        fail(f"{path}: no xdelta patch inside (looked for {', '.join(PATCH_SUFFIXES)})")
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rom", required=True)
    ap.add_argument("--patch", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if not shutil.which("xdelta3"):
        fail("xdelta3 is not installed (Debian/Ubuntu: sudo apt install xdelta3)")

    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(a.out))) as tmp:
        rom = read_rom(a.rom, tmp)
        if hashlib.sha1(rom).hexdigest() in ENGLISH:
            fail(f"{a.rom} is already the English ROM. Give the original Japanese dump; "
                 "setup.sh applies the translation itself (README.md, What you need).")
        if rom[0x0C:0x10] != b"CSGJ":
            fail(f"{a.rom} is not SaGa 2 (Japan): game code {rom[0x0C:0x10]!r}, expected b'CSGJ'")
        if len(rom) < JP_SIZE:                            # a trimmed dump: put the padding back
            rom += b"\xff" * (JP_SIZE - len(rom))
        digest = hashlib.sha1(rom).hexdigest()
        if digest != JP_SHA1:
            fail(f"{a.rom} is not the No-Intro dump this build needs (SHA-1 {digest}, "
                 f"expected {JP_SHA1}; README.md, What you need)")
        source = os.path.join(tmp, "japanese.nds")
        with open(source, "wb") as f:
            f.write(rom)

        tried = []
        for item in patches(a.patch, tmp):
            patch, label = item if isinstance(item, tuple) else (item, os.path.basename(item))
            out = os.path.join(tmp, "english.nds")
            r = subprocess.run(["xdelta3", "-d", "-f", "-s", source, patch, out],
                               capture_output=True, text=True)
            if r.returncode != 0:
                tried.append(f"{label}: xdelta3 failed ({r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode})")
                continue
            with open(out, "rb") as f:
                result = hashlib.sha1(f.read()).hexdigest()
            if result != EN_SHA1:
                tried.append(f"{label}: result SHA-1 {result}")
                continue
            os.replace(out, a.out)
            print(f"setup: English ROM made with {label} (SHA-1 {EN_SHA1})")
            return
        fail("no patch in " + a.patch + f" gives the English ROM this port needs (SHA-1 {EN_SHA1}):\n  "
             + "\n  ".join(tried))


if __name__ == "__main__":
    main()
