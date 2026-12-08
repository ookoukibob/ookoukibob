from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageOps

from ascii_image import gui
from ascii_image.gui import ASCIIImageApp
from ascii_image.core import _render_rows


def main(source_path: str) -> None:
    source = Path(source_path)
    if not source.is_file():
        raise SystemExit(f"Missing source GIF: {source}")

    output = Path("assets/kangel-ascii.gif")
    output.parent.mkdir(parents=True, exist_ok=True)
    smoke_output = Path("/tmp/ascii-image-gui-export.gif")
    smoke_source = Path("/tmp/kangel-gui-smoke.gif")
    with Image.open(source) as original:
        total = getattr(original, "n_frames", 1)
        sample_step = max(1, round(total / 10))
        smoke_frames, smoke_durations = [], []
        for frame_index in range(0, total, sample_step):
            original.seek(frame_index)
            smoke_frames.append(original.convert("RGBA").copy())
            smoke_durations.append(
                sum(
                    max(1, original.info.get("duration", 80))
                    for _ in range(sample_step)
                )
            )
            if len(smoke_frames) >= 10:
                break
        smoke_frames[0].save(
            smoke_source, save_all=True, append_images=smoke_frames[1:],
            duration=smoke_durations, loop=0, disposal=2
        )

    root = tk.Tk()
    root.withdraw()
    app = ASCIIImageApp(root)
    app.width_var.set(98)

    # Exercise the actual desktop file-open path, not a parallel converter.
    gui.filedialog.askopenfilename = lambda **_kwargs: str(smoke_source)
    app.open_file()
    assert app.kind == "gif", f"GUI classified input as {app.kind!r}"
    assert app.gif_frames_total > 1, "The source is not animated"
    assert app.last_rows and len(app.last_rows) > 10, "GUI did not render a preview"

    glyphs = {char for row in app.last_rows for char, _rgb in row}
    colors = {rgb for row in app.last_rows for _char, rgb in row}
    assert len(glyphs) >= 5, f"Insufficient glyph variation: {len(glyphs)}"
    assert len(colors) >= 64, f"Insufficient color variation: {len(colors)}"

    # Exercise playback scheduling and pause handling in the Tk event loop.
    app.toggle_play()
    assert app.after_id is not None, "GIF playback did not schedule its next frame"
    app.stop_video()

    # Exercise the GUI's own animated-GIF export action at a compact preview width.
    app.width_var.set(56)
    gui.filedialog.asksaveasfilename = lambda **_kwargs: str(smoke_output)
    app.export_gif()
    assert smoke_output.is_file(), "GUI export did not create a GIF"
    with Image.open(smoke_output) as exported:
        assert getattr(exported, "n_frames", 1) > 1, "GUI export is not animated"

    # Build a wide profile banner from the same character-mapping engine.
    app.width_var.set(98)
    banner_frames: list[Image.Image] = []
    durations: list[int] = []
    with Image.open(source) as animated:
        total = getattr(animated, "n_frames", 1)
        step = max(1, round(total / 22))
        for frame_index in range(0, total, step):
            animated.seek(frame_index)
            duration = animated.info.get("duration", 80) * step
            # A 16:9 crop gives the GitHub profile banner a landscape composition.
            frame = ImageOps.fit(
                animated.convert("RGBA"),
                (16 * 98, 9 * 98),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.46),
            )
            rows = _render_rows(frame, 98, app.charset_var.get(), app.background)
            banner_frames.append(app.rows_to_image(rows).convert("RGB"))
            durations.append(max(40, duration))
            if len(banner_frames) >= 24:
                break

    if len(banner_frames) < 2:
        raise RuntimeError("Not enough frames were rendered for an animated banner")

    # Build one shared palette to reduce color flicker between animation frames.
    frame_width, frame_height = banner_frames[0].size
    palette_sheet = Image.new("RGB", (frame_width, frame_height * len(banner_frames)))
    for index, frame in enumerate(banner_frames):
        palette_sheet.paste(frame, (0, index * frame_height))
    palette = palette_sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    indexed_frames = [frame.quantize(palette=palette) for frame in banner_frames]

    indexed_frames[0].save(
        output,
        format="GIF",
        save_all=True,
        append_images=indexed_frames[1:],
        duration=durations,
        loop=0,
        optimize=False,
        disposal=2,
    )

    with Image.open(output) as result:
        frame_count = getattr(result, "n_frames", 1)
        dimensions = result.size
        assert frame_count >= 2
        assert dimensions[0] >= 650, f"Banner too narrow: {dimensions}"

    app.close()
    print(
        f"GUI smoke test passed: {app.gif_frames_total} source frames, "
        f"{len(glyphs)} glyphs, {len(colors)} RGB colors. "
        f"Exported {frame_count} banner frames at {dimensions[0]}x{dimensions[1]} "
        f"({output.stat().st_size:,} bytes)."
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: build_kangel_banner.py SOURCE.gif")
    main(sys.argv[1])

# Trigger the initial profile-banner build.
