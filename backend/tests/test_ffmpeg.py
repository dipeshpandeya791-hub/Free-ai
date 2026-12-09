import shutil
import subprocess

import pytest
from app.services import ffmpeg

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def make_clip(path, w, h, secs, fps=24, audio=False):
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=size={w}x{h}:rate={fps}:duration={secs}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={secs}", "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True, capture_output=True)


def test_merge_mixed_sizes_fps_and_audio(tmp_path):
    a, b, c = tmp_path / "a.mp4", tmp_path / "b.mp4", tmp_path / "c.mp4"
    make_clip(a, 320, 180, 2, 24)
    make_clip(b, 256, 256, 2, 30, audio=True)
    make_clip(c, 160, 90, 1, 12)
    out = tmp_path / "out.mp4"
    info = ffmpeg.merge_clips([a, b, c], out, 320, 180, 24)
    assert (info.width, info.height) == (320, 180)
    assert 4.5 < info.duration < 5.6
    assert info.has_audio
    assert not list(tmp_path.glob(".norm_*")), "temp dir cleaned up"


def test_validate_rejects_bad_files(tmp_path):
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    with pytest.raises(ffmpeg.FFmpegError):
        ffmpeg.validate_clip(empty)
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video" * 100)
    with pytest.raises(ffmpeg.FFmpegError):
        ffmpeg.validate_clip(junk)
    with pytest.raises(ffmpeg.FFmpegError):
        ffmpeg.validate_clip(tmp_path / "missing.mp4")


def test_trim_mix_audio_thumbnail_and_convert(tmp_path):
    src = tmp_path / "s.mp4"
    make_clip(src, 320, 180, 4)
    t = tmp_path / "t.mp4"
    ffmpeg.trim(src, t, 1.0, 3.0)
    assert 1.7 < ffmpeg.probe(t).duration < 2.4
    with pytest.raises(ffmpeg.FFmpegError):
        ffmpeg.trim(src, t, 3.0, 1.0)

    music = tmp_path / "m.m4a"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=10", str(music)],
                   check=True, capture_output=True)
    mixed = tmp_path / "mixed.mp4"
    ffmpeg.mix_audio(src, music, mixed)
    mi = ffmpeg.probe(mixed)
    assert mi.has_audio and 3.5 < mi.duration < 4.6  # trimmed to the video length

    thumb = tmp_path / "t.jpg"
    ffmpeg.make_thumbnail(src, thumb)
    assert thumb.stat().st_size > 0

    webm = tmp_path / "x.webm"
    subprocess.run(["ffmpeg", "-y", "-i", str(src), "-c:v", "libvpx", str(webm)], capture_output=True)
    if webm.exists() and webm.stat().st_size:
        out = tmp_path / "x.mp4"
        ffmpeg.to_h264_mp4(webm, out)
        assert ffmpeg.probe(out).width % 2 == 0


def test_burn_subtitles(tmp_path):
    src = tmp_path / "s.mp4"
    make_clip(src, 320, 180, 2)
    srt = tmp_path / "s.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,500\nHello\n")
    out = tmp_path / "sub.mp4"
    try:
        ffmpeg.burn_subtitles(src, srt, out)
    except ffmpeg.FFmpegError as e:
        pytest.skip(f"this ffmpeg build lacks the subtitles filter: {e}")
    assert ffmpeg.probe(out).duration > 1.5
