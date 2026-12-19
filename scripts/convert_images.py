#!/usr/bin/env python3
"""Convert master source artwork from development.kanso/images/ into Kodi-compliant PNGs."""

import os
import sys
from PIL import Image

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _workspace import resolve_workspace_root  # noqa: E402

KANSO_ROOT = str(resolve_workspace_root())
DEV_ROOT = os.path.join(KANSO_ROOT, "development.kanso")
IMG_SRC = os.path.join(DEV_ROOT, "images")


def save_quantized_png(src_name: str, dest_paths: list[str], size: tuple[int, int]) -> None:
    im = Image.open(os.path.join(IMG_SRC, src_name)).convert("RGB")
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    q = im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    for dp in dest_paths:
        os.makedirs(os.path.dirname(dp), exist_ok=True)
        q.save(dp, format="PNG", optimize=True)
        print(f"Wrote {os.path.relpath(dp, KANSO_ROOT)} ({os.path.getsize(dp):,} bytes)")


def save_rgba_png(src_name: str, dest_paths: list[str], size: tuple[int, int]) -> None:
    im = Image.open(os.path.join(IMG_SRC, src_name)).convert("RGBA")
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    for dp in dest_paths:
        os.makedirs(os.path.dirname(dp), exist_ok=True)
        im.save(dp, format="PNG", optimize=True)
        print(f"Wrote {os.path.relpath(dp, KANSO_ROOT)} ({os.path.getsize(dp):,} bytes)")


def main() -> int:
    quad = ("plugin.video.kanso", "service.kanso", "context.kanso", "service.subtitles.kanso")

    save_quantized_png("icon_play.jpeg", [os.path.join(KANSO_ROOT, "plugin.video.kanso", "icon.png")], (256, 256))
    save_quantized_png("icon_menu.jpeg", [os.path.join(KANSO_ROOT, "context.kanso", "icon.png")], (256, 256))
    save_quantized_png(
        "icon_repo.jpeg",
        [os.path.join(KANSO_ROOT, "repository.kanso", "repo", "repository.kanso", "icon.png")],
        (256, 256),
    )
    save_quantized_png(
        "icon_service.jpeg",
        [
            os.path.join(KANSO_ROOT, "service.kanso", "icon.png"),
            os.path.join(KANSO_ROOT, "service.kanso.flaresolverr", "icon.png"),
            os.path.join(KANSO_ROOT, "service.kanso.megacloud", "icon.png"),
        ],
        (256, 256),
    )
    save_quantized_png(
        "icon_subtitle.jpeg",
        [os.path.join(KANSO_ROOT, "service.subtitles.kanso", "icon.png")],
        (256, 256),
    )

    save_quantized_png(
        "fanart.jpeg",
        [os.path.join(KANSO_ROOT, r, "fanart.png") for r in quad]
        + [os.path.join(KANSO_ROOT, "plugin.video.kanso", "resources", "skins", "Default", "media", "fanart.png")],
        (1024, 576),
    )
    save_quantized_png(
        "poster.jpeg",
        [os.path.join(KANSO_ROOT, r, "poster.png") for r in quad],
        (500, 745),
    )
    save_rgba_png(
        "logo_transparent.png",
        [os.path.join(KANSO_ROOT, r, "logo.png") for r in quad]
        + [os.path.join(KANSO_ROOT, "repository.kanso", "repo", "repository.kanso", "logo.png")],
        (800, 294),
    )
    save_rgba_png(
        "logo_transparent.png",
        [os.path.join(KANSO_ROOT, "plugin.video.kanso", "resources", "images", "kanso-logo-large.png")],
        (1024, 377),
    )
    save_rgba_png(
        "logo_transparent.png",
        [
            os.path.join(KANSO_ROOT, "plugin.video.kanso", "resources", "images", "kanso-logo.png"),
            os.path.join(KANSO_ROOT, "plugin.video.kanso", "resources", "skins", "Default", "media", "common", "kanso-logo.png"),
        ],
        (512, 188),
    )
    save_rgba_png(
        "logo_transparent.png",
        [
            os.path.join(KANSO_ROOT, "plugin.video.kanso", "resources", "images", "kanso-logo-small.png"),
            os.path.join(KANSO_ROOT, "plugin.video.kanso", "resources", "skins", "Default", "media", "common", "kanso-logo-small.png"),
        ],
        (300, 110),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
