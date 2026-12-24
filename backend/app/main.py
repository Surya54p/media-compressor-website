"""FastAPI server for MediaPress Web — smart media compressor & converter."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.processor import format_size, inspect_file, process_job

TMP_JOBS_DIR = Path(os.environ.get("TMP_JOBS_DIR", "/tmp/mc_web_jobs"))
JOB_TTL_SECONDS = 30 * 60
JOB_ID_RE = re.compile(r"^[a-f0-9]{32}$")

app = FastAPI(title="MediaPress API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def prune_old_jobs() -> None:
    TMP_JOBS_DIR.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for entry in TMP_JOBS_DIR.iterdir():
        if not entry.is_dir():
            continue
        try:
            if now - entry.stat().st_mtime > JOB_TTL_SECONDS:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            pass


def safe_job_dir(job_id: str) -> Path:
    if not JOB_ID_RE.match(job_id):
        raise HTTPException(status_code=400, detail="ID pekerjaan tidak valid.")
    job_dir = (TMP_JOBS_DIR / job_id).resolve()
    if job_dir.parent != TMP_JOBS_DIR.resolve() or not job_dir.exists():
        raise HTTPException(status_code=404, detail="Sesi pekerjaan tidak ditemukan atau sudah kedaluwarsa.")
    return job_dir


class ProcessRequest(BaseModel):
    job_id: str
    options: dict[str, Any] = Field(default_factory=dict)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/inspect")
async def api_inspect(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Tidak ada berkas yang diunggah.")

    prune_old_jobs()
    job_id = uuid.uuid4().hex
    job_dir = TMP_JOBS_DIR / job_id
    input_dir = job_dir / "input"
    output_dir = job_dir / "output"
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    inspected: list[dict[str, Any]] = []
    for idx, up in enumerate(files):
        orig_name = Path(up.filename or f"file_{idx}").name
        ext = Path(orig_name).suffix.lower()
        stored_name = f"{idx:03d}_{uuid.uuid4().hex[:8]}{ext}"
        dest = input_dir / stored_name

        content = await up.read()
        dest.write_bytes(content)
        await up.close()

        meta = inspect_file(dest, orig_name)
        inspected.append(meta)

    meta_path = job_dir / "meta.json"
    meta_path.write_text(json.dumps(inspected, ensure_ascii=False), encoding="utf-8")

    categories: list[str] = []
    any_video_has_audio = False
    valid_count = 0
    oversized_count = 0

    for item in inspected:
        if item.get("limit_exceeded"):
            oversized_count += 1
            continue
        cat = item["category"]
        if cat != "unknown":
            valid_count += 1
            if cat not in categories:
                categories.append(cat)
            if cat == "video" and item.get("has_audio"):
                any_video_has_audio = True

    total_size = sum(f["size"] for f in inspected)
    primary = categories[0] if len(categories) == 1 else ("mixed" if len(categories) > 1 else "unknown")

    return {
        "job_id": job_id,
        "files": inspected,
        "summary": {
            "count": len(inspected),
            "valid_count": valid_count,
            "oversized_count": oversized_count,
            "categories": categories,
            "primary_category": primary,
            "any_video_has_audio": any_video_has_audio,
            "total_size": total_size,
            "total_size_human": format_size(total_size),
        },
    }


@app.post("/api/process")
def api_process(req: ProcessRequest) -> dict[str, Any]:
    job_dir = safe_job_dir(req.job_id)
    meta_path = job_dir / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Metadata pekerjaan tidak ditemukan.")

    files_meta: list[dict[str, Any]] = json.loads(meta_path.read_text(encoding="utf-8"))
    processable = [
        f for f in files_meta
        if not f.get("limit_exceeded") and f.get("category") != "unknown"
    ]
    if not processable:
        all_oversized = all(f.get("limit_exceeded") for f in files_meta)
        raise HTTPException(
            status_code=413 if all_oversized else 400,
            detail="Tidak ada berkas valid yang dapat diproses (periksa batas ukuran: PDF/Gambar maks 5 MB, Video/Audio maks 10 MB)."
            if all_oversized
            else "Tidak ada berkas dengan format yang didukung untuk diproses.",
        )

    input_dir = job_dir / "input"
    output_dir = job_dir / "output"
    results, zip_url = process_job(req.job_id, input_dir, output_dir, files_meta, req.options)

    return {
        "ok": True,
        "job_id": req.job_id,
        "results": results,
        "zip_url": zip_url,
    }


@app.get("/api/download/{job_id}/{filename}")
def api_download(job_id: str, filename: str) -> FileResponse:
    job_dir = safe_job_dir(job_id)
    safe_name = Path(filename).name
    if safe_name != filename or ".." in filename or "/" in filename:
        raise HTTPException(status_code=400, detail="Nama berkas tidak valid.")

    target = (job_dir / "output" / safe_name).resolve()
    if target.parent != (job_dir / "output").resolve() or not target.exists():
        raise HTTPException(status_code=404, detail="Berkas hasil tidak ditemukan.")

    return FileResponse(path=target, filename=safe_name)


@app.delete("/api/jobs/{job_id}")
def api_delete_job(job_id: str) -> dict[str, bool]:
    job_dir = safe_job_dir(job_id)
    shutil.rmtree(job_dir, ignore_errors=True)
    return {"deleted": True}
