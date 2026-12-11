#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Single-screen playability pack for the ndsrecomp SDL frontend (SaGa 2 port).

Applied AFTER patch_screens.py (the stacked / single-screen toggle). Adds three
related quality-of-life features for playing on one screen:

  1. Screen-switch notice -- a brief on-screen label ("MAIN SCREEN" /
     "TOUCH SCREEN" / "BOTH SCREENS") for ~3s after R3 / middle-click / \\
     toggles the layout, or L3 / right-click / ` flips screens, so the player
     always knows which screen is live. Reuses the savestate-notice drawing.

  2. Window resize on toggle -- in windowed mode the window is refit (and
     re-centred) when the layout toggles, instead of leaving large empty
     margins around the new aspect ratio. No-op in borderless / fullscreen.

  3. Picture-in-picture (display.pip) -- in a single-screen view, the hidden
     screen is shown as a small bottom-right inset (view only; this build is
     played with a gamepad, there is no touch-screen control). Exposed in the
     runtime display menu and saved to settings.ini.display.

Idempotent: re-running on an already-patched tree exits early.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
fe_path = root / "runner/src/frontend.cpp"
do_path = root / "runner/src/display_options.h"

fe = fe_path.read_bytes().decode()
do = do_path.read_bytes().decode()
fe_crlf = "\r\n" in fe
do_crlf = "\r\n" in do
fe = fe.replace("\r\n", "\n")
do = do.replace("\r\n", "\n")

# Idempotency markers (both files must already carry the feature). The
# "View only." menu text distinguishes this touch-free pack from the earlier
# revision of this patch that routed inset touches to the hidden screen;
# applying this script to that older tree fails loudly on the anchors below
# instead of silently leaving stale touch code behind.
if ("nds_pip_inset" in fe and "screen_notice" in fe and "View only." in fe):
    print("already patched")
    sys.exit(0)
if "layout_toggle_requested" not in fe:
    raise SystemExit("apply patch_screens.py first")


def sub(text, old, new, count=1):
    n = text.count(old)
    if n != count:
        raise SystemExit(f"anchor found {n}x (want {count}): {old[:80]!r}")
    return text.replace(old, new)


# ---------------------------------------------------------------- display_options.h
do = sub(do,
    "    int smooth2d = 0;         // saga2: xBR smoothing of 2D (GPU)\n"
    "    int lcd = 0;              // off, scanlines, pixel grid\n",
    "    int smooth2d = 0;         // saga2: xBR smoothing of 2D (GPU)\n"
    "    int pip = 0;              // saga2: picture-in-picture inset of the hidden screen in single-screen views\n"
    "    int lcd = 0;              // off, scanlines, pixel grid\n")

# ---------------------------------------------------------------- frontend.cpp
# config getter
fe = sub(fe,
    "    if(k==\"display.smooth2d\") return o.display_style.smooth2d;\n"
    "    if(k==\"display.texup\") return o.texture_upscale>=4 ? 2 : o.texture_upscale==2 ? 1 : 0;",
    "    if(k==\"display.smooth2d\") return o.display_style.smooth2d;\n"
    "    if(k==\"display.pip\") return o.display_style.pip;\n"
    "    if(k==\"display.texup\") return o.texture_upscale>=4 ? 2 : o.texture_upscale==2 ? 1 : 0;")

# config setter
fe = sub(fe,
    "    else if(k==\"display.smooth2d\" && value>=0 && value<=1) o.display_style.smooth2d=value;\n"
    "    else if(k==\"display.texup\" && value>=0 && value<=2) {o.texture_upscale=uint8_t(value==2 ? 4 : value==1 ? 2 : 1); rebuild=false;}",
    "    else if(k==\"display.smooth2d\" && value>=0 && value<=1) o.display_style.smooth2d=value;\n"
    "    else if(k==\"display.pip\" && value>=0 && value<=1) o.display_style.pip=value;\n"
    "    else if(k==\"display.texup\" && value>=0 && value<=2) {o.texture_upscale=uint8_t(value==2 ? 4 : value==1 ? 2 : 1); rebuild=false;}")

# save list
fe = sub(fe,
    "        for(const char* key:{\"display.layout\",\"display.internal\",\"display.texup\",\"display.smooth2d\",\"display.scale\",\"display.fullscreen\",\"display.integer\",\"display.swap\",",
    "        for(const char* key:{\"display.layout\",\"display.internal\",\"display.texup\",\"display.smooth2d\",\"display.pip\",\"display.scale\",\"display.fullscreen\",\"display.integer\",\"display.swap\",")

# FrontendPresentation fields: pip_texture + window_fit_scale
fe = sub(fe,
    "    SDL_Texture* textures[2]{};\n"
    "    NdsCrtGlowTexture glow[2];",
    "    SDL_Texture* textures[2]{};\n"
    "    SDL_Texture* pip_texture{};  // saga2: picture-in-picture inset of the hidden screen\n"
    "    NdsCrtGlowTexture glow[2];")

fe = sub(fe,
    "    int canvas_width = kScreenWidth;\n"
    "    NdsDisplayStyle style{};",
    "    int canvas_width = kScreenWidth;\n"
    "    float window_fit_scale = 1.f;  // saga2: scale the window was fit at; reused when the layout toggles\n"
    "    NdsDisplayStyle style{};")

# destroy pip_texture
fe = sub(fe,
    "    for (SDL_Texture*& texture : presentation.textures) {\n"
    "        if (texture) SDL_DestroyTexture(texture);\n"
    "        texture = nullptr;\n"
    "    }\n"
    "    if (presentation.separate && presentation.renderers[1])\n"
    "        SDL_DestroyRenderer(presentation.renderers[1]);",
    "    for (SDL_Texture*& texture : presentation.textures) {\n"
    "        if (texture) SDL_DestroyTexture(texture);\n"
    "        texture = nullptr;\n"
    "    }\n"
    "    if (presentation.pip_texture) {  // saga2\n"
    "        SDL_DestroyTexture(presentation.pip_texture);\n"
    "        presentation.pip_texture = nullptr;\n"
    "    }\n"
    "    if (presentation.separate && presentation.renderers[1])\n"
    "        SDL_DestroyRenderer(presentation.renderers[1]);")

# store window_fit_scale
fe = sub(fe,
    "    scale=std::max(.5f,scale);\n"
    "    NdsInitialWindowSize initial_size{int(logical_w*scale),int((presentation.screen_widths[1]+border)*scale),int(logical_h*scale)};",
    "    scale=std::max(.5f,scale);\n"
    "    presentation.window_fit_scale=scale;  // saga2: remembered for in-place layout toggles\n"
    "    NdsInitialWindowSize initial_size{int(logical_w*scale),int((presentation.screen_widths[1]+border)*scale),int(logical_h*scale)};")

# create pip_texture at end of create_presentation
fe = sub(fe,
    "        presentation.window_ids[screen] =\n"
    "            SDL_GetWindowID(presentation.windows[screen]);\n"
    "    }\n"
    "    return true;\n"
    "}",
    "        presentation.window_ids[screen] =\n"
    "            SDL_GetWindowID(presentation.windows[screen]);\n"
    "    }\n"
    "    // saga2: picture-in-picture inset texture. Created whenever PiP is enabled\n"
    "    // outside the separate-window / GL-top modes; whether the inset actually\n"
    "    // draws is decided per frame in present_screens from the live layout.\n"
    "    if (options.display_style.pip && !presentation.separate && !presentation.gl_top) {\n"
    "        presentation.pip_texture = SDL_CreateTexture(\n"
    "            presentation.renderers[0], SDL_PIXELFORMAT_ARGB8888,\n"
    "            SDL_TEXTUREACCESS_STREAMING, kScreenWidth, kScreenHeight);\n"
    "        if (!presentation.pip_texture) {\n"
    "            std::fprintf(stderr, \"[sdl] pip texture failed: %s\\n\", SDL_GetError());\n"
    "            destroy_presentation(presentation);\n"
    "            return false;\n"
    "        }\n"
    "#if defined(NDS_HAVE_SDL3)\n"
    "        SDL_SetTextureScaleMode(presentation.pip_texture, SDL_SCALEMODE_LINEAR);\n"
    "#endif\n"
    "        std::fprintf(stderr, \"[sdl] picture-in-picture inset enabled\\n\");\n"
    "    }\n"
    "    return true;\n"
    "}")

# nds_pip_inset helper, before present_screens
fe = sub(fe,
    "        valid=true;\n"
    "    }\n"
    "};\n"
    "#endif\n"
    "\n"
    "PresentationTicks present_screens(FrontendPresentation& presentation,",
    "        valid=true;\n"
    "    }\n"
    "};\n"
    "#endif\n"
    "\n"
    "// saga2: picture-in-picture. Fills `out` with the bottom-right inset rectangle\n"
    "// that shows the hidden screen while a single-screen view is active. Returns\n"
    "// false (and zeroes `out`) unless PiP is enabled and the current layout shows\n"
    "// exactly one screen; `hidden` receives the index of the screen the inset shows.\n"
    "bool nds_pip_inset(const FrontendPresentation& presentation,\n"
    "                   NdsDisplayRect& out, int& hidden) {\n"
    "    out = NdsDisplayRect{0, 0, 0, 0};\n"
    "    hidden = -1;\n"
    "    if (!presentation.pip_texture || presentation.separate || presentation.gl_top ||\n"
    "        !presentation.style.pip)\n"
    "        return false;\n"
    "    int visible = -1;\n"
    "    for (int i = 0; i < 2; ++i) {\n"
    "        if (presentation.geometry.screens[i].w > 0) visible = i;\n"
    "        else hidden = i;\n"
    "    }\n"
    "    if (visible < 0 || hidden < 0)\n"
    "        return false;\n"
    "    const auto& vr = presentation.geometry.screens[visible];\n"
    "    const int iw = std::max(48, vr.w / 4);\n"
    "    const int ih = std::max(36, iw * kScreenHeight / kScreenWidth);\n"
    "    const int margin = std::max(4, vr.w / 64);\n"
    "    out = NdsDisplayRect{vr.x + vr.w - iw - margin, vr.y + vr.h - ih - margin,\n"
    "                         iw, ih};\n"
    "    return true;\n"
    "}\n"
    "\n"
    "PresentationTicks present_screens(FrontendPresentation& presentation,")

# present_screens screen_notice param
fe = sub(fe,
    "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
    "                                  ,const NdsComputePresentationFrame* owned = nullptr\n"
    "#endif\n"
    "                                  ) {",
    "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
    "                                  ,const NdsComputePresentationFrame* owned = nullptr\n"
    "#endif\n"
    "                                  ,const char* screen_notice = nullptr  // saga2\n"
    "                                  ) {")

# pip upload + screen_notice_placed flag
fe = sub(fe,
    "    ticks.upload+=SDL_GetPerformanceCounter()-start;\n"
    "    const auto background=presentation.style.background_color;\n"
    "    const auto border=presentation.style.border_color;\n"
    "    for(int window=0;window<(presentation.separate?2:1);++window) {",
    "    ticks.upload+=SDL_GetPerformanceCounter()-start;\n"
    "    // saga2: refresh the picture-in-picture inset with the hidden screen's pixels.\n"
    "    NdsDisplayRect pip_rect{0,0,0,0};\n"
    "    int pip_hidden=-1;\n"
    "    const bool pip_on=nds_pip_inset(presentation,pip_rect,pip_hidden);\n"
    "    if(pip_on) {\n"
    "        const uint64_t pip_start=SDL_GetPerformanceCounter();\n"
    "        SDL_UpdateTexture(presentation.pip_texture,nullptr,pixels[pip_hidden],\n"
    "                          widths[pip_hidden]*sizeof(uint32_t));\n"
    "        ticks.upload+=SDL_GetPerformanceCounter()-pip_start;\n"
    "    }\n"
    "    const auto background=presentation.style.background_color;\n"
    "    const auto border=presentation.style.border_color;\n"
    "    bool screen_notice_placed=false;  // saga2: the flip/toggle notice draws once\n"
    "    for(int window=0;window<(presentation.separate?2:1);++window) {")

# notice draw + pip inset draw
fe = sub(fe,
    "            if(screen==1 && virtual_stylus_visible) draw_virtual_stylus(renderer,rect,virtual_stylus_x,virtual_stylus_y);\n"
    "            if(screen==1) draw_savestate_notice(renderer,rect,savestate_notice);\n"
    "        }\n"
    "        ticks.draw+=SDL_GetPerformanceCounter()-start;",
    "            if(screen==1 && virtual_stylus_visible) draw_virtual_stylus(renderer,rect,virtual_stylus_x,virtual_stylus_y);\n"
    "            if(screen==1) draw_savestate_notice(renderer,rect,savestate_notice);\n"
    "            if(!screen_notice_placed && screen_notice && *screen_notice) {  // saga2\n"
    "                draw_savestate_notice(renderer,rect,screen_notice);\n"
    "                screen_notice_placed=true;\n"
    "            }\n"
    "        }\n"
    "        // saga2: draw the picture-in-picture inset over the visible screen.\n"
    "        if(pip_on && window==0) {\n"
    "            const SDL_Rect inset{pip_rect.x,pip_rect.y,pip_rect.w,pip_rect.h};\n"
    "            SDL_SetRenderDrawColor(renderer,(border>>16)&255,(border>>8)&255,border&255,255);\n"
    "            const SDL_Rect pad{inset.x-2,inset.y-2,inset.w+4,inset.h+4};\n"
    "            fill_rect(renderer,pad);\n"
    "            render_texture(renderer,presentation.pip_texture,&inset);\n"
    "        }\n"
    "        ticks.draw+=SDL_GetPerformanceCounter()-start;")

# menu item
fe = sub(fe,
    "        {\"display.smooth2d\",\"Display\",\"2D smoothing\",\"xBR-smooths text, menus and 2D backgrounds (OpenGL). The HD 3D is left as it is.\",RECOMP_RUNTIME_UI_BOOL,0,1,1,nullptr,0,nullptr},\n"
    "        {\"display.scale\",\"Display\",\"Window size\",\"1x to 6x; larger sizes fit the desktop automatically.\",RECOMP_RUNTIME_UI_INT,1,6,1,nullptr,0,nullptr},",
    "        {\"display.smooth2d\",\"Display\",\"2D smoothing\",\"xBR-smooths text, menus and 2D backgrounds (OpenGL). The HD 3D is left as it is.\",RECOMP_RUNTIME_UI_BOOL,0,1,1,nullptr,0,nullptr},\n"
    "        {\"display.pip\",\"Display\",\"Picture-in-picture\",\"In single-screen views, show the other screen as a small inset in the corner. View only.\",RECOMP_RUNTIME_UI_BOOL,0,1,1,nullptr,0,nullptr},\n"
    "        {\"display.scale\",\"Display\",\"Window size\",\"1x to 6x; larger sizes fit the desktop automatically.\",RECOMP_RUNTIME_UI_INT,1,6,1,nullptr,0,nullptr},")

# screen_notice state
fe = sub(fe,
    "    std::string savestate_notice;\n"
    "    uint64_t savestate_notice_until = 0;",
    "    std::string savestate_notice;\n"
    "    uint64_t savestate_notice_until = 0;\n"
    "    std::string screen_notice;  // saga2: transient on-screen feedback for layout/flip\n"
    "    uint64_t screen_notice_until = 0;")

# toggle block: screen notice + window resize
fe = sub(fe,
    "                    single(options.screen_layout)\n"
    "                        ? (options.screen_layout==NdsScreenLayout::TopOnly ? \"main screen\" : \"touch screen\")\n"
    "                        : (options.display_style.swap ? \"touch screen on top\" : \"main screen on top\"));\n"
    "            }\n"
    "        }\n"
    "        if(runtime_menu_state.rebuild_display) {",
    "                    single(options.screen_layout)\n"
    "                        ? (options.screen_layout==NdsScreenLayout::TopOnly ? \"main screen\" : \"touch screen\")\n"
    "                        : (options.display_style.swap ? \"touch screen on top\" : \"main screen on top\"));\n"
    "                {  // saga2: brief on-screen confirmation of the new view\n"
    "                    if(options.screen_layout==NdsScreenLayout::TopOnly) screen_notice=\"MAIN SCREEN\";\n"
    "                    else if(options.screen_layout==NdsScreenLayout::BottomOnly) screen_notice=\"TOUCH SCREEN\";\n"
    "                    else screen_notice=\"BOTH SCREENS\";\n"
    "                    screen_notice_until=SDL_GetPerformanceCounter()+frequency*3u;\n"
    "                }\n"
    "                if(options.fullscreen==NdsFullscreenMode::Off && presentation.windows[0]) {  // saga2\n"
    "                    const float s=presentation.window_fit_scale>0.f?presentation.window_fit_scale:1.f;\n"
    "                    SDL_SetWindowSize(presentation.windows[0],\n"
    "                        std::max(1,int(float(presentation.geometry.width)*s)),\n"
    "                        std::max(1,int(float(presentation.geometry.height)*s)));\n"
    "                    SDL_SetWindowPosition(presentation.windows[0],SDL_WINDOWPOS_CENTERED,SDL_WINDOWPOS_CENTERED);\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "        if(runtime_menu_state.rebuild_display) {")

# present_screens call site: pass screen_notice
fe = sub(fe,
    "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
    "            ,cpu_handoff ? &presented->gl : nullptr\n"
    "#endif\n"
    "            );",
    "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
    "            ,cpu_handoff ? &presented->gl : nullptr\n"
    "#endif\n"
    "            ,screen_notice.empty() ? nullptr : screen_notice.c_str()\n"
    "            );")

# expiry clear
fe = sub(fe,
    "        if (!savestate_notice.empty() && counter >= savestate_notice_until)\n"
    "            savestate_notice.clear();",
    "        if (!savestate_notice.empty() && counter >= savestate_notice_until)\n"
    "            savestate_notice.clear();\n"
    "        if (!screen_notice.empty() && counter >= screen_notice_until)  // saga2\n"
    "            screen_notice.clear();")

fe_path.write_bytes((fe.replace("\n", "\r\n") if fe_crlf else fe).encode())
do_path.write_bytes((do.replace("\n", "\r\n") if do_crlf else do).encode())
print("patched", fe_path)
print("patched", do_path)