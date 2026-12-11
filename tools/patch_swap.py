#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Screen-swap hotkey for the ndsrecomp SDL frontend (SaGa 2 port).

One button flips which DS screen is drawn on top. Pad L3, right mouse click or the `
(grave) key. Combined layouts only; the window is NOT recreated (stacked and
side-by-side swaps keep the canvas size), so fullscreen never flickers.
Not saved: every launch starts with the main screen on top.
"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "runner/src/frontend.cpp"
s = p.read_bytes().decode()
CRLF = "\r\n" in s
if CRLF:
    s = s.replace("\r\n", "\n")
if "screen_swap_requested" in s:
    print("already patched")
    sys.exit(0)


def sub(old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f"anchor found {n}x (want {count}): {old[:70]!r}")
    s = s.replace(old, new)


sub("    NdsFrontendOptions applied_display_options=options;\n",
    "    NdsFrontendOptions applied_display_options=options;\n"
    "    bool screen_swap_requested=false;  // saga2: L3 / right click / ` key\n")

sub("            if (event.type == SDL_KEYDOWN && !event.key.repeat) {\n"
    "                const SDL_Scancode scancode = sdl_event_scancode(event);\n",
    "            if (event.type == SDL_KEYDOWN && !event.key.repeat) {\n"
    "                const SDL_Scancode scancode = sdl_event_scancode(event);\n"
    "                if (scancode == SDL_SCANCODE_GRAVE) {\n"
    "                    screen_swap_requested = true;\n"
    "                    continue;\n"
    "                }\n")

sub("            if (event.type == SDL_CONTROLLERBUTTONDOWN) {\n"
    "                const auto button = static_cast<SDL_GameControllerButton>(\n"
    "                    sdl_controller_button(event));\n"
    "                if (process_virtual_stylus_pad(MphPadInputKind::Button,\n"
    "                                               button, true)) {\n",
    "            if (event.type == SDL_CONTROLLERBUTTONDOWN) {\n"
    "                const auto button = static_cast<SDL_GameControllerButton>(\n"
    "                    sdl_controller_button(event));\n"
    "                if (button == SDL_CONTROLLER_BUTTON_LEFTSTICK) {\n"
    "                    screen_swap_requested = true;\n"
    "                } else if (process_virtual_stylus_pad(MphPadInputKind::Button,\n"
    "                                               button, true)) {\n")

sub("            const bool primary_left_down =\n",
    "            if (event.type == SDL_MOUSEBUTTONDOWN &&\n"
    "                event.button.button == SDL_BUTTON_RIGHT &&\n"
    "                is_presentation_window(event.button.windowID)) {\n"
    "                screen_swap_requested = true;\n"
    "                continue;\n"
    "            }\n"
    "            const bool primary_left_down =\n")

sub("        if(runtime_menu_state.rebuild_display) {\n",
    "        if(screen_swap_requested) {\n"
    "            screen_swap_requested=false;\n"
    "            if(!presentation.separate &&\n"
    "               (options.screen_layout==NdsScreenLayout::Stacked ||\n"
    "                options.screen_layout==NdsScreenLayout::SideBySide)) {\n"
    "                options.display_style.swap=!options.display_style.swap;\n"
    "                presentation.style.swap=options.display_style.swap;\n"
    "                presentation.geometry=nds_display_geometry(options.screen_layout,presentation.style,\n"
    "                    presentation.screen_widths[0],presentation.screen_widths[1]);\n"
    "                const auto& top=presentation.geometry.screens[0];\n"
    "                const auto& bottom=presentation.geometry.screens[1];\n"
    "                top_content_left=top.x;\n"
    "                bottom_content_left=bottom.x+(bottom.w-kScreenWidth)/2;\n"
    "                stacked_top_screen={top.x,top.y,top.w,top.h};\n"
    "                stacked_bottom_touch={bottom_content_left,bottom.y,kScreenWidth,bottom.h};\n"
    "                applied_display_options.display_style.swap=options.display_style.swap;\n"
    "                if(mouse_down) { mouse_down=false; nds_set_touch(0,0,false); }\n"
    "                std::fprintf(stderr,\"[sdl] screens swapped: %s on top\\n\",\n"
    "                    options.display_style.swap ? \"touch screen\" : \"main screen\");\n"
    "            }\n"
    "        }\n"
    "        if(runtime_menu_state.rebuild_display) {\n")

p.write_bytes((s.replace("\n", "\r\n") if CRLF else s).encode())
print("patched", p)
