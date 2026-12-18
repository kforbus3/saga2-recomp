# SaGa 2 Recomp

A build kit for a native Linux version of **SaGa 2: Goddess of Destiny** (Nintendo DS) with its English fan
translation, made by static recompilation with [ndsrecomp](https://github.com/RetroPortingToolKit/ndsrecomp).

The game's ARM9 main program and ITCM, its ARM7 program and all five ARM9 overlays are translated to C ahead of time
and compiled into a native x86-64 player. Code that wasn't seen during the build still runs, through the
framework's bounded interpreter on the game's own bytes. The DS boots for real from your BIOS and firmware and
starts straight into the game.

**No game content is included.** You provide your own ROM, DS BIOS and firmware dumps. The build generates and
compiles the game's code on your machine. The player it produces contains code generated from your ROM: keep it,
and the `build/` folder, to yourself.

## Features

- 60 fps native player with gamepad, keyboard and mouse support.
- Two screen layouts, switchable at any time: both screens stacked, or one screen filling the display.
- HD 3D: the field, battle and character models render at up to 4x (1024x768 per screen). The 2D art and text stay
  pixel-exact, with optional xBR smoothing.
- Savestates on top of the game's own save.

## What you need

### Your files

There are no download links for these. Dump them from hardware you own.

| File | What it must be |
|---|---|
| ROM | The **Japanese** cartridge, untranslated: No-Intro `SaGa 2 - Hihou Densetsu - Goddess of Destiny (Japan).nds`, game code `CSGJ`, 134,217,728 bytes, CRC32 `F47920FB`, SHA-1 `ab732fb3aedeb11cd932842106fc9d17784d6cf8`. A trimmed copy of that dump is fine (setup puts the padding back), and so is a `.zip` holding it. An already-translated ROM is refused. |
| ARM9 BIOS | 4 KiB (`biosnds9.rom` / `bios9.bin`) |
| ARM7 BIOS | 16 KiB (`biosnds7.rom` / `bios7.bin`) |
| Firmware | 256 KiB DS firmware (`firmware.bin`) |

### The English patch: applied for you

Crimson Nocturnal's fan translation, **SaGa 2: Hihou Densetsu - Goddess of Destiny English patch v2.12** (the April
2021 revision). `setup.sh` applies it to your Japanese dump itself; you never patch anything by hand.

The one thing it cannot do is download it: the translation lives on romhacking.net, which refuses downloads by
scripts. So download it once, in a browser, from its page there,
<https://www.romhacking.net/translations/1610/>, and leave it in your Downloads folder (or put it in the folder
you run `setup.sh` from). `setup.sh` finds it there on its own, by its exact size, so a copy your browser renamed
(`... (1).7z`) is found too. `--patch FILE` points at it anywhere else.

| File | Size | Notes |
|---|---|---|
| `SaGa 2 - Hihou Densetsu - Goddess of Destiny - English Translation.7z` | 23,544,826 bytes | The download, as it is. |
| `SaGa 2 - Hihou Densetsu - Goddess of Destiny (v2.12) (English) (Japan).xdelta` | 30,092,260 bytes | The patch inside it, SHA-1 `ab431198af854df0622210358119d07d1c4e1dfa`. Found and accepted as well. |

`setup.sh` opens the archive with bsdtar or 7-Zip and applies the patch with `xdelta3`; `tools/apply_english.py`
does the work. It checks the Japanese ROM first and the result after. Only the English ROM this port is built and
tested on is accepted: 125,207,004 bytes (the patch trims it), SHA-1 `41bf7f7d912e686d9219117f21184e58a1569040`.
The English ROM is written to `build/saga2-english.nds`; your Japanese dump is never changed.

The game has a copy-protection check that the translation leaves in place. It reads the start of the cartridge and
expects what a real cartridge answers there (a mirror of the data at 0x8000). The player answers card reads the way a
real cartridge does, so the check passes and the ROM needs no anti-piracy fix. Give `--rom` the Japanese dump: an
already-English ROM is refused, including one with such a fix applied.

### Requirements

- Linux on x86-64, about 10 GB of free disk space, and a network connection during setup (the framework source,
  SDL 3 and FreeBIOS are downloaded).
- Python 3.11+, Git, CMake 3.20+, Ninja, a C/C++ compiler (GCC or Clang), pkg-config, xdelta3, and bsdtar or 7-Zip
  (to open the patch's `.7z`). ccache is optional but makes every rebuild after the first take minutes instead of hours.
- The development headers SDL 3 needs for your display and sound. On Debian or Ubuntu, this set is known to work:

  ```sh
  sudo apt install build-essential git cmake ninja-build pkg-config ccache python3 xdelta3 libarchive-tools \
      libasound2-dev libpulse-dev libpipewire-0.3-dev libx11-dev libxext-dev libxrandr-dev \
      libxcursor-dev libxfixes-dev libxi-dev libxss-dev libxtst-dev libxkbcommon-dev \
      libwayland-dev wayland-protocols libdecor-0-dev libegl-dev libgl-dev libgles-dev \
      libdrm-dev libgbm-dev libudev-dev libdbus-1-dev libibus-1.0-dev
  ```

- For the HD 3D: a GPU with OpenGL 4.3. Without it the player falls back to the software renderer at native
  resolution by itself.

## Build

```sh
git clone https://github.com/kforbus3/saga2-recomp.git
cd saga2-recomp
./setup.sh --rom "SaGa 2 - Hihou Densetsu - Goddess of Destiny (Japan).nds" \
    --bios9 /path/to/bios9.bin --bios7 /path/to/bios7.bin --firmware /path/to/firmware.bin
```

`setup.sh` checks your files and tools, then:

1. Finds the English patch and makes the English ROM from your Japanese dump (see
   [The English patch](#the-english-patch-applied-for-you)).
2. Downloads the framework source (ndsrecomp and recomp-ui, as carried by the
   [SMTDSDSRecomp](https://github.com/NJH-1001/SMTDSDSRecomp) kit at a pinned commit) into `build/kit`.
3. Applies this port's runner patches (see [Patches](#patches)).
4. Reads the code images out of your ROM (`tools/gen_configs.py`) and generates C for them with the recompiler.
5. Builds SDL 3 and a headless copy of the runner, boots the game in it, and compiles the code the game copies into
   memory at run time too (up to four rounds).
6. Builds the player: `build/work/player/nds_runner`.

The first build compiles roughly 750 MB of generated C. On an older 4-core machine that takes 3-4 hours. Use
`--jobs N` to set the parallel jobs (default: all cores) and `--dir DIR` to build somewhere other than `build/`.
Everything after `--` goes to `tools/saga2_build.py`. If the build stops, run the same command again: it resumes from
the last finished stage.

## Play

```sh
./run.sh
```

The game starts in fullscreen. Your save, settings and savestates live in `build/state/`. Extra arguments go to the
runner; `build/work/player/nds_runner --help` lists them.

### Controls

| DS | Gamepad | Keyboard |
|---|---|---|
| D-pad | D-pad or left stick | W A S D |
| A / B / X / Y | Right / bottom / top / left face button | L / K / I / J |
| L / R | Shoulder buttons | Q / E |
| Start / Select | Start / Select | Enter / Right Shift |
| Touch screen | Hold LT, move the virtual stylus with the right stick, tap with A | Mouse on the lower screen |

The face buttons are positional, as in most DS emulators: DS A is the right-hand button.

| Action | Gamepad | Keyboard / mouse |
|---|---|---|
| Settings menu (layout, 3D resolution, texture upscale, 2D smoothing, scaling, filters, quit) | Guide / PS button | Esc |
| Stacked view <-> one screen | R3 (right stick click) | `\` or middle mouse button |
| Swap the screens (stacked) or show the other screen (one screen) | L3 (left stick click) | `` ` `` or right mouse button |
| Save state to slot 1-12 | | Shift+F1 ... Shift+F12 |
| Load state from slot 1-12 | | F1 ... F12 |

### Screens

- **Stacked:** the main screen on top, the touch screen below, scaled to the display's height.
- **One screen:** a single DS screen fills the display. L3 flips between the main and the touch screen.
- After a toggle or flip, a label shows for about three seconds saying which screen is live (MAIN SCREEN, TOUCH
  SCREEN or BOTH SCREENS).
- In windowed mode the window is resized and re-centred when the layout changes, instead of leaving wide empty
  margins.
- **Picture-in-picture** (settings menu > Display, off by default): in the one-screen view, the hidden screen shows as
  a small inset in the bottom-right corner. It is view only.
- The layout choice is remembered. Every launch starts on the main screen.

### Upscaling (settings menu > Display)

| Option | What it does |
|---|---|
| 3D resolution | 1 = native DS; 2-4 render the 3D scenes at 2x-4x, up to 1024x768 per screen. Default 4x, applies at once. |
| 3D texture upscale | Off / 2x / 4x xBR smoothing of the 3D models' textures. Off by default; applies the next time the game starts. |
| 2D smoothing | Off / On, off by default, applies at once. xBR edge smoothing of text, menus, the pre-drawn backgrounds and the touch screen. On the top screen it only touches pixels where a 2D layer is in front, so the HD 3D stays as it is. |

`run.sh` turns the framework's performance governor off. The game's boot always runs slowly for about four seconds,
and the governor answers that by dropping to native resolution for the whole session. If your machine can't hold
60 fps at the 3D resolution you chose, lower the 3D resolution in the menu.

### Saves and savestates

- The game's own save is `build/state/saga2.sav` (64 KiB EEPROM), written to disk after every in-game save.
- Savestates go to `build/state/savestates/`. They only load in the exact build that made them: after a rebuild, use
  the in-game save. The in-game save is not affected by rebuilds.

### More native code (optional)

Each session writes coverage manifests to `build/state/diagnostics/` listing code that ran in the interpreter. To
compile that code natively too, copy each manifest to `build/work/captures/<any-name>/coverage.json` and run
`setup.sh` again with the same arguments: the promotion rounds check the manifests against your ROM, generate code
for what they cover, and rebuild the player. `tools/explore.py` can drive the headless runner with a key script to
produce such manifests without playing.

## Patches

`tools/saga2_build.py` applies these to the downloaded framework before every build. They are idempotent.

| Patch | What it fixes or adds |
|---|---|
| `patch_romsize.py` | Pads a trimmed ROM to a power of two, as melonDS does. The English patch ships a trimmed image; the card read masks addresses with (size - 1), so the soft reset reloaded the ARM7 program from the wrong offset and the game crashed about two seconds in. |
| `patch_savestate.py` | Three savestate validator fixes (a power-management index byte with its read flag set; a stopped sound capture and a stopped sound channel keeping a stale offset after the game cleared their length). Without them no savestate could be made. |
| `patch_swap.py` | The L3 / right-click / `` ` `` screen swap, without re-creating the window (no fullscreen flicker). |
| `patch_screens.py` | The one-screen layout and the R3 / middle-click / `\` toggle. |
| `patch_hd.py` | HD 3D in the stacked and one-screen layouts. The framework's OpenGL presenter renders the top screen offscreen at 256N x 192N; the result is read back and drawn by the normal SDL presenter. Upstream shows HD only in its "Separate windows" layout. Adds the 3D resolution and texture upscale options. |
| `patch_smooth.py` | The "2D smoothing" option: xBR-lv2 as a fragment function in the presenter shader over the native composite, used where 2D wins the pixel; the touch screen gets the same pass. |
| `patch_single_screen.py` | The screen label after a toggle, the windowed-mode refit, and picture-in-picture. |

## Repository layout

| Path | Contents |
|---|---|
| `setup.sh` | Checks your files, makes the English ROM, fetches the framework, runs the build |
| `run.sh` | Starts the player |
| `game.toml` | Title configuration (ROM identity, automatic boot, 64 KiB EEPROM save, stacked layout) |
| `settings.ini.display.default` | Display settings for the first launch |
| `tools/apply_english.py` | Checks the Japanese ROM, takes the patch out of the `.7z`, applies it with xdelta3, checks the result |
| `tools/saga2_build.py` | The resumable build pipeline |
| `tools/gen_configs.py` | Finds the code images and entry points in your ROM for the recompiler |
| `tools/patch_*.py` | The runner patches |
| `tools/explore.py` | Optional headless driver for coverage runs |

## License

This project's own code is under the [MIT License](LICENSE), except `tools/patch_hd.py` and `tools/patch_smooth.py`,
which change GPL-3.0-or-later renderer files and are [GPL-3.0-or-later](LICENSE-GPL). The framework that `setup.sh`
downloads keeps its own licenses; note that the ndsrecomp recompiler is licensed for noncommercial use only. See
[NOTICE.md](NOTICE.md).

SaGa 2: Goddess of Destiny is © Square Enix. This project is not affiliated with Square Enix, Nintendo or the
translators, and contains no part of the game.
