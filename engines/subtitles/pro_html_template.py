"""
Cel pliku:
    Generator dokumentu HTML5/CSS (`build_html_document`) używanego 1:1 przez Live Preview i Playwright Overlay.

Format danych wejściowych:
    `SubtitleStyleConfig`, oś czasu `frames`, lista własnych fontów, wymiary oraz baza URL.

Format danych wyjściowych:
    Kompletny kod HTML5 z osadzonymi stylami CSS, fontami i krzywymi animacji.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import math

import html
import json
from pathlib import Path
from typing import Any

from engines.subtitles.ass_generator import SubtitleStyleConfig


class ProHtmlTemplateMixin:
    """Buduje kompletny dokument HTML5/CSS 1:1 dla warstwy napisów."""

    @classmethod
    def build_html_document(
        cls,
        style: SubtitleStyleConfig,
        width: int,
        height: int,
        fonts_dir: Path | None = None,
    ) -> str:
        """Buduje dokument HTML5/CSS identyczny z Live Preview dla bezgłowego Chromium."""
        custom_fonts = cls.discover_custom_fonts(fonts_dir)
        font_faces = "\n".join(
            f"@font-face {{ font-family: '{f['family']}'; src: url('{Path(f['path']).resolve().as_uri()}'); font-display: swap; }}"
            for f in custom_fonts
        )

        # Skalowanie rozmiaru czcionki do docelowej rozdzielczości wideo
        scale_factor = min(width, height) / 1080.0
        px_size = max(16, int(round(style.font_size * scale_factor)))
        is_below_slide = getattr(style, "subtitle_layout", "overlay") == "below_slide"
        top_pct = 91.5 if is_below_slide else style.pos_y_pct
        if is_below_slide:
            px_size = min(px_size, max(20, int(round(height * 0.048))))
        stroke_px = round(style.outline_width * scale_factor, 2)

        # Kierunkowy cień + 2-warstwowy Ambient Shadow + wielowarstwowy Neon Glow
        shadows: list[str] = []
        if style.shadow_depth > 0 or style.shadow_distance > 0:
            rad = math.radians(style.shadow_angle)
            dist = style.shadow_distance * scale_factor
            sx = round(math.cos(rad) * dist, 2)
            sy = round(math.sin(rad) * dist, 2)
            blur = round(max(style.shadow_blur, style.shadow_depth) * scale_factor, 2)
            shadows.append(f"{sx}px {sy}px {blur}px {cls._hex_to_rgba(style.shadow_color, 90)}")

        if style.ambient_shadow:
            s1_y = round(2.0 * scale_factor, 2)
            s1_b = round(6.0 * scale_factor, 2)
            s2_y = round(8.0 * scale_factor, 2)
            s2_b = round(24.0 * scale_factor, 2)
            shadows.append(f"0 {s1_y}px {s1_b}px rgba(0, 0, 0, 0.68)")
            shadows.append(f"0 {s2_y}px {s2_b}px rgba(0, 0, 0, 0.45)")

        if style.glow_enabled:
            r1 = round(max(4.0, style.glow_radius * 0.5) * scale_factor, 2)
            r2 = round(max(8.0, style.glow_radius) * scale_factor, 2)
            r3 = round(max(16.0, style.glow_radius * 1.8) * scale_factor, 2)
            alpha_pct = min(100.0, max(20.0, style.glow_intensity * 85.0))
            glow_rgba = cls._hex_to_rgba(style.glow_color, alpha_pct)
            shadows.extend([f"0 0 {r1}px {glow_rgba}", f"0 0 {r2}px {glow_rgba}", f"0 0 {r3}px {glow_rgba}"])

        text_shadow_css = ", ".join(shadows) if shadows else "none"
        box_bg_css = cls._hex_to_rgba(style.box_color, style.box_opacity) if style.box_enabled else "transparent"
        box_pad = f"{int(round(style.box_padding * scale_factor))}px {int(round(style.box_padding * 1.5 * scale_factor))}px" if style.box_enabled else "0"
        box_radius = f"{int(round(style.box_border_radius * scale_factor))}px" if style.box_enabled else "0"
        box_glass_css = (
            "backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border: 1px solid rgba(255, 255, 255, 0.16);"
            if (style.box_enabled and style.box_glass)
            else ""
        )

        gradient_css = ""
        if style.color_mode == "gradient":
            gradient_css = (
                f"background-image: linear-gradient({style.gradient_angle}deg, {style.gradient_color_1}, {style.gradient_color_2});"
                "-webkit-background-clip: text; background-clip: text; color: transparent;"
            )

        justify_css = {"left": "flex-start", "right": "flex-end"}.get(style.horizontal_align, "center")

        style_json = json.dumps(
            {
                "activeColor": style.active_word_color,
                "baseColor": style.text_color,
                "activeScale": style.active_word_scale / 100.0,
                "activePill": style.active_word_pill,
                "pillColor": style.active_word_pill_color,
                "pillRadius": int(round(style.active_word_pill_radius * scale_factor)),
                "pillPadX": max(6, int(round(10 * scale_factor))),
                "pillPadY": max(2, int(round(4 * scale_factor))),
                "gradientMode": style.color_mode == "gradient",
                "gradientCss": gradient_css,
                "maxWords": max(1, int(style.max_words_per_caption)),
                "wordStagger": bool(style.word_stagger),
                "activeWordTilt": bool(style.active_word_tilt),
                "dimUpcoming": bool(style.dim_upcoming_words),
                "dimOpacity": round(max(15, min(80, int(style.dim_upcoming_opacity))) / 100.0, 2),
                "smartHighlightNumbers": bool(style.smart_highlight_numbers),
                "numberColor": style.number_highlight_color,
                "numberScale": round(max(100, min(130, int(style.number_highlight_scale))) / 100.0, 2),
                "baseTracking": float(style.tracking),
                "easing": style.easing,
                "customBezier": list(style.custom_bezier),
            }
        )

        google_fonts_url = (
            "https://fonts.googleapis.com/css2?family=Anton&family=Bebas+Neue&"
            "family=Inter:wght@400;600;700;800&family=Montserrat:wght@600;700;800&"
            "family=Poppins:wght@500;600;700;800&display=swap"
        )

        return f"""<!DOCTYPE html>
<html lang="pl">
<head>
  <meta charset="UTF-8" />
  <link href="{html.escape(google_fonts_url)}" rel="stylesheet" />
  <style>
    {font_faces}
    html, body {{
      margin: 0;
      padding: 0;
      width: {width}px;
      height: {height}px;
      background: transparent !important;
      overflow: hidden;
    }}
    #stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: transparent;
    }}
    #caption-wrap {{
      position: absolute;
      left: {style.pos_x_pct:.2f}%;
      top: {top_pct:.2f}%;
      max-width: 90%;
      {'max-height: 15%; overflow: hidden;' if is_below_slide else ''}
      display: inline-flex;
      flex-wrap: wrap;
      justify-content: {justify_css};
      align-items: center;
      column-gap: 0.38em;
      row-gap: 0.18em;
      text-wrap: balance;
      text-align: {style.horizontal_align};
      font-family: '{html.escape(style.font_family)}', 'Montserrat', sans-serif;
      font-weight: {800 if style.bold else 500};
      font-size: {px_size}px;
      letter-spacing: {style.tracking:.3f}em;
      line-height: {style.line_height:.2f};
      color: {style.text_color};
      -webkit-text-stroke: {stroke_px}px {style.outline_color};
      paint-order: stroke fill;
      text-shadow: {text_shadow_css};
      background: {box_bg_css};
      padding: {box_pad};
      border-radius: {box_radius};
      {box_glass_css}
      transform-origin: center center;
    }}
    .karaoke-pill {{
      position: absolute;
      left: 0;
      top: 0;
      z-index: 0;
      pointer-events: none;
      opacity: 0;
      border-radius: {int(round(style.active_word_pill_radius * scale_factor))}px;
      background-color: {style.active_word_pill_color};
    }}
    .w-tok {{
      position: relative;
      z-index: 1;
      display: inline-block;
    }}
    .orphan-pair {{
      position: static;
      display: inline-flex;
      align-items: center;
      gap: 0.35em;
      white-space: nowrap;
    }}
  </style>
</head>
<body>
  <div id="stage">
    <div id="caption-wrap"></div>
  </div>
  <script>
    const CFG = {style_json};
    const NUMBER_TOKEN_RE = /^\\d+([.,]\\d+)?(%|zł|€|\\$|k|m|gb|mb|px|ms|s|h|r)?$/i;
    function isNumToken(w) {{
      const s = String(w || '').trim().replace(/^[^\\p{{L}}\\p{{N}}€$]+|[^\\p{{L}}\\p{{N}}€$%]+$/gu, '');
      return Boolean(s && NUMBER_TOKEN_RE.test(s));
    }}
    window.renderFrame = function(frame) {{
      const el = document.getElementById('caption-wrap');
      if (!frame || !frame.words || frame.words.length === 0 || frame.opacity <= 0.01) {{
        el.style.opacity = '0';
        el.innerHTML = '';
        return;
      }}
      el.style.opacity = String(frame.opacity);
      el.style.filter = frame.blur > 0 ? `blur(${{frame.blur}}px)` : 'none';
      el.style.clipPath = frame.clip_path && frame.clip_path !== 'none' ? frame.clip_path : 'none';
      const lsEm = typeof frame.letter_spacing_em === 'number' ? frame.letter_spacing_em : CFG.baseTracking;
      el.style.letterSpacing = `${{lsEm.toFixed(3)}}em`;

      const txParts = ['translate(-50%, -50%)'];
      if (frame.rotate_x_deg) txParts.push(`perspective(600px) rotateX(${{frame.rotate_x_deg}}deg)`);
      if (frame.offset_x) txParts.push(`translateX(${{frame.offset_x}}px)`);
      const oyCss = frame.offset_y_pct
        ? `calc(${{frame.offset_y || 0}}px + ${{frame.offset_y_pct}}%)`
        : `${{frame.offset_y || 0}}px`;
      if (frame.offset_y || frame.offset_y_pct) txParts.push(`translateY(${{oyCss}})`);
      if (frame.rotate_deg) txParts.push(`rotate(${{frame.rotate_deg}}deg)`);
      if (frame.skew_x_deg) txParts.push(`skewX(${{frame.skew_x_deg}}deg)`);
      if (frame.scale !== undefined && frame.scale !== 1) txParts.push(`scale(${{frame.scale}})`);
      if (frame.scale_y !== undefined && frame.scale_y !== 1) txParts.push(`scaleY(${{frame.scale_y}})`);
      el.style.transform = txParts.join(' ');

      const words = frame.words;
      const inProg = typeof frame.in_prog === 'number' ? frame.in_prog : 1.0;
      const tokensHtml = words.map((word, idx) => {{
        const isActive = idx === frame.active_idx;
        const isUpcoming = CFG.dimUpcoming && frame.active_idx >= 0 && idx > frame.active_idx;
        const dimOpacityCss = isUpcoming ? `opacity: ${{CFG.dimOpacity}};` : 'opacity: 1;';
        const tiltDeg = (isActive && CFG.activeWordTilt) ? (idx % 2 === 0 ? -2 : 2) : 0;

        const parts = String(word).split(/[\\u00A0\\s]+/).filter(Boolean);
        if (parts.length > 1) {{
          const scVal = isActive ? CFG.activeScale : 1;
          const extraMargin = (isActive && scVal > 1.0) ? `margin-inline: ${{((scVal - 1.0) * 0.55).toFixed(3)}}em;` : '';
          let staggerStyle = '';
          if (CFG.wordStagger && inProg < 1.0) {{
            const wp = Math.max(0, Math.min(1, (inProg - idx * 0.14) / 0.55));
            const wy = (1 - wp) * 14;
            staggerStyle = `opacity: ${{(isUpcoming ? wp * CFG.dimOpacity : wp).toFixed(3)}}; transform: translateY(${{wy.toFixed(1)}}px) scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
          }} else {{
            staggerStyle = `${{dimOpacityCss}} transform: scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
          }}
          const inner = parts.map((p) => {{
            const numPart = !isActive && CFG.smartHighlightNumbers && isNumToken(p);
            const pColor = isActive
              ? `color: ${{CFG.activeColor}}; -webkit-background-clip: border-box; background-image: none;`
              : (numPart
                ? `color: ${{CFG.numberColor}}; -webkit-background-clip: border-box; background-image: none; display: inline-block; transform: scale(${{CFG.numberScale}});`
                : (CFG.gradientMode ? CFG.gradientCss : `color: ${{CFG.baseColor}};`));
            const ep = p.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
            return `<span style="${{pColor}}">${{ep}}</span>`;
          }}).join('');
          return `<span class="w-tok orphan-pair" data-word-idx="${{idx}}" style="${{extraMargin}} ${{staggerStyle}}">${{inner}}</span>`;
        }}

        const isNumSingle = !isActive && CFG.smartHighlightNumbers && isNumToken(word);
        const colorStyle = isActive
          ? `color: ${{CFG.activeColor}}; -webkit-background-clip: border-box; background-image: none;`
          : (isNumSingle
            ? `color: ${{CFG.numberColor}}; -webkit-background-clip: border-box; background-image: none;`
            : (CFG.gradientMode ? CFG.gradientCss : `color: ${{CFG.baseColor}};`));
        const scVal = isActive ? CFG.activeScale : (isNumSingle ? CFG.numberScale : 1);
        const extraMargin = (scVal > 1.0) ? `margin-inline: ${{((scVal - 1.0) * 0.55).toFixed(3)}}em;` : '';
        let staggerStyle = '';
        if (CFG.wordStagger && inProg < 1.0) {{
          const wp = Math.max(0, Math.min(1, (inProg - idx * 0.14) / 0.55));
          const wy = (1 - wp) * 14;
          staggerStyle = `opacity: ${{(isUpcoming ? wp * CFG.dimOpacity : wp).toFixed(3)}}; transform: translateY(${{wy.toFixed(1)}}px) scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
        }} else {{
          staggerStyle = `${{dimOpacityCss}} transform: scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
        }}
        const esc = String(word).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        return `<span class="w-tok" data-word-idx="${{idx}}" style="${{colorStyle}} ${{extraMargin}} ${{staggerStyle}}">${{esc}}</span>`;
      }}).join('');

      el.innerHTML = `<span class="karaoke-pill"></span>` + tokensHtml;

      const pill = el.querySelector('.karaoke-pill');
      if (pill && CFG.activePill && frame.active_idx >= 0) {{
        const activeEl = el.querySelector(`.w-tok[data-word-idx="${{frame.active_idx}}"]`);
        if (activeEl) {{
          pill.style.opacity = '1';
          pill.style.left = `${{activeEl.offsetLeft - CFG.pillPadX}}px`;
          pill.style.top = `${{activeEl.offsetTop - CFG.pillPadY}}px`;
          pill.style.width = `${{activeEl.offsetWidth + CFG.pillPadX * 2}}px`;
          pill.style.height = `${{activeEl.offsetHeight + CFG.pillPadY * 2}}px`;
          pill.style.backgroundColor = CFG.pillColor;
          pill.style.borderRadius = `${{CFG.pillRadius}}px`;
        }}
      }}
    }};
  </script>
</body>
</html>"""
