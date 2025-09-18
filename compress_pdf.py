#!/usr/bin/env python3

import argparse
import os
import shutil
import subprocess
import sys
from typing import Optional, Tuple

try:
    import pikepdf  # type: ignore
    _HAS_PIKEPDF = True
except Exception:
    _HAS_PIKEPDF = False


def find_ghostscript_executable() -> Optional[str]:
    """Return the path/name of a Ghostscript CLI if found in PATH."""
    candidates = [
        "gswin64c.exe",  # Windows 64-bit
        "gswin32c.exe",  # Windows 32-bit
        "gs",            # Unix-like
    ]
    for name in candidates:
        path = shutil.which(name)
        if path:
            return path
    return None


def compress_with_ghostscript(input_path: str, output_path: str, quality: str, dpi: int, jpegq: Optional[int]) -> None:
    """Compress PDF via Ghostscript using preset quality levels.

    quality: one of [screen, ebook, printer, prepress, default]
    dpi: target DPI for downsampling images
    jpegq: optional JPEG quality (1-100); lower means smaller file
    """
    gs = find_ghostscript_executable()
    if not gs:
        raise RuntimeError("Ghostscript is not installed or not in PATH.")

    quality_map = {
        "screen": "/screen",    # small, lowest quality
        "ebook": "/ebook",      # good for reading, small size
        "printer": "/printer",  # higher quality
        "prepress": "/prepress",# highest quality
        "default": "/default",
    }
    preset = quality_map.get(quality.lower())
    if preset is None:
        raise ValueError(
            f"Invalid quality '{quality}'. Choose from: {', '.join(quality_map.keys())}"
        )

    cmd = [
        gs,
        "-sDEVICE=pdfwrite",
        "-dCompatibilityLevel=1.4",
        f"-dPDFSETTINGS={preset}",
        # Enable downsampling and choose methods
        "-dDetectDuplicateImages=true",
        "-dDownsampleColorImages=true",
        "-dDownsampleGrayImages=true",
        "-dDownsampleMonoImages=true",
        "-dColorImageDownsampleType=/Bicubic",
        "-dGrayImageDownsampleType=/Bicubic",
        "-dMonoImageDownsampleType=/Subsample",
        f"-dColorImageResolution={dpi}",
        f"-dGrayImageResolution={dpi}",
        f"-dMonoImageResolution={dpi}",
        # Encode images as JPEG when appropriate
        "-dAutoFilterColorImages=false",
        "-dAutoFilterGrayImages=false",
        "-dEncodeColorImages=true",
        "-dEncodeGrayImages=true",
        "-dColorImageFilter=/DCTEncode",
        "-dGrayImageFilter=/DCTEncode",
        "-dAutoRotatePages=/None",
        "-dNOPAUSE",
        "-dQUIET",
        "-dBATCH",
        f"-sOutputFile={output_path}",
        input_path,
    ]

    if jpegq is not None:
        cmd.insert(-2, f"-dJPEGQ={jpegq}")  # before -sOutputFile

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0 or not os.path.exists(output_path):
        sys.stderr.write(proc.stderr.decode(errors="ignore"))
        raise RuntimeError("Ghostscript failed to compress the PDF.")


def compress_with_pikepdf(input_path: str, output_path: str) -> None:
    """Compress/optimize PDF using pikepdf (lossless stream/object optimizations)."""
    if not _HAS_PIKEPDF:
        raise RuntimeError("pikepdf is not installed. Install with: pip install pikepdf")

    with pikepdf.open(input_path) as pdf:
        # Try newer pikepdf options, fall back to a simpler save for older versions
        try:
            pdf.save(
                output_path,
                object_stream_mode=getattr(pikepdf, "ObjectStreamMode").generate,
                linearize=False,
                optimize_streams=True,          # may not exist on older versions
                compress_streams=True,          # may not exist on older versions
            )
        except TypeError:
            pdf.save(
                output_path,
                object_stream_mode=getattr(pikepdf, "ObjectStreamMode").generate,
                linearize=False,
            )


def human_size(num_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if num_bytes < 1024.0:
            return f"{num_bytes:3.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} TB"


def pick_paths_via_gui() -> Tuple[str, str]:
    """Open a GUI to pick input PDF and output destination."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        raise RuntimeError("GUI is unavailable. Install Tk or provide CLI paths.") from exc

    root = tk.Tk()
    root.withdraw()

    in_path = filedialog.askopenfilename(
        title="Select PDF to compress",
        filetypes=[("PDF files", "*.pdf")],
    )
    if not in_path:
        raise SystemExit(0)

    base_name, _ = os.path.splitext(os.path.basename(in_path))
    default_out_name = f"{base_name}_compressed.pdf"

    out_path = filedialog.asksaveasfilename(
        title="Save compressed PDF as",
        defaultextension=".pdf",
        initialfile=default_out_name,
        filetypes=[("PDF files", "*.pdf")],
        initialdir=os.path.dirname(in_path),
    )
    if not out_path:
        raise SystemExit(0)

    return in_path, out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Compress PDF files using Ghostscript or pikepdf")
    parser.add_argument("input", nargs="?", help="Path to input PDF (omit to open a file picker)")
    parser.add_argument("-o", "--output", help="Path to output PDF (default: add _compressed)")
    parser.add_argument(
        "-m", "--method", choices=["auto", "ghostscript", "pikepdf"], default="auto",
        help="Compression backend to use"
    )
    parser.add_argument(
        "-q", "--quality", choices=["screen", "ebook", "printer", "prepress", "default"],
        default="ebook", help="Quality preset for Ghostscript"
    )
    parser.add_argument(
        "--dpi", type=int, default=144, help="Target image DPI for Ghostscript downsampling (e.g. 96, 120, 150)"
    )
    parser.add_argument(
        "--jpegq", type=int, default=None, help="JPEG quality 1-100 for Ghostscript (lower = smaller)"
    )
    parser.add_argument(
        "--gui", action="store_true", help="Open dialogs to choose input and output paths"
    )
    args = parser.parse_args()

    input_path: Optional[str]
    output_path: Optional[str]

    if args.gui or args.input is None:
        input_path, output_path = pick_paths_via_gui()
    else:
        input_path = os.path.abspath(args.input)
        if not os.path.exists(input_path):
            print(f"Input file not found: {input_path}", file=sys.stderr)
            sys.exit(1)
        if not input_path.lower().endswith(".pdf"):
            print("Input must be a .pdf file", file=sys.stderr)
            sys.exit(1)

        if args.output:
            output_path = os.path.abspath(args.output)
        else:
            base, ext = os.path.splitext(input_path)
            output_path = f"{base}_compressed{ext}"

    method = args.method
    if method == "auto":
        method = "ghostscript" if find_ghostscript_executable() else ("pikepdf" if _HAS_PIKEPDF else "ghostscript")

    before = os.path.getsize(input_path)

    try:
        if method == "ghostscript":
            compress_with_ghostscript(input_path, output_path, args.quality, args.dpi, args.jpegq)
        elif method == "pikepdf":
            compress_with_pikepdf(input_path, output_path)
        else:
            raise ValueError(f"Unknown method: {method}")
    except Exception as exc:
        print(f"Compression failed: {exc}", file=sys.stderr)
        sys.exit(2)

    after = os.path.getsize(output_path) if os.path.exists(output_path) else 0
    if after:
        reduction = 100.0 * (1.0 - after / before)
        print(f"Input:  {human_size(before)}")
        print(f"Output: {human_size(after)}")
        print(f"Saved:  {reduction:.1f}% -> {output_path}")
    else:
        print("No output file produced.", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
