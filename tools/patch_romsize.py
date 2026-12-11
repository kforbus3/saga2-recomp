#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pad a trimmed cartridge image to a power of two (0xFF), like melonDS.

The card's B7 read masks the address with (rom size - 1), which is only a
mask when the size is a power of two. SaGa 2's English patch ships trimmed
(125,207,004 bytes), so e.g. the ARM7 binary at 0x12B600 was read from
0x128000 when OS_ResetSystem reloaded it -> garbage at 0x02380000.
The chip ID then reports the padded (real 128 MiB chip) size, as melonDS does.
"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "runner/src/io.cpp"
s = p.read_bytes().decode()
CRLF = "\r\n" in s
s = s.replace("\r\n", "\n")
if "saga2: pad" in s:
    print("already patched"); sys.exit(0)
old = "    g_card_rom.assign(rom, rom + rom_size);\n"
new = (old +
       "    {   // saga2: pad a trimmed image to a power of two (0xFF), like melonDS\n"
       "        size_t padded = 0x200u;\n"
       "        while (padded < g_card_rom.size()) padded <<= 1u;\n"
       "        g_card_rom.resize(padded, 0xFFu);\n"
       "    }\n")
assert s.count(old) == 1, "anchor 1"
s = s.replace(old, new)
old2 = "    const uint32_t megabytes = std::max(1u, rom_size >> 20u);\n"
assert s.count(old2) == 1, "anchor 2"
s = s.replace(old2, "    const uint32_t megabytes = std::max(1u, static_cast<uint32_t>(g_card_rom.size() >> 20u));\n")
p.write_bytes((s.replace("\n", "\r\n") if CRLF else s).encode())
print("patched", p)
