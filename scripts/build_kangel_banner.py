from __future__ import annotations

import faulthandler
import sys
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

from ascii_image import gui
from ascii_image.core import _render_rows
from ascii_image.gui import ASCIIImageApp


# A longer dark-to-light ramp preserves more tonal steps than the GUI's
# compact default ramp. Keep it ASCII-only for predictable monospace output.
BANNER_CHARSET = "@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\\\|()1{}[]?-_+~<>i!lI;:,\\\"^\x60'. "
BANNER_COLUMNS = 160


def sampled_gif(source: Path, target: Path, max_frames: int) -> None:
    frames, durations = [], []
    with Image.open(source) as animated:
        total = getattr(animated, "n_frames", 1)
        step = max(1, (total + max_frames - 1) // max_frames)
        for index in range(0, total, step):
            animated.seek(index)
            frames.append(animated.convert("RGBA").copy())
            durations.append(max(40, animated.info.get("duration", 80) * step))
            if len(frames) >= max_frames:
                break
    if len(frames) < 2:
        raise RuntimeError("The source animation has fewer than two frames")
    frames[0].save(
        target, format="GIF", save_all=True, append_images=frames[1:],
        duration=durations, loop=0, disposal=2
    )


def main(source_path: str) -> None:
    faulthandler.dump_traceback_later(60, repeat=True)
    source = Path(source_path)
    if not source.is_file():
        raise SystemExit(f"Missing source GIF: {source}")

    output = Path("assets/kangel-ascii.gif")
    output.parent.mkdir(parents=True, exist_ok=True)
    smoke_source = Path("/tmp/kangel-gui-smoke.gif")
    smoke_output = Path("/tmp/ascii-image-gui-export.gif")
    sampled_gif(source, smoke_source, max_frames=4)

    # Exercise the actual Tk desktop application's import, preview, playback,
    # pause and export actions under a virtual display.
    root = tk.Tk()
    root.withdraw()
    app = ASCIIImageApp(root)
    def fail_dialog(title, message):
        raise RuntimeError(f"{title}: {message}")
    gui.messagebox.showerror = fail_dialog
    gui.messagebox.showinfo = fail_dialog
    app.width_var.set(32)
    gui.filedialog.askopenfilename = lambda **_kwargs: str(smoke_source)
    app.open_file()
    assert app.kind == "gif"
    assert app.gif_frames_total >= 2
    assert app.last_rows and len(app.last_rows) > 5
    glyphs = {char for row in app.last_rows for char, _rgb in row}
    colors = {rgb for row in app.last_rows for _char, rgb in row}
    assert len(glyphs) >= 5
    assert len(colors) >= 32

    app.toggle_play()
    assert app.after_id is not None
    app.stop_video()

    gui.filedialog.asksaveasfilename = lambda **_kwargs: str(smoke_output)
    app.export_gif()
    assert smoke_output.is_file()
    with Image.open(smoke_output) as exported:
        gui_export_frames = getattr(exported, "n_frames", 1)
        assert gui_export_frames >= 2

    # Render a higher-resolution profile banner. The source is enhanced before
    # character mapping so dark hair/clothes retain separation and skin/highlights
    # remain readable. Fixed adjustments across frames avoid brightness pumping.
    banner_frames: list[Image.Image] = []
    durations: list[int] = []
    with Image.open(source) as animated:
        total = getattr(animated, "n_frames", 1)
        step = max(1, (total + 7) // 8)
        for frame_index in range(0, total, step):
            animated.seek(frame_index)
            duration = max(40, animated.info.get("duration", 80) * step)
            frame = ImageOps.fit(
                animated.convert("RGBA"),
                (16 * BANNER_COLUMNS, 9 * BANNER_COLUMNS),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.46),
            )
            # Lift shadow detail, increase midtone separation, then restore
            # color intensity. Apply identical settings to every frame.
            frame = ImageEnhance.Brightness(frame).enhance(1.16)
            frame = ImageEnhance.Contrast(frame).enhance(1.18)
            frame = ImageEnhance.Color(frame).enhance(1.14)
            frame = ImageEnhance.Sharpness(frame).enhance(1.35)
            gamma = 0.88
            lut = [round(255 * ((value / 255) ** gamma)) for value in range(256)]
            frame = frame.point(lut * 3)
            rows = _render_rows(frame, BANNER_COLUMNS, BANNER_CHARSET, app.background)
            banner_frames.append(app.rows_to_image(rows).convert("RGB"))
            durations.append(duration)
            if len(banner_frames) >= 8:
                break

    if len(banner_frames) < 2:
        raise RuntimeError("Not enough frames were rendered for an animated banner")

    # One shared palette prevents frame-to-frame palette flicker.
    frame_width, frame_height = banner_frames[0].size
    palette_sheet = Image.new("RGB", (frame_width, frame_height * len(banner_frames)))
    for index, frame in enumerate(banner_frames):
        palette_sheet.paste(frame, (0, index * frame_height))
    palette = palette_sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    indexed_frames = [frame.quantize(palette=palette) for frame in banner_frames]
    indexed_frames[0].save(
        output, format="GIF", save_all=True, append_images=indexed_frames[1:],
        duration=durations, loop=0, optimize=False, disposal=2
    )

    with Image.open(output) as result:
        banner_count = getattr(result, "n_frames", 1)
        dimensions = result.size
        assert banner_count >= 2
        assert dimensions[0] >= 1100

    app.close()
    faulthandler.cancel_dump_traceback_later()
    print(
        f"GUI smoke test passed: {app.gif_frames_total} GIF frames imported; "
        f"{len(glyphs)} glyphs and {len(colors)} source colors; "
        f"GUI export={gui_export_frames} frames; "
        f"banner={banner_count} frames at {dimensions[0]}x{dimensions[1]} "
        f"({output.stat().st_size:,} bytes)."
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: build_kangel_banner.py SOURCE.gif")
    main(sys.argv[1])
