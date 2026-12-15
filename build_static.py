"""
Cel pliku:
    Generator statycznych plików HTML (`public/index.html`, `public/login.html`)
    z szablonów Jinja2 dla natychmiastowego serwowania z Edge CDN Vercela (< 80 ms).

Format danych wejściowych:
    Szablony `templates/index.html`, `templates/login.html` oraz `templates/partials/*.html`.

Format danych wyjściowych:
    Złożone pliki statyczne `public/index.html` oraz `public/login.html`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

from config_loader import PROJECT_ROOT


def build_static_shells() -> list[Path]:
    templates_dir = PROJECT_ROOT / "templates"
    public_dir = PROJECT_ROOT / "public"
    public_dir.mkdir(parents=True, exist_ok=True)

    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )

    generated: list[Path] = []
    for name in ("login.html", "index.html"):
        tpl = env.get_template(name)
        html = tpl.render(current_user=None)
        out_path = public_dir / name
        out_path.write_text(html, encoding="utf-8")
        generated.append(out_path)
    return generated


if __name__ == "__main__":
    files = build_static_shells()
    for p in files:
        print(f"Generated: {p} ({p.stat().st_size} B)")
