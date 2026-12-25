"""Smart file inspector, compressor, and converter for MediaPress Web API."""

from __future__ import annotations

import json
import mimetypes
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".avif"}
VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".flv", ".wmv"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma"}

MAX_PDF_IMAGE_BYTES = 5 * 1024 * 1024   # 5 MB
MAX_VIDEO_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB


def format_size(num_bytes: int) -> str:
    """Format byte count into human-readable string."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"


def max_bytes_for_category(category: str) -> int | None:
    """Return max allowed byte limit for a detected category."""
    if category in ("pdf", "image"):
        return MAX_PDF_IMAGE_BYTES
    if category in ("video", "audio"):
        return MAX_VIDEO_AUDIO_BYTES
    return None


def detect_magic_category(path: Path) -> str | None:
    """Detect file category from magic bytes."""
    try:
        with path.open("rb") as f:
            head = f.read(32)
    except OSError:
        return None

    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff"):
        return "image"
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a") or head.startswith(b"BM"):
        return "image"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio"
    if head.startswith(b"fLaC") or head.startswith(b"ID3") or (
        len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0
    ):
        return "audio"
    if head.startswith(b"OggS"):
        return "audio"
    return None


def probe_media(path: Path) -> dict[str, Any]:
    """Run ffprobe to inspect streams and container metadata."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {}
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        return json.loads(proc.stdout)
    except Exception:
        return {}


def inspect_file(path: Path, original_name: str) -> dict[str, Any]:
    """Inspect an uploaded file and return smart category, metadata, and size-limit check."""
    size = path.stat().st_size if path.exists() else 0
    ext = Path(original_name).suffix.lower() or path.suffix.lower()
    mime, _ = mimetypes.guess_type(original_name)
    category = detect_magic_category(path)

    if category is None:
        if ext in PDF_EXTS or mime == "application/pdf":
            category = "pdf"
        elif ext in IMAGE_EXTS or (mime and mime.startswith("image/")):
            category = "image"
        elif ext in VIDEO_EXTS or (mime and mime.startswith("video/")):
            category = "video"
        elif ext in AUDIO_EXTS or (mime and mime.startswith("audio/")):
            category = "audio"

    has_audio = category == "audio"
    details_parts: list[str] = []

    if category in ("video", "audio", "image", None):
        probe = probe_media(path)
        streams = probe.get("streams", [])
        fmt = probe.get("format", {})
        has_video = any(s.get("codec_type") == "video" for s in streams)
        stream_has_audio = any(s.get("codec_type") == "audio" for s in streams)

        if category == "video":
            has_audio = stream_has_audio
        elif category is None:
            if has_video and ext not in IMAGE_EXTS:
                category = "video"
                has_audio = stream_has_audio
            elif stream_has_audio:
                category = "audio"
                has_audio = True

        for s in streams:
            if s.get("codec_type") == "video" and s.get("width") and s.get("height"):
                details_parts.append(f"{s['width']}×{s['height']}")
                break

        dur_raw = fmt.get("duration")
        if dur_raw and category in ("video", "audio"):
            try:
                sec = int(float(dur_raw))
                mins, secs = divmod(sec, 60)
                hrs, mins = divmod(mins, 60)
                details_parts.append(
                    f"{hrs}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"
                )
            except ValueError:
                pass

    if category is None:
        category = "unknown"

    limit_bytes = max_bytes_for_category(category)
    max_mb = int(limit_bytes / (1024 * 1024)) if limit_bytes is not None else None
    limit_exceeded = bool(limit_bytes is not None and size > limit_bytes)
    limit_error = ""
    if limit_exceeded and max_mb is not None:
        label = "PDF/Gambar" if category in ("pdf", "image") else "Video/Audio"
        limit_error = f"Melebihi batas ukuran {label} ({max_mb} MB)"

    return {
        "stored_name": path.name,
        "name": original_name,
        "ext": ext,
        "mime": mime or "",
        "category": category,
        "has_audio": has_audio,
        "size": size,
        "size_human": format_size(size),
        "max_mb": max_mb,
        "limit_exceeded": limit_exceeded,
        "limit_error": limit_error,
        "details": " • ".join(details_parts) if details_parts else (ext.lstrip(".").upper() or "FILE"),
    }


def make_output_path(out_dir: Path, original_name: str, suffix: str, new_ext: str) -> Path:
    """Create a collision-free output path inside out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(original_name).stem or "output"
    ext = new_ext if new_ext.startswith(".") else f".{new_ext}"
    candidate = out_dir / f"{stem}{suffix}{ext}"
    idx = 1
    while candidate.exists():
        candidate = out_dir / f"{stem}{suffix}_{idx}{ext}"
        idx += 1
    return candidate


def compress_pdf(inp: Path, out: Path, opts: dict[str, Any]) -> tuple[bool, str]:
    gs = shutil.which("gs")
    if not gs:
        return False, "Ghostscript (gs) tidak tersedia"
    preset = opts.get("pdf_preset", "ebook")
    if preset not in ("screen", "ebook", "printer", "prepress"):
        preset = "ebook"
    cmd = [
        gs,
        "-sDEVICE=pdfwrite",
        "-dCompatibilityLevel=1.4",
        f"-dPDFSETTINGS=/{preset}",
        "-dNOPAUSE",
        "-dQUIET",
        "-dBATCH",
        f"-sOutputFile={out}",
        str(inp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr.strip() or "Gagal mengompres PDF"
    return True, ""


def convert_pdf_to_jpg(inp: Path, out_dir: Path, original_name: str, dpi: int) -> tuple[bool, list[Path], str]:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        return False, [], "pdftoppm tidak tersedia"

    dpi = max(72, min(600, int(dpi)))
    stem = Path(original_name).stem or "document"
    base_prefix = f"{stem}_page"
    prefix_path = out_dir / base_prefix
    idx = 1
    while any(out_dir.glob(f"{prefix_path.name}-*.jpg")):
        prefix_path = out_dir / f"{base_prefix}_{idx}"
        idx += 1

    cmd = [
        pdftoppm,
        "-jpeg",
        "-r",
        str(dpi),
        str(inp),
        str(prefix_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, [], proc.stderr.strip() or "Gagal mengonversi PDF ke JPG"

    generated = sorted(out_dir.glob(f"{prefix_path.name}-*.jpg"))
    if not generated:
        return False, [], "Tidak ada halaman JPG yang dihasilkan"
    return True, generated, ""


def convert_image_format(inp: Path, out: Path) -> tuple[bool, str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg tidak tersedia"

    out_ext = out.suffix.lower()
    cmd = [ffmpeg, "-y", "-i", str(inp), "-frames:v", "1"]
    if out_ext == ".webp":
        cmd += ["-c:v", "libwebp", "-quality", "90"]
    elif out_ext in (".jpg", ".jpeg"):
        cmd += ["-q:v", "2"]
    elif out_ext == ".png":
        cmd += ["-compression_level", "6"]

    cmd.append(str(out))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr.strip()[-300:] or "Gagal mengonversi format gambar"
    return True, ""


def convert_video_format(inp: Path, out: Path, target_fmt: str) -> tuple[bool, str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg tidak tersedia"

    fmt = target_fmt.lower().lstrip(".")
    even_filter = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    cmd = [ffmpeg, "-y", "-i", str(inp)]
    if fmt == "webm":
        cmd += ["-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0", "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "160k"]
    elif fmt == "avi":
        cmd += ["-vf", even_filter, "-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p", "-c:a", "libmp3lame", "-b:a", "192k"]
    elif fmt == "gif":
        cmd += ["-vf", "fps=12,scale='min(480,iw)':-1:flags=lanczos", "-loop", "0"]
    elif fmt == "mkv":
        cmd += ["-vf", even_filter, "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"]
    elif fmt == "mov":
        cmd += ["-vf", even_filter, "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    else:
        cmd += ["-vf", even_filter, "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]

    cmd.append(str(out))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr.strip()[-300:] or "Gagal mengonversi format video"
    return True, ""


def compress_image(inp: Path, out: Path, opts: dict[str, Any]) -> tuple[bool, str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg tidak tersedia"

    quality = max(10, min(100, int(opts.get("image_quality", 80))))
    max_width = int(opts.get("image_max_width", 0))
    out_ext = out.suffix.lower()

    cmd = [ffmpeg, "-y", "-i", str(inp)]
    if max_width > 0:
        cmd += ["-vf", f"scale='min({max_width},iw)':-2"]

    if out_ext == ".webp":
        cmd += ["-c:v", "libwebp", "-quality", str(quality)]
    elif out_ext in (".jpg", ".jpeg"):
        qv = max(2, min(28, round(2 + (100 - quality) * 26 / 90)))
        cmd += ["-q:v", str(qv)]
    elif out_ext == ".png":
        cmd += ["-compression_level", "9"]

    cmd.append(str(out))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr.strip()[-300:] or "Gagal mengompres gambar"
    return True, ""


def convert_images_to_pdf(image_paths: list[Path], out: Path) -> tuple[bool, str]:
    rgb_images: list[Image.Image] = []
    try:
        for p in image_paths:
            with Image.open(p) as img:
                if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    rgba = img.convert("RGBA")
                    bg.paste(rgba, mask=rgba.split()[3])
                    rgb_images.append(bg)
                else:
                    rgb_images.append(img.convert("RGB"))
        if not rgb_images:
            return False, "Tidak ada gambar valid untuk dikonversi ke PDF"
        first, *rest = rgb_images
        first.save(out, "PDF", resolution=150.0, save_all=True, append_images=rest)
        return True, ""
    except Exception as exc:
        return False, f"Gagal mengonversi gambar ke PDF: {exc}"
    finally:
        for im in rgb_images:
            im.close()


def compress_video(inp: Path, out: Path, opts: dict[str, Any]) -> tuple[bool, str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg tidak tersedia"

    crf = max(16, min(36, int(opts.get("video_crf", 23))))
    max_height = int(opts.get("video_max_height", 0))
    vfmt = opts.get("video_format", "mp4")

    cmd = [ffmpeg, "-y", "-i", str(inp)]
    if max_height > 0:
        cmd += ["-vf", f"scale=-2:'min({max_height},trunc(ih/2)*2)'"]
    else:
        cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]

    if vfmt == "webm":
        cmd += [
            "-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0", "-pix_fmt", "yuv420p",
            "-c:a", "libopus", "-b:a", "128k",
        ]
    else:
        cmd += [
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        ]

    cmd.append(str(out))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr.strip()[-300:] or "Gagal mengompres video"
    return True, ""


def encode_audio(inp: Path, out: Path, afmt: str, bitrate: int) -> tuple[bool, str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg tidak tersedia"

    codec_map = {
        "mp3": "libmp3lame",
        "m4a": "aac",
        "opus": "libopus",
        "ogg": "libvorbis",
    }
    codec = codec_map.get(afmt, "libmp3lame")

    cmd = [
        ffmpeg, "-y", "-i", str(inp),
        "-vn", "-c:a", codec, "-b:a", f"{int(bitrate)}k",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr.strip()[-300:] or "Gagal memproses audio"
    return True, ""


def build_compress_result(
    job_id: str,
    action_label: str,
    orig_name: str,
    out: Path,
    orig_size: int,
    ok: bool,
    err: str,
) -> dict[str, Any]:
    if ok and out.exists():
        new_size = out.stat().st_size
        saved_pct = round((1 - (new_size / orig_size)) * 100) if orig_size > 0 else 0
        return {
            "action_label": action_label,
            "name": orig_name,
            "output_name": out.name,
            "orig_size": orig_size,
            "new_size": new_size,
            "saved_pct": saved_pct,
            "detail_text": f"{format_size(orig_size)} → {format_size(new_size)}",
            "download_url": f"/api/download/{job_id}/{out.name}",
            "ok": True,
            "error": "",
        }
    if out.exists():
        out.unlink(missing_ok=True)
    return {
        "action_label": action_label,
        "name": orig_name,
        "output_name": orig_name,
        "saved_pct": None,
        "detail_text": "",
        "download_url": "",
        "ok": False,
        "error": err or "Proses gagal",
    }


def process_job(
    job_id: str,
    input_dir: Path,
    output_dir: Path,
    files_meta: list[dict[str, Any]],
    opts: dict[str, Any],
) -> tuple[list[dict[str, Any]], str]:
    """Execute all checked compression and conversion actions for a job."""
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    generated_files: list[Path] = []
    images_for_pdf: list[tuple[Path, str]] = []

    for meta in files_meta:
        orig_name = meta["name"]
        cat = meta["category"]
        inp = input_dir / meta["stored_name"]

        if meta.get("limit_exceeded"):
            results.append({
                "action_label": "Dilewati",
                "name": orig_name,
                "output_name": orig_name,
                "saved_pct": None,
                "detail_text": "",
                "download_url": "",
                "ok": False,
                "error": meta.get("limit_error") or "Melebihi batas ukuran berkas",
            })
            continue

        if not inp.exists():
            results.append({
                "action_label": "Error",
                "name": orig_name,
                "output_name": orig_name,
                "saved_pct": None,
                "detail_text": "",
                "download_url": "",
                "ok": False,
                "error": "Berkas input tidak ditemukan",
            })
            continue

        orig_size = inp.stat().st_size

        if cat == "pdf":
            if opts.get("do_pdf_compress", True):
                out = make_output_path(output_dir, orig_name, "_compressed", ".pdf")
                ok, err = compress_pdf(inp, out, opts)
                results.append(build_compress_result(job_id, "Kompres PDF", orig_name, out, orig_size, ok, err))
                if ok and out.exists():
                    generated_files.append(out)

            if opts.get("do_pdf_to_jpg", False):
                dpi = int(opts.get("pdf_dpi", 200))
                ok, jpgs, err = convert_pdf_to_jpg(inp, output_dir, orig_name, dpi)
                if ok:
                    generated_files.extend(jpgs)
                    total_jpg_size = sum(p.stat().st_size for p in jpgs)
                    first_jpg = jpgs[0]
                    if len(jpgs) == 1:
                        dl_url = f"/api/download/{job_id}/{first_jpg.name}"
                        out_label = first_jpg.name
                    else:
                        pages_zip = make_output_path(output_dir, orig_name, f"_jpg_{dpi}dpi", ".zip")
                        with zipfile.ZipFile(pages_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                            for jp in jpgs:
                                zf.write(jp, arcname=jp.name)
                        generated_files.append(pages_zip)
                        dl_url = f"/api/download/{job_id}/{pages_zip.name}"
                        out_label = pages_zip.name
                    results.append({
                        "action_label": "PDF → JPG",
                        "name": orig_name,
                        "output_name": out_label,
                        "saved_pct": None,
                        "detail_text": f"{len(jpgs)} halaman JPG ({dpi} dpi) • {format_size(total_jpg_size)}",
                        "download_url": dl_url,
                        "ok": True,
                        "error": "",
                    })
                else:
                    results.append({
                        "action_label": "PDF → JPG",
                        "name": orig_name,
                        "output_name": orig_name,
                        "saved_pct": None,
                        "detail_text": "",
                        "download_url": "",
                        "ok": False,
                        "error": err,
                    })

        elif cat == "image":
            if opts.get("do_image_compress", True):
                img_fmt = opts.get("image_format", "same")
                ext = Path(orig_name).suffix.lower() if img_fmt == "same" else f".{img_fmt}"
                if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                    ext = ".jpg"
                out = make_output_path(output_dir, orig_name, "_compressed", ext)
                ok, err = compress_image(inp, out, opts)
                results.append(build_compress_result(job_id, "Kompres Gambar", orig_name, out, orig_size, ok, err))
                if ok and out.exists():
                    generated_files.append(out)

            if opts.get("do_image_convert", False):
                target_fmt = str(opts.get("image_convert_format", "jpg")).lower().lstrip(".")
                if target_fmt not in ("jpg", "jpeg", "png", "webp", "bmp", "tiff", "gif"):
                    target_fmt = "jpg"
                out = make_output_path(output_dir, orig_name, "_converted", f".{target_fmt}")
                ok, err = convert_image_format(inp, out)
                if ok and out.exists():
                    generated_files.append(out)
                    src_ext = Path(orig_name).suffix.lstrip(".").upper() or "IMG"
                    results.append({
                        "action_label": f"Ubah → {target_fmt.upper()}",
                        "name": orig_name,
                        "output_name": out.name,
                        "saved_pct": None,
                        "detail_text": f"{src_ext} → {target_fmt.upper()} • {format_size(out.stat().st_size)}",
                        "download_url": f"/api/download/{job_id}/{out.name}",
                        "ok": True,
                        "error": "",
                    })
                else:
                    if out.exists():
                        out.unlink(missing_ok=True)
                    results.append({
                        "action_label": f"Ubah → {target_fmt.upper()}",
                        "name": orig_name,
                        "output_name": orig_name,
                        "saved_pct": None,
                        "detail_text": "",
                        "download_url": "",
                        "ok": False,
                        "error": err or "Gagal mengubah format gambar",
                    })

            if opts.get("do_image_to_pdf", False):
                images_for_pdf.append((inp, orig_name))

        elif cat == "video":
            if opts.get("do_video_compress", True):
                vfmt = opts.get("video_format", "mp4")
                ext = ".webm" if vfmt == "webm" else ".mp4"
                out = make_output_path(output_dir, orig_name, "_compressed", ext)
                ok, err = compress_video(inp, out, opts)
                results.append(build_compress_result(job_id, "Kompres Video", orig_name, out, orig_size, ok, err))
                if ok and out.exists():
                    generated_files.append(out)

            if opts.get("do_video_convert", False):
                target_fmt = str(opts.get("video_convert_format", "mp4")).lower().lstrip(".")
                if target_fmt not in ("mp4", "mkv", "webm", "mov", "avi", "gif"):
                    target_fmt = "mp4"
                out = make_output_path(output_dir, orig_name, "_converted", f".{target_fmt}")
                ok, err = convert_video_format(inp, out, target_fmt)
                if ok and out.exists():
                    generated_files.append(out)
                    src_ext = Path(orig_name).suffix.lstrip(".").upper() or "VIDEO"
                    results.append({
                        "action_label": f"Ubah → {target_fmt.upper()}",
                        "name": orig_name,
                        "output_name": out.name,
                        "saved_pct": None,
                        "detail_text": f"{src_ext} → {target_fmt.upper()} • {format_size(out.stat().st_size)}",
                        "download_url": f"/api/download/{job_id}/{out.name}",
                        "ok": True,
                        "error": "",
                    })
                else:
                    if out.exists():
                        out.unlink(missing_ok=True)
                    results.append({
                        "action_label": f"Ubah → {target_fmt.upper()}",
                        "name": orig_name,
                        "output_name": orig_name,
                        "saved_pct": None,
                        "detail_text": "",
                        "download_url": "",
                        "ok": False,
                        "error": err or "Gagal mengubah format video",
                    })

            if opts.get("do_video_to_audio", False):
                if not meta.get("has_audio"):
                    results.append({
                        "action_label": "Video → Audio",
                        "name": orig_name,
                        "output_name": orig_name,
                        "saved_pct": None,
                        "detail_text": "",
                        "download_url": "",
                        "ok": False,
                        "error": "Video tidak memiliki trek audio",
                    })
                else:
                    afmt = opts.get("video_audio_format", "mp3")
                    abitrate = int(opts.get("video_audio_bitrate", 128))
                    ext = f".{afmt}" if afmt in ("mp3", "m4a", "opus", "ogg") else ".mp3"
                    out = make_output_path(output_dir, orig_name, "_audio", ext)
                    ok, err = encode_audio(inp, out, afmt, abitrate)
                    if ok and out.exists():
                        generated_files.append(out)
                        results.append({
                            "action_label": "Video → Audio",
                            "name": orig_name,
                            "output_name": out.name,
                            "saved_pct": None,
                            "detail_text": f"{afmt.upper()} {abitrate} kbps • {format_size(out.stat().st_size)}",
                            "download_url": f"/api/download/{job_id}/{out.name}",
                            "ok": True,
                            "error": "",
                        })
                    else:
                        if out.exists():
                            out.unlink(missing_ok=True)
                        results.append({
                            "action_label": "Video → Audio",
                            "name": orig_name,
                            "output_name": orig_name,
                            "saved_pct": None,
                            "detail_text": "",
                            "download_url": "",
                            "ok": False,
                            "error": err or "Gagal mengekstrak audio",
                        })

        elif cat == "audio":
            if opts.get("do_audio_compress", True):
                afmt = opts.get("audio_format", "mp3")
                abitrate = int(opts.get("audio_bitrate", 128))
                ext = f".{afmt}" if afmt in ("mp3", "m4a", "opus", "ogg") else ".mp3"
                out = make_output_path(output_dir, orig_name, "_compressed", ext)
                ok, err = encode_audio(inp, out, afmt, abitrate)
                results.append(build_compress_result(job_id, "Kompres Audio", orig_name, out, orig_size, ok, err))
                if ok and out.exists():
                    generated_files.append(out)

        else:
            results.append({
                "action_label": "Tidak didukung",
                "name": orig_name,
                "output_name": orig_name,
                "saved_pct": None,
                "detail_text": "",
                "download_url": "",
                "ok": False,
                "error": "Format berkas belum didukung",
            })

    if images_for_pdf:
        pdf_mode = opts.get("image_to_pdf_mode", "merge")
        if pdf_mode == "separate" or len(images_for_pdf) == 1:
            for img_p, orig_name in images_for_pdf:
                out = make_output_path(output_dir, orig_name, "", ".pdf")
                ok, err = convert_images_to_pdf([img_p], out)
                if ok and out.exists():
                    generated_files.append(out)
                    results.append({
                        "action_label": "Gambar → PDF",
                        "name": orig_name,
                        "output_name": out.name,
                        "saved_pct": None,
                        "detail_text": f"1 halaman PDF • {format_size(out.stat().st_size)}",
                        "download_url": f"/api/download/{job_id}/{out.name}",
                        "ok": True,
                        "error": "",
                    })
                else:
                    results.append({
                        "action_label": "Gambar → PDF",
                        "name": orig_name,
                        "output_name": orig_name,
                        "saved_pct": None,
                        "detail_text": "",
                        "download_url": "",
                        "ok": False,
                        "error": err,
                    })
        else:
            first_name = images_for_pdf[0][1]
            out = make_output_path(output_dir, first_name, "_gabungan", ".pdf")
            ok, err = convert_images_to_pdf([p for p, _ in images_for_pdf], out)
            if ok and out.exists():
                generated_files.append(out)
                results.append({
                    "action_label": "Gambar → PDF",
                    "name": f"{len(images_for_pdf)} gambar",
                    "output_name": out.name,
                    "saved_pct": None,
                    "detail_text": f"{len(images_for_pdf)} halaman PDF • {format_size(out.stat().st_size)}",
                    "download_url": f"/api/download/{job_id}/{out.name}",
                    "ok": True,
                    "error": "",
                })
            else:
                results.append({
                    "action_label": "Gambar → PDF",
                    "name": f"{len(images_for_pdf)} gambar",
                    "output_name": out.name,
                    "saved_pct": None,
                    "detail_text": "",
                    "download_url": "",
                    "ok": False,
                    "error": err,
                })

    zip_url = ""
    unique_outputs = [p for p in dict.fromkeys(generated_files) if p.exists()]
    if len(unique_outputs) >= 2:
        bundle_path = output_dir / "bundle.zip"
        with zipfile.ZipFile(bundle_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for fp in unique_outputs:
                if fp.name == "bundle.zip":
                    continue
                zf.write(fp, arcname=fp.name)
        zip_url = f"/api/download/{job_id}/bundle.zip"

    return results, zip_url
