#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Single-screen fullscreen mode for the ndsrecomp SDL frontend (SaGa 2 port).

Applied AFTER patch_swap.py. Two ways to play: either both screens stacked,
or ONE screen filling the TV with a button to flip between the main and the
touch screen.

  R3 (right stick click), middle mouse button or the \\ key:
      stacked/side-by-side  <->  single screen (the screen that was on top)
  L3 / right click / ` (patch_swap.py), now also in single-screen mode:
      stacked: swap the two screens; single screen: show the other screen

Both act in place (no window re-creation, so fullscreen never flickers).
The layout choice is saved to settings.ini.display (run.sh starts every launch
on the main screen: display.swap=0, and "Bottom only" goes back to "Top only").
"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "runner/src/frontend.cpp"
s = p.read_bytes().decode()
CRLF = "\r\n" in s
if CRLF:
    s = s.replace("\r\n", "\n")
if "layout_toggle_requested" in s:
    print("already patched")
    sys.exit(0)
if "screen_swap_requested" not in s:
    raise SystemExit("apply patch_swap.py first")


def sub(old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f"anchor found {n}x (want {count}): {old[:70]!r}")
    s = s.replace(old, new)


sub("    bool screen_swap_requested=false;  // saga2: L3 / right click / ` key\n",
    "    bool screen_swap_requested=false;  // saga2: L3 / right click / ` key\n"
    "    bool layout_toggle_requested=false;  // saga2: R3 / middle click / \\ key\n"
    "    NdsScreenLayout saga2_combined_layout=\n"
    "        (options.screen_layout==NdsScreenLayout::SideBySide) ? NdsScreenLayout::SideBySide\n"
    "                                                             : NdsScreenLayout::Stacked;\n")

# keyboard
sub("                if (scancode == SDL_SCANCODE_GRAVE) {\n"
    "                    screen_swap_requested = true;\n"
    "                    continue;\n"
    "                }\n",
    "                if (scancode == SDL_SCANCODE_GRAVE) {\n"
    "                    screen_swap_requested = true;\n"
    "                    continue;\n"
    "                }\n"
    "                if (scancode == SDL_SCANCODE_BACKSLASH) {\n"
    "                    layout_toggle_requested = true;\n"
    "                    continue;\n"
    "                }\n")

# pad
sub("                if (button == SDL_CONTROLLER_BUTTON_LEFTSTICK) {\n"
    "                    screen_swap_requested = true;\n"
    "                } else if",
    "                if (button == SDL_CONTROLLER_BUTTON_LEFTSTICK) {\n"
    "                    screen_swap_requested = true;\n"
    "                } else if (button == SDL_CONTROLLER_BUTTON_RIGHTSTICK) {\n"
    "                    layout_toggle_requested = true;\n"
    "                } else if")

# mouse
sub("            if (event.type == SDL_MOUSEBUTTONDOWN &&\n"
    "                event.button.button == SDL_BUTTON_RIGHT &&\n"
    "                is_presentation_window(event.button.windowID)) {\n"
    "                screen_swap_requested = true;\n"
    "                continue;\n"
    "            }\n",
    "            if (event.type == SDL_MOUSEBUTTONDOWN &&\n"
    "                event.button.button == SDL_BUTTON_RIGHT &&\n"
    "                is_presentation_window(event.button.windowID)) {\n"
    "                screen_swap_requested = true;\n"
    "                continue;\n"
    "            }\n"
    "            if (event.type == SDL_MOUSEBUTTONDOWN &&\n"
    "                event.button.button == SDL_BUTTON_MIDDLE &&\n"
    "                is_presentation_window(event.button.windowID)) {\n"
    "                layout_toggle_requested = true;\n"
    "                continue;\n"
    "            }\n")

# the in-place apply: replace patch_swap.py's block
start = s.index("        if(screen_swap_requested) {\n")
end = s.index("        if(runtime_menu_state.rebuild_display) {\n")
s = s[:start] + (
    "        if(screen_swap_requested || layout_toggle_requested) {\n"
    "            const bool want_swap=screen_swap_requested, want_toggle=layout_toggle_requested;\n"
    "            screen_swap_requested=false; layout_toggle_requested=false;\n"
    "            auto single=[](NdsScreenLayout l) {\n"
    "                return l==NdsScreenLayout::TopOnly || l==NdsScreenLayout::BottomOnly; };\n"
    "            if(!presentation.separate && !presentation.gl_top &&\n"
    "               options.screen_layout!=NdsScreenLayout::Separate) {\n"
    "                if(want_toggle) {\n"
    "                    if(single(options.screen_layout)) {\n"
    "                        options.display_style.swap=options.screen_layout==NdsScreenLayout::BottomOnly;\n"
    "                        options.screen_layout=saga2_combined_layout;\n"
    "                    } else {\n"
    "                        saga2_combined_layout=options.screen_layout;\n"
    "                        options.screen_layout=options.display_style.swap ? NdsScreenLayout::BottomOnly\n"
    "                                                                         : NdsScreenLayout::TopOnly;\n"
    "                    }\n"
    "                }\n"
    "                if(want_swap) {\n"
    "                    if(options.screen_layout==NdsScreenLayout::TopOnly) options.screen_layout=NdsScreenLayout::BottomOnly;\n"
    "                    else if(options.screen_layout==NdsScreenLayout::BottomOnly) options.screen_layout=NdsScreenLayout::TopOnly;\n"
    "                    else options.display_style.swap=!options.display_style.swap;\n"
    "                }\n"
    "                presentation.style.swap=options.display_style.swap;\n"
    "                presentation.geometry=nds_display_geometry(options.screen_layout,presentation.style,\n"
    "                    presentation.screen_widths[0],presentation.screen_widths[1]);\n"
    "                if(presentation.canvas_width!=presentation.geometry.width || want_toggle) {\n"
    "                    presentation.canvas_width=presentation.geometry.width;\n"
    "                    set_render_logical_size(presentation.renderers[0],presentation.canvas_width,\n"
    "                        presentation.geometry.height,presentation.style.integer_scale);\n"
    "                }\n"
    "                const auto& top=presentation.geometry.screens[0];\n"
    "                const auto& bottom=presentation.geometry.screens[1];\n"
    "                top_content_left=top.x;\n"
    "                bottom_content_left=bottom.x+(bottom.w-kScreenWidth)/2;\n"
    "                stacked_top_screen={top.x,top.y,top.w,top.h};\n"
    "                stacked_bottom_touch={bottom_content_left,bottom.y,kScreenWidth,bottom.h};\n"
    "                applied_display_options.display_style.swap=options.display_style.swap;\n"
    "                applied_display_options.screen_layout=options.screen_layout;\n"
    "                if(mouse_down) { mouse_down=false; nds_set_touch(0,0,false); }\n"
    "                if(want_toggle) runtime_menu_save(&runtime_menu_state);\n"
    "                std::fprintf(stderr,\"[sdl] screens: %s, %s\\n\",\n"
    "                    nds_screen_layout_name(options.screen_layout),\n"
    "                    single(options.screen_layout)\n"
    "                        ? (options.screen_layout==NdsScreenLayout::TopOnly ? \"main screen\" : \"touch screen\")\n"
    "                        : (options.display_style.swap ? \"touch screen on top\" : \"main screen on top\"));\n"
    "            }\n"
    "        }\n") + s[end:]

# keep the combined layout the toggle returns to in step with the menu
sub("                applied_display_options=options;\n            } else {\n",
    "                applied_display_options=options;\n"
    "                if(options.screen_layout==NdsScreenLayout::Stacked ||\n"
    "                   options.screen_layout==NdsScreenLayout::SideBySide)\n"
    "                    saga2_combined_layout=options.screen_layout;\n"
    "            } else {\n")

sub('"Reverse the screen order in combined layouts."',
    '"Reverse the screen order (L3). R3 toggles stacked / single screen; in single screen L3 flips screens."')

p.write_bytes((s.replace("\n", "\r\n") if CRLF else s).encode())
print("patched", p)
