"""FFmpeg helpers: probe, normalize, merge, trim, audio mix, subtitles, convert.

All calls use argument lists (never a shell) and only touch paths given by the caller.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..core.config import get_settings


class FFmpegError(RuntimeError):
    pass


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    has_audio: bool


def _run(args: list[str], timeout: int = 900) -> None:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise FFmpegError(f"{args[0]} not found; install FFmpeg") from e
    except subprocess.TimeoutExpired as e:
        raise FFmpegError("FFmpeg timed out") from e
    if proc.returncode != 0:
        raise FFmpegError(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "FFmpeg failed")


def probe(path: Path) -> VideoInfo:
    s = get_settings()
    args = [s.ffprobe_bin, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)]
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=60)
    except FileNotFoundError as e:
        raise FFmpegError("ffprobe not found; install FFmpeg") from e
    if proc.returncode != 0:
        raise FFmpegError(f"ffprobe failed: {proc.stderr.strip()[:200]}")
    data = json.loads(proc.stdout)
    video = next((st for st in data.get("streams", []) if st.get("codec_type") == "video"), None)
    if video is None:
        raise FFmpegError("No video stream found")
    num, _, den = video.get("avg_frame_rate", "0/1").partition("/")
    fps = float(num) / float(den) if den and float(den) else 0.0
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    has_audio = any(st.get("codec_type") == "audio" for st in data.get("streams", []))
    return VideoInfo(int(video["width"]), int(video["height"]), fps, duration, has_audio)


def validate_clip(path: Path, min_duration: float = 0.5) -> VideoInfo:
    """Reject empty, corrupt or near-zero-length outputs before they enter a merge."""
    if not path.is_file() or path.stat().st_size == 0:
        raise FFmpegError(f"Clip missing or empty: {path.name}")
    info = probe(path)
    if info.duration < min_duration:
        raise FFmpegError(f"Clip too short ({info.duration:.2f}s): {path.name}")
    return info


def normalize(src: Path, dst: Path, width: int, height: int, fps: int = 24) -> None:
    """Re-encode to H.264 yuv420p at a fixed size/fps with a silent AAC track so clips concat cleanly."""
    s = get_settings()
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p"
    )
    info = probe(src)
    cmd = [s.ffmpeg_bin, "-y", "-i", str(src)]
    if not info.has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    cmd += ["-vf", vf, "-map", "0:v:0", "-map", "0:a:0" if info.has_audio else "1:a:0"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-ar", "44100", "-ac", "2"]
    if not info.has_audio:
        cmd += ["-shortest"]
    cmd += ["-movflags", "+faststart", str(dst)]
    _run(cmd)


def concat(clips: list[Path], dst: Path) -> None:
    """Concatenate clips that were already normalized to identical parameters (stream copy)."""
    if not clips:
        raise FFmpegError("No clips to merge")
    s = get_settings()
    list_file = dst.with_suffix(".concat.txt")
    lines = []
    for c in clips:
        escaped = str(c.resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        _run([s.ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
              "-c", "copy", "-movflags", "+faststart", str(dst)])
    finally:
        list_file.unlink(missing_ok=True)


def merge_clips(clips: list[Path], dst: Path, width: int, height: int, fps: int = 24) -> VideoInfo:
    """Validate, normalize and merge clips into one H.264 MP4."""
    for c in clips:
        validate_clip(c)
    tmp_dir = dst.parent / f".norm_{dst.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        normalized = []
        for i, c in enumerate(clips):
            out = tmp_dir / f"n{i:03d}.mp4"
            normalize(c, out, width, height, fps)
            normalized.append(out)
        concat(normalized, dst)
    finally:
        for f in tmp_dir.glob("*"):
            f.unlink(missing_ok=True)
        tmp_dir.rmdir()
    return probe(dst)


def trim(src: Path, dst: Path, start: float, end: float) -> None:
    if end <= start or start < 0:
        raise FFmpegError("Invalid trim range")
    s = get_settings()
    _run([s.ffmpeg_bin, "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(src),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
          "-movflags", "+faststart", str(dst)])


def mix_audio(video: Path, audio: Path, dst: Path, audio_volume: float = 0.6) -> None:
    """Add a music/voiceover track; keeps existing audio if present and trims to the video length."""
    s = get_settings()
    info = probe(video)
    if info.has_audio:
        filt = f"[1:a]volume={audio_volume}[b];[0:a][b]amix=inputs=2:duration=first[a]"
    else:
        filt = f"[1:a]volume={audio_volume}[a]"
    _run([s.ffmpeg_bin, "-y", "-i", str(video), "-i", str(audio), "-filter_complex", filt,
          "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-shortest",
          "-movflags", "+faststart", str(dst)])


def burn_subtitles(video: Path, srt: Path, dst: Path) -> None:
    s = get_settings()
    # Escape for the subtitles filter argument.
    p = str(srt).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    _run([s.ffmpeg_bin, "-y", "-i", str(video), "-vf", f"subtitles='{p}'",
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy",
          "-movflags", "+faststart", str(dst)])


def to_h264_mp4(src: Path, dst: Path) -> None:
    """Convert any ComfyUI output (webp/gif/webm/mp4) to H.264 MP4."""
    s = get_settings()
    _run([s.ffmpeg_bin, "-y", "-i", str(src), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an",
          "-movflags", "+faststart", str(dst)])


def make_thumbnail(src: Path, dst: Path, at: float = 0.5) -> None:
    s = get_settings()
    _run([s.ffmpeg_bin, "-y", "-ss", f"{at:.2f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", str(dst)])
