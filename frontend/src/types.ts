export type MediaCategory = "pdf" | "image" | "video" | "audio" | "unknown";

export interface InspectedFile {
  stored_name: string;
  name: string;
  ext: string;
  mime: string;
  category: MediaCategory;
  has_audio: boolean;
  size: number;
  size_human: string;
  max_mb: number | null;
  limit_exceeded: boolean;
  limit_error: string;
  details: string;
}

export interface InspectSummary {
  count: number;
  valid_count: number;
  oversized_count: number;
  categories: MediaCategory[];
  primary_category: string;
  any_video_has_audio: boolean;
  total_size: number;
  total_size_human: string;
}

export interface InspectResponse {
  job_id: string;
  files: InspectedFile[];
  summary: InspectSummary;
}

export interface ProcessOptions {
  do_pdf_compress: boolean;
  do_pdf_to_jpg: boolean;
  pdf_preset: "screen" | "ebook" | "printer" | "prepress";
  pdf_dpi: number;

  do_image_compress: boolean;
  do_image_convert: boolean;
  do_image_to_pdf: boolean;
  image_quality: number;
  image_max_width: number;
  image_format: "same" | "webp" | "jpg" | "png";
  image_convert_format: "jpg" | "png" | "webp" | "bmp" | "tiff" | "gif";
  image_to_pdf_mode: "merge" | "separate";

  do_video_compress: boolean;
  do_video_convert: boolean;
  do_video_to_audio: boolean;
  video_crf: number;
  video_max_height: number;
  video_format: "mp4" | "webm";
  video_convert_format: "mp4" | "mkv" | "webm" | "mov" | "avi" | "gif";
  video_audio_format: "mp3" | "m4a" | "opus" | "ogg";
  video_audio_bitrate: number;

  do_audio_compress: boolean;
  audio_bitrate: number;
  audio_format: "mp3" | "m4a" | "opus" | "ogg";
}

export interface ProcessResult {
  action_label: string;
  name: string;
  output_name: string;
  saved_pct: number | null;
  detail_text: string;
  download_url: string;
  ok: boolean;
  error: string;
}

export interface ProcessResponse {
  ok: boolean;
  job_id: string;
  results: ProcessResult[];
  zip_url: string;
}
