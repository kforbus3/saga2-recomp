#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""High-resolution 3D in the combined / single-screen layouts (SaGa 2 port).

ndsrecomp's melonDS compute renderer can draw the 3D scene at 2x-4x
(display.internal_resolution), but upstream only *shows* it through the
direct OpenGL presenter, which exists for the "Separate windows" layout
alone. Here the same presenter shader (HD 3D + the native 2D layers,
DS-exact blending) renders the top screen into an offscreen framebuffer at
256*N x 192*N, which is read back and drawn by the ordinary SDL presenter,
so every layout, the swap, the settings menu and the savestate notices keep
working. When a frame has no HD surface (2D-only scene, engine B on top,
performance governor at native scale) the native picture is shown instead.

Adds "3D resolution" (1x-4x, saved, applied at once) and "3D texture upscale"
(off / 2x / 4x xBR, next launch) to the settings menu.
Needs the compute build (saga2_build.py --compute; NDS_ENABLE_COMPUTE_RENDERER=ON).
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "runner/src"


def load(path):
    t = path.read_bytes().decode()
    return t, "\r\n" in t


def save(path, t, crlf):
    path.write_bytes((t.replace("\n", "\r\n") if crlf else t).encode())
    print("patched", path)


class Src:
    def __init__(self, path):
        self.path = path
        self.t, self.crlf = load(path)
        self.t = self.t.replace("\r\n", "\n")

    def sub(self, old, new, count=1):
        n = self.t.count(old)
        if n != count:
            raise SystemExit(f"{self.path.name}: anchor found {n}x (want {count}): {old[:80]!r}")
        self.t = self.t.replace(old, new)

    def save(self):
        save(self.path, self.t, self.crlf)


# ---------------------------------------------------------------- ComputeHost
h = Src(ROOT / "melonds_compute/ComputeHost.h")
if "nds_compute_host_render_top_hd" not in h.t:
    h.sub("void nds_compute_host_stop();\n",
          "// saga2: render the top screen exactly like nds_compute_host_present_top,\n"
          "// but into an offscreen 256*N x 192*N target (N = internal scale) and read\n"
          "// it back as 0xFFRRGGBB rows, top-down. False when N == 1 or on GL error.\n"
          "bool nds_compute_host_render_top_hd(std::vector<uint32_t>& pixels,\n"
          "                                    unsigned& width, unsigned& height,\n"
          "                                    const unsigned int* fallback_pixels,\n"
          "                                    unsigned short fallback_width,\n"
          "                                    unsigned antialiasing = 0);\n"
          "void nds_compute_host_stop();\n")
    h.save()

c = Src(ROOT / "melonds_compute/ComputeHost.cpp")
if "present_top_impl" not in c.t:
    c.sub("unsigned g_present_buffer = 0;\n",
          "unsigned g_present_buffer = 0;\n"
          "GLuint g_hd_fbo = 0;      // saga2: offscreen HD target\n"
          "GLuint g_hd_color = 0;\n"
          "int g_hd_w = 0, g_hd_h = 0;\n")
    c.sub("    g_texture_width = 0;\n    g_present_buffer = 0;\n}\n",
          "    g_texture_width = 0;\n    g_present_buffer = 0;\n"
          "    if (g_hd_fbo) glDeleteFramebuffers(1, &g_hd_fbo);\n"
          "    if (g_hd_color) glDeleteTextures(1, &g_hd_color);\n"
          "    g_hd_fbo = g_hd_color = 0;\n"
          "    g_hd_w = g_hd_h = 0;\n"
          "}\n\n"
          "bool ensure_hd_target(int w, int h)\n"
          "{\n"
          "    if (g_hd_fbo && g_hd_w == w && g_hd_h == h) return true;\n"
          "    if (!g_hd_fbo) glGenFramebuffers(1, &g_hd_fbo);\n"
          "    if (!g_hd_color) glGenTextures(1, &g_hd_color);\n"
          "    glBindTexture(GL_TEXTURE_2D, g_hd_color);\n"
          "    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);\n"
          "    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);\n"
          "    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);\n"
          "    glBindFramebuffer(GL_FRAMEBUFFER, g_hd_fbo);\n"
          "    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, g_hd_color, 0);\n"
          "    const bool ok = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;\n"
          "    glBindFramebuffer(GL_FRAMEBUFFER, 0);\n"
          "    if (!ok) { std::fprintf(stderr, \"[gpu3d] HD offscreen target %dx%d incomplete\\n\", w, h); return false; }\n"
          "    g_hd_w = w; g_hd_h = h;\n"
          "    return true;\n"
          "}\n")
    # the presenter is needed for the offscreen path too (hidden context)
    c.sub("    if (g_visible && !start_presenter()) {\n",
          "    if (!start_presenter()) {  // saga2: also for the offscreen HD path\n")
    c.sub("bool nds_compute_host_present_top(const unsigned int* fallback_pixels,\n"
          "                                  unsigned short fallback_width,\n"
          "                                  const NdsGpu2dDirectFrame* direct_frame,\n"
          "                                  NdsComputePresentTicks* ticks,\n"
          "                                  unsigned antialiasing,\n"
          "                                  const NdsComputePresentationFrame* owned)\n"
          "{\n"
          "    if (!g_active || !g_visible || !g_present_program || !ticks)\n"
          "        return false;\n",
          "static bool present_top_impl(std::vector<uint32_t>* hd_out, unsigned* hd_w, unsigned* hd_h,\n"
          "                             const unsigned int* fallback_pixels,\n"
          "                             unsigned short fallback_width,\n"
          "                             const NdsGpu2dDirectFrame* direct_frame,\n"
          "                             NdsComputePresentTicks* ticks,\n"
          "                             unsigned antialiasing,\n"
          "                             const NdsComputePresentationFrame* owned)\n"
          "{\n"
          "    if (!g_active || (!g_visible && !hd_out) || !g_present_program || !ticks)\n"
          "        return false;\n")
    c.sub("    sdl_get_drawable_size(g_window, &drawable_width, &drawable_height);\n"
          "    const PresentViewport viewport =\n"
          "        fit_present_viewport(drawable_width, drawable_height, width, 192);\n",
          "    PresentViewport viewport{};\n"
          "    const int hd_scale = static_cast<int>(nds_gpu3d_internal_scale());\n"
          "    if (hd_out) {\n"
          "        viewport.width = width * hd_scale;\n"
          "        viewport.height = 192 * hd_scale;\n"
          "        if (!ensure_hd_target(viewport.width, viewport.height)) return false;\n"
          "        glBindFramebuffer(GL_FRAMEBUFFER, g_hd_fbo);\n"
          "    } else {\n"
          "        sdl_get_drawable_size(g_window, &drawable_width, &drawable_height);\n"
          "        viewport = fit_present_viewport(drawable_width, drawable_height, width, 192);\n"
          "    }\n")
    c.sub("    glBindVertexArray(g_present_vao);\n"
          "    glDrawArrays(GL_TRIANGLES, 0, 3);\n"
          "    ticks->draw += SDL_GetPerformanceCounter() - start;\n",
          "    glBindVertexArray(g_present_vao);\n"
          "    glDrawArrays(GL_TRIANGLES, 0, 3);\n"
          "    ticks->draw += SDL_GetPerformanceCounter() - start;\n"
          "    if (hd_out) {\n"
          "        const int w = viewport.width, h = viewport.height;\n"
          "        GLint old_pack = 0;\n"
          "        glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &old_pack);\n"
          "        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);\n"
          "        glPixelStorei(GL_PACK_ALIGNMENT, 4);\n"
          "        glPixelStorei(GL_PACK_ROW_LENGTH, 0);\n"
          "        glPixelStorei(GL_PACK_SKIP_ROWS, 0);\n"
          "        glPixelStorei(GL_PACK_SKIP_PIXELS, 0);\n"
          "        glReadBuffer(GL_COLOR_ATTACHMENT0);\n"
          "        hd_out->resize(size_t(w) * h);\n"
          "        glReadPixels(0, 0, w, h, GL_BGRA, GL_UNSIGNED_BYTE, hd_out->data());\n"
          "        glBindFramebuffer(GL_FRAMEBUFFER, 0);\n"
          "        glBindBuffer(GL_PIXEL_PACK_BUFFER, static_cast<GLuint>(old_pack));\n"
          "        if (glGetError() != GL_NO_ERROR) return false;\n"
          "        uint32_t* px = hd_out->data();\n"
          "        for (int y = 0; y < h / 2; ++y) {\n"
          "            uint32_t* a = px + size_t(y) * w;\n"
          "            uint32_t* b = px + size_t(h - 1 - y) * w;\n"
          "            for (int x = 0; x < w; ++x) {\n"
          "                const uint32_t t = a[x] | 0xFF000000u;\n"
          "                a[x] = b[x] | 0xFF000000u;\n"
          "                b[x] = t;\n"
          "            }\n"
          "        }\n"
          "        if (h & 1) for (int x = 0; x < w; ++x) px[size_t(h / 2) * w + x] |= 0xFF000000u;\n"
          "        *hd_w = unsigned(w); *hd_h = unsigned(h);\n"
          "        return true;\n"
          "    }\n")
    c.sub("void nds_compute_host_stop()\n{\n",
          "bool nds_compute_host_present_top(const unsigned int* fallback_pixels,\n"
          "                                  unsigned short fallback_width,\n"
          "                                  const NdsGpu2dDirectFrame* direct_frame,\n"
          "                                  NdsComputePresentTicks* ticks,\n"
          "                                  unsigned antialiasing,\n"
          "                                  const NdsComputePresentationFrame* owned)\n"
          "{\n"
          "    return present_top_impl(nullptr, nullptr, nullptr, fallback_pixels, fallback_width,\n"
          "                            direct_frame, ticks, antialiasing, owned);\n"
          "}\n\n"
          "bool nds_compute_host_render_top_hd(std::vector<uint32_t>& pixels,\n"
          "                                    unsigned& width, unsigned& height,\n"
          "                                    const unsigned int* fallback_pixels,\n"
          "                                    unsigned short fallback_width,\n"
          "                                    unsigned antialiasing)\n"
          "{\n"
          "    width = height = 0;\n"
          "    if (nds_gpu3d_internal_scale() < 2u) return false;\n"
          "    NdsComputePresentTicks ticks{};\n"
          "    return present_top_impl(&pixels, &width, &height, fallback_pixels, fallback_width,\n"
          "                            nullptr, &ticks, antialiasing, nullptr);\n"
          "}\n\n"
          "void nds_compute_host_stop()\n{\n")
    c.save()

# ------------------------------------------------------------------- frontend
f = Src(ROOT / "frontend.cpp")
if "hd_readback" not in f.t:
    f.sub("    bool gl_top = false;\n",
          "    bool gl_top = false;\n"
          "    bool hd_readback = false;  // saga2: offscreen HD top screen, SDL presented\n"
          "    int hd_scale = 1;\n"
          "    std::vector<uint32_t> hd_pixels;\n")
    f.sub("        direct_enabled;\n#endif\n    presentation.antialiasing = options.antialiasing;\n",
          "        direct_enabled;\n"
          "    presentation.hd_readback = !presentation.gl_top && !presentation.separate &&\n"
          "        options.internal_resolution > 1u &&\n"
          "        (options.adaptive_screens & NDS_ADAPTIVE_TOP) == 0u &&\n"
          "        !options.display_style.lcd && !options.display_style.crt && !options.display_style.color &&\n"
          "        nds_gpu3d_renderer_prefers_compute();\n"
          "    presentation.hd_scale = presentation.hd_readback ? options.internal_resolution : 1;\n"
          "#endif\n"
          "    presentation.antialiasing = options.antialiasing;\n")
    f.sub("        const int filter_scale=(presentation.style.lcd || presentation.style.crt) ? 4 : 1;\n"
          "        presentation.textures[screen] = SDL_CreateTexture(\n"
          "            presentation.renderers[screen], SDL_PIXELFORMAT_ARGB8888,\n"
          "            SDL_TEXTUREACCESS_STREAMING,\n"
          "            presentation.screen_widths[screen]*filter_scale, kScreenHeight*filter_scale);\n",
          "        const int filter_scale=(screen==0 && presentation.hd_readback) ? presentation.hd_scale :\n"
          "            (presentation.style.lcd || presentation.style.crt) ? 4 : 1;\n"
          "        presentation.textures[screen] = SDL_CreateTexture(\n"
          "            presentation.renderers[screen], SDL_PIXELFORMAT_ARGB8888,\n"
          "            SDL_TEXTUREACCESS_STREAMING,\n"
          "            presentation.screen_widths[screen]*filter_scale, kScreenHeight*filter_scale);\n")
    f.sub("        if (!set_texture_scale_nearest(presentation.textures[screen])) {\n"
          "            std::fprintf(stderr, \"[sdl] texture scale mode failed: %s\\n\",\n"
          "                         SDL_GetError());\n"
          "            destroy_presentation(presentation);\n"
          "            return false;\n"
          "        }\n",
          "        if (!set_texture_scale_nearest(presentation.textures[screen])) {\n"
          "            std::fprintf(stderr, \"[sdl] texture scale mode failed: %s\\n\",\n"
          "                         SDL_GetError());\n"
          "            destroy_presentation(presentation);\n"
          "            return false;\n"
          "        }\n"
          "#if defined(NDS_HAVE_SDL3)\n"
          "        if (screen == 0 && presentation.hd_readback)  // HD image: filter when resizing it\n"
          "            SDL_SetTextureScaleMode(presentation.textures[screen], SDL_SCALEMODE_LINEAR);\n"
          "#endif\n")
    f.sub("        presentation.glow_active[i]=false;\n"
          "        if(!presentation.geometry.screens[i].w) continue;\n",
          "        presentation.glow_active[i]=false;\n"
          "        if(!presentation.geometry.screens[i].w) continue;\n"
          "        if(i==0 && presentation.hd_readback) {\n"
          "            const int s=presentation.hd_scale, hw=256*s, hh=kScreenHeight*s;\n"
          "            bool hd_ok=false;\n"
          "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
          "            unsigned rw=0, rh=0;\n"
          "            hd_ok=widths[0]==256 && nds_compute_host_active() &&\n"
          "                nds_compute_host_render_top_hd(presentation.hd_pixels,rw,rh,pixels[0],256,\n"
          "                                               presentation.antialiasing) &&\n"
          "                rw==unsigned(hw) && rh==unsigned(hh);\n"
          "#endif\n"
          "            if(!hd_ok) {  // native picture, pixel-replicated to the texture size\n"
          "                presentation.hd_pixels.resize(size_t(hw)*hh);\n"
          "                const int sw=std::min(widths[0],256);\n"
          "                for(int y=0;y<hh;++y) {\n"
          "                    const uint32_t* src=pixels[0]+size_t(y/s)*widths[0];\n"
          "                    uint32_t* dst=presentation.hd_pixels.data()+size_t(y)*hw;\n"
          "                    for(int x=0;x<hw;++x) dst[x]=src[std::min(x/s,sw-1)];\n"
          "                }\n"
          "            }\n"
          "            if(i==menu_screen && menu_open)\n"
          "                recomp_runtime_ui_render_argb8888_scaled(runtime_ui,presentation.hd_pixels.data(),\n"
          "                    hw,hh,hw*sizeof(uint32_t),s);\n"
          "            SDL_UpdateTexture(presentation.textures[0],nullptr,presentation.hd_pixels.data(),\n"
          "                              hw*sizeof(uint32_t));\n"
          "            continue;\n"
          "        }\n")
    f.sub("    nds_gpu2d_set_hd_emit(target_scale > 1u && presentation.gl_top);\n",
          "    nds_gpu2d_set_hd_emit(target_scale > 1u && (presentation.gl_top || presentation.hd_readback));\n")
    f.sub("    if (options.internal_resolution > 1 && !presentation.gl_top) {\n",
          "    if (options.internal_resolution > 1 && !presentation.gl_top && !presentation.hd_readback) {\n")
    f.sub("    nds_gpu2d_set_hd_emit(initial_internal_resolution > 1 &&\n"
          "                          presentation.gl_top);\n",
          "    nds_gpu2d_set_hd_emit(initial_internal_resolution > 1 &&\n"
          "                          (presentation.gl_top || presentation.hd_readback));\n")
    f.sub("            const bool native_hd=presentation.gl_top && nds_gpu3d_internal_scale()>1u &&\n",
          "            const bool native_hd=(presentation.gl_top || presentation.hd_readback) &&\n"
          "                                 nds_gpu3d_internal_scale()>1u &&\n")
    # menu item + settings
    f.sub('        {"display.scale","Display","Window size",',
          '        {"display.internal","Display","3D resolution","1 = native DS; 2-4 render the 3D scenes at 2x-4x (OpenGL). 2D art stays pixel-exact.",RECOMP_RUNTIME_UI_INT,1,4,1,nullptr,0,nullptr},\n'
          '        {"display.scale","Display","Window size",')
    f.sub('    if(k=="display.scale") return o.window_scale ? o.window_scale : 2;\n',
          '    if(k=="display.scale") return o.window_scale ? o.window_scale : 2;\n'
          '    if(k=="display.internal") return o.internal_resolution;\n')
    f.sub('    else if(k=="display.scale" && value>=1 && value<=6) o.window_scale=uint8_t(value);\n',
          '    else if(k=="display.scale" && value>=1 && value<=6) o.window_scale=uint8_t(value);\n'
          '    else if(k=="display.internal" && value>=1 && value<=4) o.internal_resolution=uint8_t(value);\n')
    f.sub('        for(const char* key:{"display.layout","display.scale",',
          '        for(const char* key:{"display.layout","display.internal","display.scale",')
    # xBR texture upscaling of the 3D textures (the factor sizes the renderer's
    # texture cache, so it applies from the next launch)
    f.sub("const char* const kKeyboardProfiles[]=",
          "const char* const kTextureUpscaleNames[]={\"Off\",\"2x xBR (next launch)\",\"4x xBR (next launch)\"};\n"
          "const char* const kKeyboardProfiles[]=")
    f.sub('        {"display.scale","Display","Window size",',
          '        {"display.texup","Display","3D texture upscale","Smooths the 3D models\' textures with xBR. Takes effect the next time the game starts.",RECOMP_RUNTIME_UI_CHOICE,0,2,1,kTextureUpscaleNames,3,nullptr},\n'
          '        {"display.scale","Display","Window size",')
    f.sub('    if(k=="display.internal") return o.internal_resolution;\n',
          '    if(k=="display.internal") return o.internal_resolution;\n'
          '    if(k=="display.texup") return o.texture_upscale>=4 ? 2 : o.texture_upscale==2 ? 1 : 0;\n')
    f.sub('    else if(k=="display.internal" && value>=1 && value<=4) o.internal_resolution=uint8_t(value);\n',
          '    else if(k=="display.internal" && value>=1 && value<=4) o.internal_resolution=uint8_t(value);\n'
          '    else if(k=="display.texup" && value>=0 && value<=2) {o.texture_upscale=uint8_t(value==2 ? 4 : value==1 ? 2 : 1); rebuild=false;}\n')
    f.sub('"display.layout","display.internal","display.scale",',
          '"display.layout","display.internal","display.texup","display.scale",')
    # apply a changed 3D resolution when the menu rebuilds the presentation
    f.sub("                applied_display_options=options;\n"
          "                if(options.screen_layout==NdsScreenLayout::Stacked ||\n",
          "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
          "                if(options.internal_resolution!=applied_display_options.internal_resolution) {\n"
          "                    if(!nds_gpu3d_set_runtime_internal_scale(options.internal_resolution))\n"
          "                        std::fprintf(stderr,\"[sdl] 3D resolution %ux could not be applied\\n\",\n"
          "                                     unsigned(options.internal_resolution));\n"
          "                    else std::fprintf(stderr,\"[sdl] 3D resolution %ux\\n\",\n"
          "                                      unsigned(nds_gpu3d_internal_scale()));\n"
          "                }\n"
          "                nds_gpu2d_set_hd_emit(nds_gpu3d_internal_scale()>1u &&\n"
          "                    (presentation.gl_top || presentation.hd_readback));\n"
          "#endif\n"
          "                applied_display_options=options;\n"
          "                if(options.screen_layout==NdsScreenLayout::Stacked ||\n")
    f.save()
else:
    print("frontend already patched")
