#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional 2D smoothing (xBR) for the SaGa 2 port. Applied AFTER patch_hd.py.

Text and 2D art look blocky next to the HD 3D. Settings menu >
Display > "2D smoothing" (off by default, applies at once):

  * Top screen: the HD presenter shader decides per output pixel whether the
    3D layer contributes. Where it does, the HD 3D composite is kept; where a
    2D layer wins (text boxes, menus, 2D backgrounds), the pixel is instead
    an xBR-lv2 sample of the native DS composite at the output scale.
  * Bottom screen (2D): the same xBR pass on the GPU, read back.
  * Output scale = the 3D resolution, or 4x when the 3D resolution is 1x.

xBR rule set: Hyllian's xBR-lv2 (MIT), as already adapted in the kit's
melonds_compute/TextureUpscale.cpp, here as an opaque fragment function.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "runner/src"


class Src:
    def __init__(self, path):
        self.path = path
        t = path.read_bytes().decode()
        self.crlf = "\r\n" in t
        self.t = t.replace("\r\n", "\n")

    def sub(self, old, new, count=1):
        n = self.t.count(old)
        if n != count:
            raise SystemExit(f"{self.path.name}: anchor found {n}x (want {count}): {old[:80]!r}")
        self.t = self.t.replace(old, new)

    def save(self):
        self.path.write_bytes((self.t.replace("\n", "\r\n") if self.crlf else self.t).encode())
        print("patched", self.path)


XBR = r'''
// saga2: xBR-lv2 (Hyllian, MIT; see TextureUpscale.cpp) over the native DS
// composite in texSmooth, evaluated for one output pixel of an S-times grid.
const vec3 xbrW = vec3(14.352, 28.176, 5.472);
const vec4 xAo = vec4( 1.0, -1.0, -1.0, 1.0 );
const vec4 xBo = vec4( 1.0,  1.0, -1.0,-1.0 );
const vec4 xCo = vec4( 1.5,  0.5, -0.5, 0.5 );
const vec4 xAx = vec4( 1.0, -1.0, -1.0, 1.0 );
const vec4 xBx = vec4( 0.5,  2.0, -0.5,-2.0 );
const vec4 xAy = vec4( 1.0, -1.0, -1.0, 1.0 );
const vec4 xBy = vec4( 2.0,  0.5, -2.0,-0.5 );
const vec4 xCi = vec4(0.25, 0.25, 0.25, 0.25);
vec4 xbrDf(vec4 A, vec4 B) { return abs(A - B); }
vec4 xbrEq(vec4 A, vec4 B) { return step(xbrDf(A, B), vec4(15.0)); }
vec4 xbrNeq(vec4 A, vec4 B) { return vec4(1.0) - xbrEq(A, B); }
vec4 xbrDiff(vec4 A, vec4 B) { return vec4(notEqual(A, B)); }
vec4 xbrWd(vec4 a, vec4 b, vec4 c, vec4 d, vec4 e, vec4 f, vec4 g, vec4 h)
{
    return xbrDf(a,b) + xbrDf(a,c) + xbrDf(d,e) + xbrDf(d,f) + 4.0*xbrDf(g,h);
}
vec3 xbrFetch(ivec2 base, int dx, int dy)
{
    ivec2 sz = textureSize(texSmooth, 0);
    return texelFetch(texSmooth, clamp(base + ivec2(dx, dy), ivec2(0), sz - ivec2(1)), 0).rgb;
}
float xbrLum(vec3 c) { return dot(c, xbrW); }
vec4 xbrAt(vec2 sampleUV)
{
    ivec2 sz = textureSize(texSmooth, 0);
    int S = int(max(smoothScale, 1u));
    ivec2 dst = ivec2(clamp(sampleUV * vec2(sz * S), vec2(0.0), vec2(sz * S) - vec2(1.0)));
    ivec2 src = dst / S;
    vec2 fp = (vec2(dst - src * S) + vec2(0.5)) / float(S);
    vec3 vA1 = xbrFetch(src,-1,-2), vB1 = xbrFetch(src, 0,-2), vC1 = xbrFetch(src, 1,-2);
    vec3 vA  = xbrFetch(src,-1,-1), vB  = xbrFetch(src, 0,-1), vC  = xbrFetch(src, 1,-1);
    vec3 vD  = xbrFetch(src,-1, 0), vE  = xbrFetch(src, 0, 0), vF  = xbrFetch(src, 1, 0);
    vec3 vG  = xbrFetch(src,-1, 1), vH  = xbrFetch(src, 0, 1), vI  = xbrFetch(src, 1, 1);
    vec3 vG5 = xbrFetch(src,-1, 2), vH5 = xbrFetch(src, 0, 2), vI5 = xbrFetch(src, 1, 2);
    vec3 vA0 = xbrFetch(src,-2,-1), vD0 = xbrFetch(src,-2, 0), vG0 = xbrFetch(src,-2, 1);
    vec3 vC4 = xbrFetch(src, 2,-1), vF4 = xbrFetch(src, 2, 0), vI4 = xbrFetch(src, 2, 1);
    vec4 b = vec4(xbrLum(vB), xbrLum(vD), xbrLum(vH), xbrLum(vF));
    vec4 c = vec4(xbrLum(vC), xbrLum(vA), xbrLum(vG), xbrLum(vI));
    vec4 d = b.yzwx;
    vec4 e = vec4(xbrLum(vE));
    vec4 f = b.wxyz;
    vec4 g = c.zwxy;
    vec4 h = b.zwxy;
    vec4 i = c.wxyz;
    vec4 i4 = vec4(xbrLum(vI4), xbrLum(vC1), xbrLum(vA0), xbrLum(vG5));
    vec4 i5 = vec4(xbrLum(vI5), xbrLum(vC4), xbrLum(vA1), xbrLum(vG0));
    vec4 h5 = vec4(xbrLum(vH5), xbrLum(vF4), xbrLum(vB1), xbrLum(vD0));
    vec4 f4 = h5.yzwx;
    vec4 fx   = (xAo*fp.y + xBo*fp.x);
    vec4 fx_l = (xAx*fp.y + xBx*fp.x);
    vec4 fx_u = (xAy*fp.y + xBy*fp.x);
    vec4 irlv0 = xbrDiff(e,f) * xbrDiff(e,h);
    vec4 irlv1 = irlv0 * ( xbrNeq(f,b) * xbrNeq(f,c) + xbrNeq(h,d) * xbrNeq(h,g) +
                 xbrEq(e,i) * (xbrNeq(f,f4) * xbrNeq(f,i4) + xbrNeq(h,h5) * xbrNeq(h,i5)) +
                 xbrEq(e,g) + xbrEq(e,c) );
    vec4 irlv2l = xbrDiff(e,g) * xbrDiff(d,g);
    vec4 irlv2u = xbrDiff(e,c) * xbrDiff(b,c);
    vec4 wd1 = xbrWd( e, c,  g, i, h5, f4, h, f);
    vec4 wd2 = xbrWd( h, d, i5, f, i4,  b, e, i);
    vec4 edr   = step(wd1 + vec4(0.1), wd2) * irlv1;
    vec4 edr_l = step( 2.0*xbrDf(f,g), xbrDf(h,c) ) * irlv2l * edr;
    vec4 edr_u = step( 2.0*xbrDf(h,c), xbrDf(f,g) ) * irlv2u * edr;
    vec4 px = step(xbrDf(e,f), xbrDf(e,h));
    vec4 nc = edr * ( edr_l * step(xCo, fx_l) + edr_u * step(xCi, fx_u) +
                      (vec4(1.0) - edr_l) * (vec4(1.0) - edr_u) * step(xCo, fx) );
    nc = clamp(nc, vec4(0.0), vec4(1.0));
    vec3 pick[4];
    pick[0] = (px.x > 0.5) ? vF : vH;
    pick[1] = (px.y > 0.5) ? vB : vF;
    pick[2] = (px.z > 0.5) ? vD : vB;
    pick[3] = (px.w > 0.5) ? vH : vD;
    vec3 pxA = vE;
    float blend = 0.0;
    for (int k = 0; k < 4; ++k)
        if (nc[k] > blend) { blend = nc[k]; pxA = pick[k]; }
    return vec4(mix(vE, pxA, clamp(blend, 0.0, 1.0)), 1.0);
}

vec4 composeAt(vec2 sampleUV, ivec2 dst)
'''

# ------------------------------------------------------------- shader
sh = Src(ROOT / "melonds_compute/PresentShaders.h")
if "xbrAt" not in sh.t:
    sh.sub("layout(location = 14) uniform uint resolveSamples;\n",
           "layout(location = 14) uniform uint resolveSamples;\n"
           "// saga2 2D smoothing: native composite + switch + output scale\n"
           "layout(binding = 7) uniform sampler2D texSmooth;\n"
           "layout(location = 15) uniform uint smooth2d;\n"
           "layout(location = 16) uniform uint smoothScale;\n")
    sh.sub("\nvec4 composeAt(vec2 sampleUV, ivec2 dst)\n", XBR)
    sh.sub("        uvec3 c = composeLayers(top, below);\n"
           "        uint bm = masterBright >> 14;\n",
           "        if (smooth2d != 0u) {  // saga2: 2D wins this pixel -> smoothed native composite\n"
           "            bool blendsBelow = (bldcnt & (below.target << 8)) != 0u &&\n"
           "                (top.alpha != 0u || (top.effects && (bldcnt & top.target) != 0u &&\n"
           "                                     ((bldcnt >> 6) & 3u) == 1u));\n"
           "            if (top.alpha5 == 0u && !(below.alpha5 != 0u && blendsBelow))\n"
           "                return xbrAt(sampleUV);\n"
           "        }\n"
           "        uvec3 c = composeLayers(top, below);\n"
           "        uint bm = masterBright >> 14;\n")
    sh.sub("    ivec2 dst = ivec2(clamp(uv * vec2(size), vec2(0.0),\n"
           "                            vec2(size) - vec2(1.0)));\n"
           "    if (resolveSamples < 2u",
           "    ivec2 dst = ivec2(clamp(uv * vec2(size), vec2(0.0),\n"
           "                            vec2(size) - vec2(1.0)));\n"
           "    if (smooth2d != 0u && hdMode == 0u && directMode == 0u) {\n"
           "        outColor = xbrAt(uv);  // saga2: whole screen is 2D / native\n"
           "        return;\n"
           "    }\n"
           "    if (resolveSamples < 2u")
    sh.save()

# ------------------------------------------------------------- ComputeHost
h = Src(ROOT / "melonds_compute/ComputeHost.h")
if "nds_compute_host_smooth_2d" not in h.t:
    h.sub("                                    unsigned short fallback_width,\n"
          "                                    unsigned antialiasing = 0);\n",
          "                                    unsigned short fallback_width,\n"
          "                                    unsigned antialiasing,\n"
          "                                    const unsigned int* smooth_src,\n"
          "                                    unsigned out_scale);\n"
          "// saga2: xBR-smooth a native 2D screen (0xFFRRGGBB, width x 192) to\n"
          "// width*scale x 192*scale on the GPU.\n"
          "bool nds_compute_host_smooth_2d(std::vector<uint32_t>& pixels,\n"
          "                                const unsigned int* src, unsigned width, unsigned scale);\n")
    h.save()

c = Src(ROOT / "melonds_compute/ComputeHost.cpp")
if "g_smooth_tex" not in c.t:
    c.sub("int g_hd_w = 0, g_hd_h = 0;\n",
          "int g_hd_w = 0, g_hd_h = 0;\n"
          "GLuint g_smooth_tex = 0;  // saga2: native composite for 2D smoothing\n"
          "int g_smooth_w = 0;\n"
          "GLuint g_sm_fbo = 0, g_sm_color = 0;\n"
          "int g_sm_w = 0, g_sm_h = 0;\n")
    c.sub("    g_hd_fbo = g_hd_color = 0;\n    g_hd_w = g_hd_h = 0;\n}\n",
          "    g_hd_fbo = g_hd_color = 0;\n    g_hd_w = g_hd_h = 0;\n"
          "    if (g_smooth_tex) glDeleteTextures(1, &g_smooth_tex);\n"
          "    if (g_sm_fbo) glDeleteFramebuffers(1, &g_sm_fbo);\n"
          "    if (g_sm_color) glDeleteTextures(1, &g_sm_color);\n"
          "    g_smooth_tex = g_sm_fbo = g_sm_color = 0;\n"
          "    g_smooth_w = g_sm_w = g_sm_h = 0;\n"
          "}\n\n"
          "void upload_smooth_source(const uint32_t* src, int width)\n"
          "{\n"
          "    glActiveTexture(GL_TEXTURE7);\n"
          "    if (!g_smooth_tex) glGenTextures(1, &g_smooth_tex);\n"
          "    glBindTexture(GL_TEXTURE_2D, g_smooth_tex);\n"
          "    if (g_smooth_w != width) {\n"
          "        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);\n"
          "        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);\n"
          "        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, 192, 0, GL_BGRA, GL_UNSIGNED_BYTE, nullptr);\n"
          "        g_smooth_w = width;\n"
          "    }\n"
          "    glPixelStorei(GL_UNPACK_ALIGNMENT, 4);\n"
          "    glPixelStorei(GL_UNPACK_ROW_LENGTH, 0);\n"
          "    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, width, 192, GL_BGRA, GL_UNSIGNED_BYTE, src);\n"
          "}\n\n"
          "bool readback_top_down(std::vector<uint32_t>& out, int w, int h)\n"
          "{\n"
          "    GLint old_pack = 0;\n"
          "    glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &old_pack);\n"
          "    glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);\n"
          "    glPixelStorei(GL_PACK_ALIGNMENT, 4);\n"
          "    glPixelStorei(GL_PACK_ROW_LENGTH, 0);\n"
          "    glPixelStorei(GL_PACK_SKIP_ROWS, 0);\n"
          "    glPixelStorei(GL_PACK_SKIP_PIXELS, 0);\n"
          "    glReadBuffer(GL_COLOR_ATTACHMENT0);\n"
          "    out.resize(size_t(w) * h);\n"
          "    glReadPixels(0, 0, w, h, GL_BGRA, GL_UNSIGNED_BYTE, out.data());\n"
          "    glBindBuffer(GL_PIXEL_PACK_BUFFER, static_cast<GLuint>(old_pack));\n"
          "    if (glGetError() != GL_NO_ERROR) return false;\n"
          "    uint32_t* px = out.data();\n"
          "    for (int y = 0; y < h / 2; ++y) {\n"
          "        uint32_t* a = px + size_t(y) * w;\n"
          "        uint32_t* b = px + size_t(h - 1 - y) * w;\n"
          "        for (int x = 0; x < w; ++x) { const uint32_t t = a[x] | 0xFF000000u; a[x] = b[x] | 0xFF000000u; b[x] = t; }\n"
          "    }\n"
          "    if (h & 1) for (int x = 0; x < w; ++x) px[size_t(h / 2) * w + x] |= 0xFF000000u;\n"
          "    return true;\n"
          "}\n\n"
          "bool ensure_sm_target(int w, int h)\n"
          "{\n"
          "    if (g_sm_fbo && g_sm_w == w && g_sm_h == h) return true;\n"
          "    if (!g_sm_fbo) glGenFramebuffers(1, &g_sm_fbo);\n"
          "    if (!g_sm_color) glGenTextures(1, &g_sm_color);\n"
          "    glBindTexture(GL_TEXTURE_2D, g_sm_color);\n"
          "    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);\n"
          "    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);\n"
          "    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);\n"
          "    glBindFramebuffer(GL_FRAMEBUFFER, g_sm_fbo);\n"
          "    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, g_sm_color, 0);\n"
          "    const bool ok = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;\n"
          "    glBindFramebuffer(GL_FRAMEBUFFER, 0);\n"
          "    if (!ok) return false;\n"
          "    g_sm_w = w; g_sm_h = h;\n"
          "    return true;\n"
          "}\n")
    # present_top_impl: output scale + smoothing source
    c.sub("static bool present_top_impl(std::vector<uint32_t>* hd_out, unsigned* hd_w, unsigned* hd_h,\n",
          "static bool present_top_impl(std::vector<uint32_t>* hd_out, unsigned* hd_w, unsigned* hd_h,\n"
          "                             const uint32_t* smooth_src, unsigned out_scale,\n")
    c.sub("    const int hd_scale = static_cast<int>(nds_gpu3d_internal_scale());\n",
          "    const int hd_scale = static_cast<int>(out_scale);\n")
    c.sub("    glUniform1ui(14, antialiasing);\n",
          "    glUniform1ui(14, antialiasing);\n"
          "    const bool smoothing = hd_out && smooth_src;\n"
          "    if (smoothing) upload_smooth_source(smooth_src, width);\n"
          "    glUniform1ui(15, smoothing ? 1u : 0u);\n"
          "    glUniform1ui(16, static_cast<GLuint>(hd_out ? out_scale : 1u));\n")
    c.sub("    return present_top_impl(nullptr, nullptr, nullptr, fallback_pixels, fallback_width,\n",
          "    return present_top_impl(nullptr, nullptr, nullptr, nullptr, 1u, fallback_pixels, fallback_width,\n")
    c.sub("                                    unsigned short fallback_width,\n"
          "                                    unsigned antialiasing)\n"
          "{\n"
          "    width = height = 0;\n"
          "    if (nds_gpu3d_internal_scale() < 2u) return false;\n"
          "    NdsComputePresentTicks ticks{};\n"
          "    return present_top_impl(&pixels, &width, &height, fallback_pixels, fallback_width,\n",
          "                                    unsigned short fallback_width,\n"
          "                                    unsigned antialiasing,\n"
          "                                    const unsigned int* smooth_src,\n"
          "                                    unsigned out_scale)\n"
          "{\n"
          "    width = height = 0;\n"
          "    if (out_scale < 2u || out_scale > 4u) return false;\n"
          "    NdsComputePresentTicks ticks{};\n"
          "    return present_top_impl(&pixels, &width, &height, smooth_src, out_scale,\n"
          "                            fallback_pixels, fallback_width,\n")
    c.sub("void nds_compute_host_stop()\n{\n",
          "bool nds_compute_host_smooth_2d(std::vector<uint32_t>& pixels,\n"
          "                                const unsigned int* src, unsigned width, unsigned scale)\n"
          "{\n"
          "    if (!g_active || !g_present_program || !src || scale < 2u || scale > 4u ||\n"
          "        width == 0u || width > 448u) return false;\n"
          "    if (!sdl_make_current(g_window, g_context)) return false;\n"
          "    const int w = int(width * scale), h = int(192u * scale);\n"
          "    if (!ensure_sm_target(w, h)) return false;\n"
          "    upload_smooth_source(src, int(width));\n"
          "    glBindFramebuffer(GL_FRAMEBUFFER, g_sm_fbo);\n"
          "    glViewport(0, 0, w, h);\n"
          "    glUseProgram(g_present_program);\n"
          "    glUniform1ui(0, 0u);   // directMode\n"
          "    glUniform1ui(11, 0u);  // hdMode\n"
          "    glUniform1ui(13, 0u);  // rasterMode\n"
          "    glUniform1ui(14, 0u);  // resolveSamples\n"
          "    glUniform1ui(15, 1u);  // smooth2d\n"
          "    glUniform1ui(16, scale);\n"
          "    glBindVertexArray(g_present_vao);\n"
          "    glDrawArrays(GL_TRIANGLES, 0, 3);\n"
          "    const bool ok = readback_top_down(pixels, w, h);\n"
          "    glBindFramebuffer(GL_FRAMEBUFFER, 0);\n"
          "    return ok;\n"
          "}\n\n"
          "void nds_compute_host_stop()\n{\n")
    c.save()

# ------------------------------------------------------------- display style
d = Src(ROOT / "display_options.h")
if "smooth2d" not in d.t:
    d.sub("    bool integer_scale = true;\n",
          "    bool integer_scale = true;\n"
          "    int smooth2d = 0;         // saga2: xBR smoothing of 2D (GPU)\n")
    d.save()

# ------------------------------------------------------------- frontend
f = Src(ROOT / "frontend.cpp")
if "sm_pixels" not in f.t:
    f.sub("    std::vector<uint32_t> hd_pixels;\n",
          "    std::vector<uint32_t> hd_pixels;\n"
          "    bool smooth2d = false;  // saga2: xBR 2D smoothing on both screens\n"
          "    std::vector<uint32_t> sm_pixels;\n")
    f.sub("        options.internal_resolution > 1u &&\n"
          "        (options.adaptive_screens & NDS_ADAPTIVE_TOP) == 0u &&\n",
          "        (options.internal_resolution > 1u || options.display_style.smooth2d) &&\n"
          "        (options.adaptive_screens & NDS_ADAPTIVE_TOP) == 0u &&\n")
    f.sub("    presentation.hd_scale = presentation.hd_readback ? options.internal_resolution : 1;\n",
          "    presentation.hd_scale = !presentation.hd_readback ? 1 :\n"
          "        options.internal_resolution > 1u ? options.internal_resolution : 4;\n"
          "    presentation.smooth2d = presentation.hd_readback && options.display_style.smooth2d;\n")
    f.sub("        const int filter_scale=(screen==0 && presentation.hd_readback) ? presentation.hd_scale :\n",
          "        const int filter_scale=((screen==0 && presentation.hd_readback) ||\n"
          "                                (screen==1 && presentation.smooth2d)) ? presentation.hd_scale :\n")
    f.sub("        if (screen == 0 && presentation.hd_readback)  // HD image: filter when resizing it\n",
          "        if ((screen == 0 && presentation.hd_readback) ||\n"
          "            (screen == 1 && presentation.smooth2d))  // HD image: filter when resizing it\n")
    f.sub("                nds_compute_host_render_top_hd(presentation.hd_pixels,rw,rh,pixels[0],256,\n"
          "                                               presentation.antialiasing) &&\n",
          "                nds_compute_host_render_top_hd(presentation.hd_pixels,rw,rh,pixels[0],256,\n"
          "                                               presentation.antialiasing,\n"
          "                    presentation.smooth2d ? nds_gpu2d_framebuffer(0) : nullptr,unsigned(s)) &&\n")
    f.sub("        if(i==0 && presentation.hd_readback) {\n",
          "        if(i==1 && presentation.smooth2d) {  // saga2: xBR bottom screen\n"
          "            const int s=presentation.hd_scale, hw=256*s, hh=kScreenHeight*s;\n"
          "            bool sm_ok=false;\n"
          "#if defined(NDS_HAVE_COMPUTE_RENDERER)\n"
          "            sm_ok=widths[1]==256 && nds_compute_host_active() &&\n"
          "                nds_compute_host_smooth_2d(presentation.sm_pixels,pixels[1],256,unsigned(s)) &&\n"
          "                presentation.sm_pixels.size()==size_t(hw)*hh;\n"
          "#endif\n"
          "            if(!sm_ok) {\n"
          "                presentation.sm_pixels.resize(size_t(hw)*hh);\n"
          "                const int sw=std::min(widths[1],256);\n"
          "                for(int y=0;y<hh;++y) {\n"
          "                    const uint32_t* src=pixels[1]+size_t(y/s)*widths[1];\n"
          "                    uint32_t* dst=presentation.sm_pixels.data()+size_t(y)*hw;\n"
          "                    for(int x=0;x<hw;++x) dst[x]=src[std::min(x/s,sw-1)];\n"
          "                }\n"
          "            }\n"
          "            if(i==menu_screen && menu_open)\n"
          "                recomp_runtime_ui_render_argb8888_scaled(runtime_ui,presentation.sm_pixels.data(),\n"
          "                    hw,hh,hw*sizeof(uint32_t),s);\n"
          "            SDL_UpdateTexture(presentation.textures[1],nullptr,presentation.sm_pixels.data(),\n"
          "                              hw*sizeof(uint32_t));\n"
          "            continue;\n"
          "        }\n"
          "        if(i==0 && presentation.hd_readback) {\n")
    # menu
    f.sub('        {"display.scale","Display","Window size",',
          '        {"display.smooth2d","Display","2D smoothing","xBR-smooths text, menus and 2D backgrounds (OpenGL). The HD 3D is left as it is.",RECOMP_RUNTIME_UI_BOOL,0,1,1,nullptr,0,nullptr},\n'
          '        {"display.scale","Display","Window size",')
    f.sub('    if(k=="display.internal") return o.internal_resolution;\n',
          '    if(k=="display.internal") return o.internal_resolution;\n'
          '    if(k=="display.smooth2d") return o.display_style.smooth2d;\n')
    f.sub('    else if(k=="display.internal" && value>=1 && value<=4) o.internal_resolution=uint8_t(value);\n',
          '    else if(k=="display.internal" && value>=1 && value<=4) o.internal_resolution=uint8_t(value);\n'
          '    else if(k=="display.smooth2d" && value>=0 && value<=1) o.display_style.smooth2d=value;\n')
    f.sub('"display.layout","display.internal","display.texup",',
          '"display.layout","display.internal","display.texup","display.smooth2d",')
    f.save()
else:
    print("frontend already patched")
