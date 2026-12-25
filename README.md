# MediaPress — Web Media Compressor & Converter

Versi web dari **Media Compressor** berbasis **React + TypeScript (Vite)** dan **Python FastAPI**, dibungkus dalam **Docker Compose** dengan antarmuka minimalis yang berpusat pada pengguna.

## Fitur Utama: Smart Drag & Drop

1. **Deteksi Tipe Otomatis:** Seret dan jatuhkan satu atau banyak berkas ke area unggah. Backend menganalisis *magic bytes*, ekstensi, tipe MIME, serta metadata `ffprobe` (dimensi, durasi, dan ketersediaan trek audio pada video).
2. **Multi-Proses dengan Checkbox:** Jalankan kompresi dan konversi sekaligus dalam satu klik sesuai tipe berkas yang terdeteksi:
   - **PDF:** Kompres PDF (72 / 150 / 300 dpi / Prepress) dan/atau ubah **PDF → JPG** per halaman (otomatis diarsipkan ke `.zip` jika lebih dari 1 halaman).
   - **Gambar:** Kompres gambar (kualitas, lebar maks., format), **ubah format gambar** (`JPG`, `PNG`, `WebP`, `BMP`, `TIFF`, `GIF`), dan/atau ubah **Gambar → PDF** (gabung 1 PDF atau pisah per gambar).
   - **Video:** Kompres video (CRF 18/23/28, resolusi maks., MP4/WebM), **ubah format video** (`MP4`, `MKV`, `WebM`, `MOV`, `AVI`, `GIF`), dan/atau ekstrak **Video → Audio** (`MP3`, `M4A`, `Opus`, `OGG`). Dimensi video ganjil (seperti hasil *screencast*) otomatis disesuaikan ke genap dengan format piksel `yuv420p` agar konversi H.264/MPEG-4 selalu kompatibel.
   - **Audio:** Kompres atau ubah format audio (`64–320 kbps`).
3. **Unduhan Satuan & Arsip ZIP:** Setiap berkas hasil dapat diunduh langsung satu per satu atau sekaligus melalui tombol **Unduh Semua (.zip)**.

## Batas Ukuran Berkas

- **PDF & Gambar:** maksimal **5 MB** per berkas.
- **Video & Audio:** maksimal **10 MB** per berkas.
- Berkas sementara di server otomatis dibersihkan setelah **30 menit**.

## Menjalankan dengan Docker

```bash
docker compose up -d --build
```

Akses aplikasi melalui `http://localhost:8088`.

## Struktur Proyek

```text
media-compressor-web/
├── docker-compose.yml
├── README.md
├── backend/
│   ├── Dockerfile                # Python 3.12 + ffmpeg + ghostscript + poppler-utils
│   ├── requirements.txt
│   └── app/
│       ├── main.py               # Endpoint FastAPI (/api/inspect, /api/process, /api/download)
│       └── processor.py          # Deteksi pintar, kompresi, konversi, dan arsip ZIP
└── frontend/
    ├── Dockerfile                # Multi-stage Vite build + Nginx
    ├── nginx.conf                # Reverse proxy /api/ ke backend & SPA fallback
    └── src/
        ├── App.tsx               # Alur drag & drop, opsi kontekstual, dan hasil
        ├── types.ts
        └── styles.css
```
