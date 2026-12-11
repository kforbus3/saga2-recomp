#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate ndsrecomp bank configs + images for SaGa 2 (CSGJ, English patch).

Outputs into <out>/images: arm9.bin/.toml, arm7.bin/.toml, ov9_N.bin/.toml.
Entry seeds:
  * ROM header entries
  * overlay static-initializer tables (sinit)
  * literal-pool words that point into a code range AND land on a plausible
    function prologue (Thumb PUSH {...,lr} / ARM STMFD sp!,{...,lr}).
    Nothing branches to a stored pointer, so the CFG walk alone misses
    callback tables / vtables. A prologue at an exact pointed-to address is
    a very strong function signal; anything else is left to runtime
    coverage promotion.
Extra seeds already observed at runtime can be merged with --observed.
"""
import argparse, hashlib, json, struct
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("rom", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("--observed", type=Path, help="json {bank:[[addr,mode],...]}")
args = ap.parse_args()
rom = args.rom.read_bytes()
img_dir = args.out / "images"
img_dir.mkdir(parents=True, exist_ok=True)

h = rom[:0x200]
a9_off, a9_entry, a9_load, a9_size = struct.unpack_from("<4I", h, 0x20)
a7_off, a7_entry, a7_load, a7_size = struct.unpack_from("<4I", h, 0x30)
fat_off, fat_sz = struct.unpack_from("<II", h, 0x48)
ov9_off, ov9_sz = struct.unpack_from("<II", h, 0x50)
fat = [struct.unpack_from("<II", rom, fat_off + 8 * k) for k in range(fat_sz // 8)]

arm9 = rom[a9_off:a9_off + a9_size]
arm7 = rom[a7_off:a7_off + a7_size]

# ARM9 autoload (module params via the nitro footer)
mp = struct.unpack_from("<I", rom, a9_off + a9_size + 4)[0]
al_s, al_e, al_src = struct.unpack_from("<3I", arm9, mp)
arm9_copies = []
src = al_src
for q in range(al_s, al_e, 12):
    d, sz, bsz = struct.unpack_from("<3I", arm9, q - a9_load)
    arm9_copies.append((d, src, sz))
    src += sz

# ARM7 module table (last 0x18 bytes of the image, two records; source
# begins at the crt0 literal 0x0238021C — see notes)
arm7_copies = []
tab = a7_load + a7_size - 0x18
src = 0x0238021C
for q in range(tab, tab + 0x18, 12):
    d, sz, bsz = struct.unpack_from("<3I", arm7, q - a7_load)
    arm7_copies.append((d, src, sz))
    src += sz
assert src == tab, hex(src)

overlays = []
for k in range(ov9_sz // 32):
    ov_id, ram, rsz, bss, si_s, si_e, fid, flags = struct.unpack_from("<8I", rom, ov9_off + 32 * k)
    s, e = fat[fid]
    assert flags >> 24 == 0, "compressed overlay not handled"
    overlays.append(dict(id=ov_id, ram=ram, size=rsz, bss=bss, sinit=(si_s, si_e), data=rom[s:s + rsz]))


def is_thumb_prologue(data, off):
    if off + 2 > len(data):
        return False
    hw = struct.unpack_from("<H", data, off)[0]
    if (hw & 0xFF00) == 0xB500:          # push {..., lr}
        return True
    # sub sp / push without lr followed by push lr are rare; keep strict
    return False


def is_arm_prologue(data, off):
    if off + 4 > len(data) or off % 4:
        return False
    w = struct.unpack_from("<I", data, off)[0]
    if (w & 0xFFFF4000) == 0xE92D4000:   # stmfd sp!, {..., lr}
        return True
    return False


class Space:
    """A code region: runtime address range -> bytes."""
    def __init__(self, base, data):
        self.base, self.data = base, data

    def contains(self, a):
        return self.base <= a < self.base + len(self.data)


def pointer_seeds(scan_data, spaces):
    seeds = set()
    for off in range(0, len(scan_data) - 3, 4):
        v = struct.unpack_from("<I", scan_data, off)[0]
        for sp in spaces:
            if not sp.contains(v & ~1):
                continue
            o = (v & ~1) - sp.base
            if v & 1:
                if is_thumb_prologue(sp.data, o):
                    seeds.add((v & ~1, "thumb"))
            elif is_arm_prologue(sp.data, o):
                seeds.add((v, "arm"))
    return seeds


observed = json.loads(args.observed.read_text()) if args.observed else {}

main9 = Space(a9_load, arm9)
itcm = [Space(d, arm9[s - a9_load:s - a9_load + sz]) for d, s, sz in arm9_copies if d < 0x02000000]


def write(name, cpu, isa, load, data, entry, seeds, copies=(), note=""):
    (img_dir / f"{name}.bin").write_bytes(data)
    bank = f"saga2_{name}" if not name.startswith("ov") else f"saga2_arm9_{name}"
    lines = ["[program]", f'name = "SaGa2 {name}"', f'id = "{bank}"', f'cpu = "{cpu}"',
             f'isa = "{isa}"', f"load_address = 0x{load:08X}", f"size = 0x{len(data):08X}",
             f"entry_pc = 0x{entry:08X}", "", "[identity]",
             f'sha1 = "{hashlib.sha1(data).hexdigest()}"', ""]
    for d, s, sz in copies:
        lines += ["[[code_copy]]", f"runtime_start = 0x{d:08X}", f"source_start = 0x{s:08X}",
                  f"size = 0x{sz:08X}", f'name = "crt0 autoload 0x{d:08X}"', ""]
    allseeds = set(seeds) | {tuple(x) for x in observed.get(bank, [])}
    for a, m in sorted(allseeds):
        lines += ["[[entry_point]]", f"addr = 0x{a:08X}", f'mode = "{m}"', 'kind = "static_seed"', ""]
    (img_dir / f"{name}.toml").write_text("\n".join(lines))
    print(f"{name}: {len(data):#x} bytes, {len(allseeds)} seeds, bank {bank}")
    return bank


banks = []
# ARM9 main: seeds from pointers anywhere in main+ITCM data that hit main/ITCM code
s9 = pointer_seeds(arm9, [main9] + itcm) | {(a9_entry, "arm")}
banks.append(write("arm9", "arm9", "armv5te", a9_load, arm9, a9_entry, s9, arm9_copies))

main7 = Space(a7_load, arm7)
s7 = {(a7_entry, "arm")}
banks.append(write("arm7", "arm7", "armv4t", a7_load, arm7, a7_entry, s7, arm7_copies))

for ov in overlays:
    sp = Space(ov["ram"], ov["data"])
    seeds = pointer_seeds(ov["data"], [sp]) | pointer_seeds(arm9, [sp])
    si_s, si_e = ov["sinit"]
    for p in range(si_s, si_e, 4):
        v = struct.unpack_from("<I", ov["data"], p - ov["ram"])[0]
        if v:
            seeds.add((v & ~1, "thumb" if v & 1 else "arm"))
    entry = min(a for a, _ in seeds) if seeds else ov["ram"]
    banks.append(write(f"ov{ov['id']}", "arm9", "armv5te", ov["ram"], ov["data"], entry, seeds))

(args.out / "banks.json").write_text(json.dumps(banks, indent=1))
