import React, { useCallback, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  Archive,
  CheckCircle2,
  Download,
  FileAudio,
  FileImage,
  FileText,
  FileVideo,
  File as FileIcon,
  Layers,
  Loader2,
  RefreshCw,
  Upload,
} from "lucide-react";
import type {
  InspectResponse,
  MediaCategory,
  ProcessOptions,
  ProcessResponse,
} from "./types";

const MAX_PDF_IMAGE_BYTES = 5 * 1024 * 1024;
const MAX_VIDEO_AUDIO_BYTES = 10 * 1024 * 1024;

const DEFAULT_OPTIONS: ProcessOptions = {
  do_pdf_compress: true,
  do_pdf_to_jpg: false,
  pdf_preset: "ebook",
  pdf_dpi: 200,

  do_image_compress: true,
  do_image_convert: false,
  do_image_to_pdf: false,
  image_quality: 80,
  image_max_width: 0,
  image_format: "same",
  image_convert_format: "jpg",
  image_to_pdf_mode: "merge",

  do_video_compress: true,
  do_video_convert: false,
  do_video_to_audio: false,
  video_crf: 23,
  video_max_height: 0,
  video_format: "mp4",
  video_convert_format: "mp4",
  video_audio_format: "mp3",
  video_audio_bitrate: 128,

  do_audio_compress: true,
  audio_bitrate: 128,
  audio_format: "mp3",
};

function CategoryIcon({ category, size = 18 }: { category: MediaCategory; size?: number }) {
  switch (category) {
    case "pdf":
      return <FileText size={size} strokeWidth={1.75} />;
    case "image":
      return <FileImage size={size} strokeWidth={1.75} />;
    case "video":
      return <FileVideo size={size} strokeWidth={1.75} />;
    case "audio":
      return <FileAudio size={size} strokeWidth={1.75} />;
    default:
      return <FileIcon size={size} strokeWidth={1.75} />;
  }
}

function categoryLabel(category: MediaCategory): string {
  switch (category) {
    case "pdf":
      return "PDF";
    case "image":
      return "Gambar";
    case "video":
      return "Video";
    case "audio":
      return "Audio";
    default:
      return "Tidak didukung";
  }
}

function guessClientLimit(file: File): { maxBytes: number; label: string } | null {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (
    ext === "pdf" ||
    file.type === "application/pdf" ||
    ["jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff", "gif", "avif"].includes(ext) ||
    file.type.startsWith("image/")
  ) {
    return { maxBytes: MAX_PDF_IMAGE_BYTES, label: "PDF/Gambar maks. 5 MB" };
  }
  if (
    ["mp4", "mkv", "webm", "mov", "avi", "m4v", "flv", "wmv", "mp3", "wav", "flac", "m4a", "aac", "ogg", "opus", "wma"].includes(ext) ||
    file.type.startsWith("video/") ||
    file.type.startsWith("audio/")
  ) {
    return { maxBytes: MAX_VIDEO_AUDIO_BYTES, label: "Video/Audio maks. 10 MB" };
  }
  return null;
}

export default function App() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [inspecting, setInspecting] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");

  const [inspection, setInspection] = useState<InspectResponse | null>(null);
  const [options, setOptions] = useState<ProcessOptions>(DEFAULT_OPTIONS);
  const [result, setResult] = useState<ProcessResponse | null>(null);

  const categories = useMemo(
    () => inspection?.summary.categories ?? [],
    [inspection]
  );

  const hasCategory = useCallback(
    (cat: MediaCategory) => categories.includes(cat),
    [categories]
  );

  const validImageCount = useMemo(
    () =>
      (inspection?.files ?? []).filter(
        (f) => f.category === "image" && !f.limit_exceeded
      ).length,
    [inspection]
  );

  const anyVideoHasAudio = Boolean(inspection?.summary.any_video_has_audio);

  const selectedActionCount = useMemo(() => {
    let n = 0;
    if (hasCategory("pdf")) {
      if (options.do_pdf_compress) n++;
      if (options.do_pdf_to_jpg) n++;
    }
    if (hasCategory("image")) {
      if (options.do_image_compress) n++;
      if (options.do_image_convert) n++;
      if (options.do_image_to_pdf) n++;
    }
    if (hasCategory("video")) {
      if (options.do_video_compress) n++;
      if (options.do_video_convert) n++;
      if (options.do_video_to_audio && anyVideoHasAudio) n++;
    }
    if (hasCategory("audio") && options.do_audio_compress) {
      n++;
    }
    return n;
  }, [hasCategory, options, anyVideoHasAudio]);

  const handleReset = useCallback(() => {
    if (inspection?.job_id) {
      fetch(`/api/jobs/${inspection.job_id}`, { method: "DELETE" }).catch(() => {});
    }
    setInspection(null);
    setResult(null);
    setError("");
    setOptions(DEFAULT_OPTIONS);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }, [inspection]);

  const uploadAndInspect = useCallback(async (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (files.length === 0) return;

    setError("");
    setResult(null);

    const oversizedNames: string[] = [];
    for (const f of files) {
      const lim = guessClientLimit(f);
      if (lim && f.size > lim.maxBytes) {
        oversizedNames.push(`${f.name} (${lim.label})`);
      }
    }

    if (oversizedNames.length === files.length) {
      setError(`Berkas melebihi batas ukuran: ${oversizedNames.join(", ")}.`);
      return;
    }

    const formData = new FormData();
    for (const f of files) {
      formData.append("files", f);
    }

    setInspecting(true);
    try {
      const res = await fetch("/api/inspect", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Gagal membaca berkas.");
      }
      const data: InspectResponse = await res.json();
      setInspection(data);
      if (oversizedNames.length > 0) {
        setError(
          `Sebagian berkas dilewati karena melebihi batas ukuran: ${oversizedNames.join(", ")}.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Terjadi kesalahan saat mengunggah berkas.");
    } finally {
      setInspecting(false);
    }
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setDragging(false);
      if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        uploadAndInspect(e.dataTransfer.files);
      }
    },
    [uploadAndInspect]
  );

  const handleProcess = useCallback(async () => {
    if (!inspection || selectedActionCount === 0) return;
    setError("");
    setProcessing(true);
    try {
      const res = await fetch("/api/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_id: inspection.job_id,
          options: {
            ...options,
            do_video_to_audio: options.do_video_to_audio && anyVideoHasAudio,
          },
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Proses gagal dijalankan.");
      }
      const data: ProcessResponse = await res.json();
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Terjadi kesalahan saat memproses berkas.");
    } finally {
      setProcessing(false);
    }
  }, [inspection, options, selectedActionCount, anyVideoHasAudio]);

  const isEmptyState = !inspection && !inspecting && !result;

  return (
    <div className="page">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            <Layers size={14} strokeWidth={2} />
          </div>
          <span className="brand-name">MediaPress</span>
        </div>
      </header>

      <main className={`container ${isEmptyState ? "centered" : ""}`}>
        {isEmptyState && (
          <section className="intro">
            <h1>Kompres &amp; konversi berkas</h1>
            <p>PDF, gambar, video, dan audio — pilih beberapa hasil sekaligus.</p>
          </section>
        )}

        {error && (
          <div className="alert" role="alert">
            <AlertCircle size={16} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{error}</span>
          </div>
        )}

        <input
          ref={fileInputRef}
          type="file"
          multiple
          hidden
          accept=".pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.gif,.avif,.mp4,.mkv,.webm,.mov,.avi,.m4v,.mp3,.wav,.flac,.m4a,.aac,.ogg,.opus"
          onChange={(e) => {
            if (e.target.files) {
              uploadAndInspect(e.target.files);
            }
          }}
        />

        {/* DROPZONE */}
        {isEmptyState && (
          <div
            className={`dropzone ${dragging ? "dragging" : ""}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
          >
            <Upload size={26} strokeWidth={1.5} className="dropzone-icon" />
            <h2>Tarik berkas ke sini</h2>
            <p className="dropzone-sub">Tipe berkas dikenali otomatis begitu dijatuhkan.</p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={(e) => {
                e.stopPropagation();
                fileInputRef.current?.click();
              }}
            >
              Pilih Berkas
            </button>
            <p className="dropzone-limits">
              PDF &amp; gambar maks. 5 MB · Video &amp; audio maks. 10 MB
            </p>
          </div>
        )}

        {/* INSPECTING */}
        {inspecting && (
          <div className="card">
            <div className="loading-box">
              <Loader2 size={20} strokeWidth={1.75} className="spinner" />
              <span>Membaca berkas…</span>
            </div>
          </div>
        )}

        {/* DETECTED & ACTIONS */}
        {inspection && !inspecting && !result && (
          <>
            <div className="card">
              <div className="card-header">
                <h2 className="card-title">
                  {inspection.summary.count} berkas
                  <span className="pill mono">{inspection.summary.total_size_human}</span>
                </h2>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={handleReset}
                  disabled={processing}
                >
                  <RefreshCw size={14} strokeWidth={1.75} />
                  Ganti berkas
                </button>
              </div>
              <div className="file-list">
                {inspection.files.map((f) => (
                  <div
                    key={f.stored_name}
                    className={`file-row ${f.limit_exceeded ? "exceeded" : ""}`}
                  >
                    <div className="file-main">
                      <div className="file-icon">
                        <CategoryIcon category={f.category} />
                      </div>
                      <div className="file-info">
                        <div className="file-name">{f.name}</div>
                        <div className="file-meta">
                          <span className="mono">{f.size_human}</span>
                          <span>·</span>
                          <span className="mono">{f.details}</span>
                          {f.category === "video" && !f.has_audio && (
                            <>
                              <span>·</span>
                              <span>Tanpa audio</span>
                            </>
                          )}
                        </div>
                      </div>
                    </div>
                    <div>
                      {f.limit_exceeded ? (
                        <span className="pill pill-danger">{f.limit_error}</span>
                      ) : (
                        <span className="pill">{categoryLabel(f.category)}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {inspection.summary.valid_count > 0 && (
              <div className="card">
                <div className="card-header">
                  <h2 className="card-title">Pilih hasil yang diinginkan</h2>
                  <span className="action-summary mono">
                    {selectedActionCount} dipilih
                  </span>
                </div>

                {processing ? (
                  <div className="loading-box">
                    <Loader2 size={20} strokeWidth={1.75} className="spinner" />
                    <span>Memproses {selectedActionCount} tugas…</span>
                  </div>
                ) : (
                  <>
                    <div className="card-body">
                      {/* PDF */}
                      {hasCategory("pdf") && (
                        <div className="action-group">
                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_pdf_compress}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_pdf_compress: e.target.checked,
                                }))
                              }
                            />
                            <span>Kompres PDF</span>
                          </label>
                          {options.do_pdf_compress && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Tingkat kompresi</label>
                                <select
                                  value={options.pdf_preset}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      pdf_preset: e.target.value as ProcessOptions["pdf_preset"],
                                    }))
                                  }
                                >
                                  <option value="screen">Ukuran terkecil (72 dpi)</option>
                                  <option value="ebook">Seimbang (150 dpi)</option>
                                  <option value="printer">Tajam (300 dpi)</option>
                                  <option value="prepress">Kualitas cetak (Prepress)</option>
                                </select>
                              </div>
                            </div>
                          )}

                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_pdf_to_jpg}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_pdf_to_jpg: e.target.checked,
                                }))
                              }
                            />
                            <span>Ubah PDF ke JPG</span>
                          </label>
                          {options.do_pdf_to_jpg && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Resolusi</label>
                                <select
                                  value={options.pdf_dpi}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      pdf_dpi: Number(e.target.value),
                                    }))
                                  }
                                >
                                  <option value={150}>150 dpi</option>
                                  <option value={200}>200 dpi</option>
                                  <option value={300}>300 dpi</option>
                                </select>
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {/* IMAGE */}
                      {hasCategory("image") && (
                        <div className="action-group">
                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_image_compress}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_image_compress: e.target.checked,
                                }))
                              }
                            />
                            <span>Kompres gambar</span>
                          </label>
                          {options.do_image_compress && (
                            <div className="sub-options">
                              <div className="field">
                                <label>
                                  Kualitas <span className="mono">{options.image_quality}%</span>
                                </label>
                                <div className="range-wrap">
                                  <input
                                    type="range"
                                    min={10}
                                    max={100}
                                    step={5}
                                    value={options.image_quality}
                                    onChange={(e) =>
                                      setOptions((o) => ({
                                        ...o,
                                        image_quality: Number(e.target.value),
                                      }))
                                    }
                                  />
                                </div>
                              </div>
                              <div className="field">
                                <label>Lebar maks.</label>
                                <select
                                  value={options.image_max_width}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      image_max_width: Number(e.target.value),
                                    }))
                                  }
                                >
                                  <option value={0}>Asli</option>
                                  <option value={1920}>1920 px</option>
                                  <option value={1280}>1280 px</option>
                                  <option value={800}>800 px</option>
                                </select>
                              </div>
                              <div className="field">
                                <label>Format</label>
                                <select
                                  value={options.image_format}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      image_format: e.target.value as ProcessOptions["image_format"],
                                    }))
                                  }
                                >
                                  <option value="same">Sesuai asli</option>
                                  <option value="webp">WebP</option>
                                  <option value="jpg">JPEG</option>
                                  <option value="png">PNG</option>
                                </select>
                              </div>
                            </div>
                          )}

                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_image_convert}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_image_convert: e.target.checked,
                                }))
                              }
                            />
                            <span>Ubah format gambar</span>
                          </label>
                          {options.do_image_convert && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Format tujuan</label>
                                <select
                                  value={options.image_convert_format}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      image_convert_format: e.target
                                        .value as ProcessOptions["image_convert_format"],
                                    }))
                                  }
                                >
                                  <option value="jpg">JPG / JPEG</option>
                                  <option value="png">PNG</option>
                                  <option value="webp">WebP</option>
                                  <option value="bmp">BMP</option>
                                  <option value="tiff">TIFF</option>
                                  <option value="gif">GIF</option>
                                </select>
                              </div>
                            </div>
                          )}

                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_image_to_pdf}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_image_to_pdf: e.target.checked,
                                }))
                              }
                            />
                            <span>Ubah gambar ke PDF</span>
                          </label>
                          {options.do_image_to_pdf && validImageCount > 1 && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Mode</label>
                                <select
                                  value={options.image_to_pdf_mode}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      image_to_pdf_mode: e.target
                                        .value as ProcessOptions["image_to_pdf_mode"],
                                    }))
                                  }
                                >
                                  <option value="merge">Gabung jadi 1 PDF</option>
                                  <option value="separate">1 PDF per gambar</option>
                                </select>
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {/* VIDEO */}
                      {hasCategory("video") && (
                        <div className="action-group">
                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_video_compress}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_video_compress: e.target.checked,
                                }))
                              }
                            />
                            <span>Kompres video</span>
                          </label>
                          {options.do_video_compress && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Kualitas</label>
                                <select
                                  value={options.video_crf}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      video_crf: Number(e.target.value),
                                    }))
                                  }
                                >
                                  <option value={28}>Ukuran kecil (CRF 28)</option>
                                  <option value={23}>Seimbang (CRF 23)</option>
                                  <option value={18}>Tajam (CRF 18)</option>
                                </select>
                              </div>
                              <div className="field">
                                <label>Resolusi maks.</label>
                                <select
                                  value={options.video_max_height}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      video_max_height: Number(e.target.value),
                                    }))
                                  }
                                >
                                  <option value={0}>Asli</option>
                                  <option value={1080}>1080p</option>
                                  <option value={720}>720p</option>
                                  <option value={480}>480p</option>
                                </select>
                              </div>
                              <div className="field">
                                <label>Format</label>
                                <select
                                  value={options.video_format}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      video_format: e.target.value as ProcessOptions["video_format"],
                                    }))
                                  }
                                >
                                  <option value="mp4">MP4 (H.264)</option>
                                  <option value="webm">WebM (VP9)</option>
                                </select>
                              </div>
                            </div>
                          )}

                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_video_convert}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_video_convert: e.target.checked,
                                }))
                              }
                            />
                            <span>Ubah format video</span>
                          </label>
                          {options.do_video_convert && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Format tujuan</label>
                                <select
                                  value={options.video_convert_format}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      video_convert_format: e.target
                                        .value as ProcessOptions["video_convert_format"],
                                    }))
                                  }
                                >
                                  <option value="mp4">MP4 (H.264)</option>
                                  <option value="mkv">MKV (H.264)</option>
                                  <option value="webm">WebM (VP9)</option>
                                  <option value="mov">MOV (H.264)</option>
                                  <option value="avi">AVI (MPEG-4)</option>
                                  <option value="gif">GIF (Animasi)</option>
                                </select>
                              </div>
                            </div>
                          )}

                          <label
                            className={`check-row ${!anyVideoHasAudio ? "disabled" : ""}`}
                          >
                            <input
                              type="checkbox"
                              disabled={!anyVideoHasAudio}
                              checked={options.do_video_to_audio && anyVideoHasAudio}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_video_to_audio: e.target.checked,
                                }))
                              }
                            />
                            <span>
                              Ambil audio dari video
                              {!anyVideoHasAudio ? " (tanpa suara)" : ""}
                            </span>
                          </label>
                          {options.do_video_to_audio && anyVideoHasAudio && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Format audio</label>
                                <select
                                  value={options.video_audio_format}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      video_audio_format: e.target
                                        .value as ProcessOptions["video_audio_format"],
                                    }))
                                  }
                                >
                                  <option value="mp3">MP3</option>
                                  <option value="m4a">M4A (AAC)</option>
                                  <option value="opus">Opus</option>
                                  <option value="ogg">OGG</option>
                                </select>
                              </div>
                              <div className="field">
                                <label>Laju bit</label>
                                <select
                                  value={options.video_audio_bitrate}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      video_audio_bitrate: Number(e.target.value),
                                    }))
                                  }
                                >
                                  <option value={96}>96 kbps</option>
                                  <option value={128}>128 kbps</option>
                                  <option value={192}>192 kbps</option>
                                  <option value={320}>320 kbps</option>
                                </select>
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {/* AUDIO */}
                      {hasCategory("audio") && (
                        <div className="action-group">
                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={options.do_audio_compress}
                              onChange={(e) =>
                                setOptions((o) => ({
                                  ...o,
                                  do_audio_compress: e.target.checked,
                                }))
                              }
                            />
                            <span>Kompres atau ubah format audio</span>
                          </label>
                          {options.do_audio_compress && (
                            <div className="sub-options">
                              <div className="field">
                                <label>Laju bit</label>
                                <select
                                  value={options.audio_bitrate}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      audio_bitrate: Number(e.target.value),
                                    }))
                                  }
                                >
                                  <option value={64}>64 kbps</option>
                                  <option value={96}>96 kbps</option>
                                  <option value={128}>128 kbps</option>
                                  <option value={192}>192 kbps</option>
                                  <option value={320}>320 kbps</option>
                                </select>
                              </div>
                              <div className="field">
                                <label>Format</label>
                                <select
                                  value={options.audio_format}
                                  onChange={(e) =>
                                    setOptions((o) => ({
                                      ...o,
                                      audio_format: e.target
                                        .value as ProcessOptions["audio_format"],
                                    }))
                                  }
                                >
                                  <option value="mp3">MP3</option>
                                  <option value="m4a">M4A (AAC)</option>
                                  <option value="opus">Opus</option>
                                  <option value="ogg">OGG</option>
                                </select>
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="action-footer">
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={selectedActionCount === 0}
                        onClick={handleProcess}
                      >
                        Proses Sekarang
                      </button>
                    </div>
                  </>
                )}
              </div>
            )}
          </>
        )}

        {/* RESULTS */}
        {result && (
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">
                Hasil
                <span className="pill pill-success mono">
                  {result.results.filter((r) => r.ok).length}/{result.results.length} selesai
                </span>
              </h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                {result.zip_url && (
                  <a href={result.zip_url} className="btn btn-primary">
                    <Archive size={14} strokeWidth={1.75} />
                    Unduh Semua (.zip)
                  </a>
                )}
                <button type="button" className="btn btn-secondary" onClick={handleReset}>
                  <RefreshCw size={14} strokeWidth={1.75} />
                  Proses Lagi
                </button>
              </div>
            </div>

            <div className="file-list">
              {result.results.map((r, i) => (
                <div key={`${r.action_label}-${r.output_name}-${i}`} className="result-row">
                  <div className="result-main">
                    <span className={`result-status ${r.ok ? "ok" : "err"}`}>
                      {r.ok ? (
                        <CheckCircle2 size={16} strokeWidth={1.75} />
                      ) : (
                        <AlertCircle size={16} strokeWidth={1.75} />
                      )}
                    </span>
                    <div className="file-info">
                      <div className="result-title">
                        <span className="pill">{r.action_label}</span>
                        <span>{r.ok ? r.output_name : r.name}</span>
                      </div>
                      <div className="result-detail">
                        {r.ok ? (
                          <>
                            <span className="mono">{r.detail_text}</span>
                            {r.saved_pct !== null && (
                              <span
                                className={`pill mono ${
                                  r.saved_pct >= 0 ? "pill-success" : ""
                                }`}
                              >
                                {r.saved_pct >= 0
                                  ? `hemat ${r.saved_pct}%`
                                  : `+${Math.abs(r.saved_pct)}%`}
                              </span>
                            )}
                          </>
                        ) : (
                          <span style={{ color: "var(--danger-text)" }}>{r.error}</span>
                        )}
                      </div>
                    </div>
                  </div>
                  {r.ok && r.download_url && (
                    <a href={r.download_url} className="btn btn-secondary">
                      <Download size={14} strokeWidth={1.75} />
                      Unduh
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      <footer className="footer">
        Berkas Anda otomatis terhapus setelah 30 menit.
      </footer>
    </div>
  );
}
