#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Savestate fixes (1) io.cpp: the IO-core validator rejected pm_index >= 8, but pm_write()
stores the whole power-management index byte (bit 7 = read flag) and only
ever uses (index & 7). Any state captured after a PM register read (which the
ARM7 does routinely) was refused with "savestate IO core scalar is invalid"."""
import sys
from pathlib import Path
#     (2)+(3) below are applied first; the io.cpp fix exits early when already done.
# (2) spu.cpp: a STOPPED sound capture may keep its old write offset after the
# game shrinks SNDCAPLEN (SaGa 2 reverb: cnt=0 len=4 write_offset=0x560); the
# validator demanded write_offset < length even then -> "SPU capture state is
# invalid". Only a running capture (cnt bit 7) needs the bound.
q = Path(sys.argv[1]) / "runner/src/spu.cpp"
t = q.read_bytes().decode()
if "saga2: stopped capture" not in t:
    nl = "\r\n" if "\r\n" in t else "\n"
    t = t.replace("\r\n", "\n")
    old = ("            (capture.length == 0u ? capture.write_offset != 0u\n"
           "                                  : capture.write_offset >= capture.length))\n")
    assert t.count(old) == 1, "spu anchor"
    t = t.replace(old, "            ((capture.cnt & 0x80u) &&  // saga2: stopped capture keeps a stale offset\n"
                       "             (capture.length == 0u ? capture.write_offset != 0u\n"
                       "                                   : capture.write_offset >= capture.length)))\n")
    q.write_bytes(t.replace("\n", nl).encode())
    print("patched", q)
# (3) spu.cpp: same for a STOPPED sound channel: after key-off the game clears
# SOUNDxPNT/LEN (SaGa 2 BGM at the attract screen: cnt=0 loop=0 len=0
# source_offset=0x570) and the validator demanded source_offset <= loop+length
# -> "SPU channel state is invalid", so no savestate could be made.
# start() zeroes source_offset, so only a running (bit 31) or keyed-on channel
# needs the bound.
t = q.read_bytes().decode()
if "saga2: stopped channel" not in t:
    nl = "\r\n" if "\r\n" in t else "\n"
    t = t.replace("\r\n", "\n")
    old = "            channel.source_offset > channel.loop + channel.length)\n"
    assert t.count(old) == 1, "spu channel anchor"
    t = t.replace(old, "            (((channel.cnt & 0x80000000u) || channel.key_on) &&  // saga2: stopped channel\n"
                       "             channel.source_offset > channel.loop + channel.length))\n")
    q.write_bytes(t.replace("\n", nl).encode())
    print("patched", q, "(channel)")
p = Path(sys.argv[1]) / "runner/src/io.cpp"
s = p.read_bytes().decode()
CRLF = "\r\n" in s
s = s.replace("\r\n", "\n")
if "saga2: pm_index" in s:
    print("already patched"); sys.exit(0)
old = "        (in.powercontrol7 & ~0x0003u) != 0u || in.pm_index >= 8u)\n"
assert s.count(old) == 1, "anchor"
s = s.replace(old, "        (in.powercontrol7 & ~0x0003u) != 0u)  // saga2: pm_index is a raw byte (bit7 = read)\n")
p.write_bytes((s.replace("\n", "\r\n") if CRLF else s).encode())
print("patched", p)
