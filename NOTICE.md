# Notices

This repository holds only build scripts, runner patches, configuration and documentation. It contains no ROM, BIOS,
firmware, generated game code, save, screenshot or other data from the game.

## Downloaded by setup.sh, not included here

- **SMTDSDSRecomp** (<https://github.com/NJH-1001/SMTDSDSRecomp>, commit `f2671e5`), MIT License. A ROM-free build
  kit; this port uses its tools (`bootstrap_sdl.py`, `prepare_dependencies.py`) and the framework snapshot it carries.
  `tools/saga2_build.py` is adapted from its installer.
- **ndsrecomp** by Matthew Stanley (RetroPortingToolKit), as snapshotted in that kit under `deps/ndsrecomp`. Its own
  `LICENSE` file sets the terms: the recompiler and tools are licensed for noncommercial use; the runner and oracle
  trees are MIT (`LICENSE-MIT`); the melonDS-derived compute renderer in `runner/src/melonds_compute` is
  GPL-3.0-or-later (`LICENSE-GPL`). Third-party components are listed in its `THIRD_PARTY_ATTRIBUTION.md`.
- **recomp-ui** by Matthew Stanley, as snapshotted in the kit under `deps/recomp-ui`, MIT License.
- **SDL 3** and the FreeBIOS files (used for the framework's fallback BIOS banks), fetched and built locally by the
  kit's tools under their own licenses.

## Code in the patches

- `tools/patch_hd.py` and `tools/patch_smooth.py` add code to GPL-3.0-or-later files of the melonDS compute renderer
  and are therefore GPL-3.0-or-later themselves.
- `tools/patch_smooth.py` contains the xBR-lv2 rule set by Hyllian (MIT), in the form already adapted in the
  framework's `melonds_compute/TextureUpscale.cpp`.
- The other patches change MIT-licensed runner files and are MIT.

## The game

SaGa 2: Goddess of Destiny is © Square Enix. The English translation is a fan project by its own authors. This
project is not affiliated with or endorsed by Square Enix, Nintendo, or the translators.
