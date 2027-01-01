"""Videos and sound: what is in them, a picture of them, and a copy that plays in every browser."""
import json
import os
from pathlib import Path

from kinfolio.core import outside, paths, safe

VIDEOS = {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".mpg", ".mpeg", ".vob", ".wmv", ".asf", ".mts", ".m2ts", ".ts", ".3gp", ".3g2", ".webm", ".flv", ".dv", ".ogv", ".m2v", ".mod", ".tod"}
SOUNDS = {".mp3", ".m4a", ".wav", ".wma", ".aac", ".flac", ".ogg", ".aif", ".aiff", ".amr", ".opus"}


def probe(path) -> dict:
    """{seconds, width, height, video, audio, pixels, interlaced}. Width and height as shown, after turning."""
    found = json.loads(outside.run(paths.ffmpeg("ffprobe"), ["-v", "error", "-show_streams", "-show_format", "-of", "json", safe.long(path)], timeout=300) or b"{}")
    streams = found.get("streams", [])
    # a cover picture inside a sound file is not a video
    v = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    s = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v and not s:
        raise outside.ToolProblem("no picture or sound was found in it")
    info = {"seconds": round(float(found.get("format", {}).get("duration") or 0), 2), "video": v and v.get("codec_name"), "audio": s and s.get("codec_name")}
    if v:
        turn = next((abs(int(d["rotation"])) for d in v.get("side_data_list", []) if "rotation" in d), 0)
        w, h = v.get("width", 0), v.get("height", 0)
        info.update(width=h if turn % 180 else w, height=w if turn % 180 else h, pixels=v.get("pix_fmt"),
                    interlaced=v.get("field_order", "progressive") not in ("progressive", "unknown"))
    return info


def poster(path, at: float | None = None, longest: int = 320) -> bytes:
    """One frame as a JPEG: at the given second, or a little way in."""
    program, seconds = paths.ffmpeg(), probe(path)["seconds"]
    for start in ([at] if at is not None else [min(seconds * 0.1, 5.0)]) + [0.0]:
        data = outside.run(program, ["-v", "error", "-ss", f"{start:.2f}", "-i", safe.long(path), "-frames:v", "1", "-vf",
                                     f"scale='if(gt(iw,ih),min({longest},iw),-2)':'if(gt(iw,ih),-2,min({longest},ih))'", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"], timeout=120)
        if data:
            return data
    raise outside.ToolProblem("no frame could be read")


def plays(path, info: dict) -> bool:
    """Whether every browser plays the original as it is."""
    suffix = Path(path).suffix.lower()
    if not info.get("video"):
        return suffix in (".mp3", ".m4a")
    return suffix in (".mp4", ".m4v") and info["video"] == "h264" and info.get("pixels") == "yuv420p" and info.get("audio") in (None, "aac", "mp3")


def make_viewing(a, sha: str, original: Path, type_: str, stop=None) -> Path | None:
    """An H.264 MP4 no taller than 1080 lines (or an M4A for sound), checked before it gets its name. None when the original will do."""
    from kinfolio.core.archive import viewing_name
    target = a.path / viewing_name(sha, type_)
    if safe.exists(target):
        return target
    info = probe(original)
    if plays(original, info):
        return None
    os.makedirs(safe.long(target.parent), exist_ok=True)
    part = safe.long(target, always=len(str(target)) > 200) + safe.PART
    before = ["-v", "error", "-y", "-i", safe.long(original), "-map_metadata", "-1", "-map_chapters", "-1"]
    sound = ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
    if type_ == "sound":
        arguments = [*before, "-vn", *sound, "-f", "ipod", part]
    elif info["video"] == "h264" and info.get("pixels") == "yuv420p" and not info["interlaced"] and (info["height"] or 0) <= 1080:
        arguments = [*before, "-map", "0:v:0", "-c:v", "copy", *sound, "-movflags", "+faststart", "-f", "mp4", part]  # only a new wrapper
    else:
        filters = (["yadif=deint=interlaced"] if info["interlaced"] else []) + ["scale='trunc(iw*sar/2)*2':'trunc(ih/2)*2'", "scale=-2:'min(1080,ih)'", "setsar=1", "format=yuv420p"]
        arguments = [*before, "-map", "0:v:0", "-vf", ",".join(filters), "-c:v", "libx264", "-preset", "fast", "-crf", "21", *sound, "-movflags", "+faststart", "-f", "mp4", part]
    try:
        outside.run(paths.ffmpeg(), arguments, timeout=24 * 3600, stop=stop)
        made = probe(part)
        if abs(made["seconds"] - info["seconds"]) > max(1.5, 0.03 * info["seconds"]):
            raise outside.ToolProblem("the viewing copy is shorter than the original: the video may be damaged")
        safe.step("video")
        safe.adopt(part, target)
    finally:
        safe.remove(part)
    return target


def frames(path, every: float = 2.0, most: int = 90, longest: int = 960):
    """Yield (second, RGB picture) at even steps through a video, for finding faces."""
    import numpy as np
    info = probe(path)
    if not info.get("video") or not info["width"]:
        return
    every = max(every, info["seconds"] / most)
    scale = min(1.0, longest / max(info["width"], info["height"]))
    w, h = max(2, round(info["width"] * scale / 2) * 2), max(2, round(info["height"] * scale / 2) * 2)
    data = outside.run(paths.ffmpeg(), ["-v", "error", "-i", safe.long(path), "-vf", f"fps=1/{every:.3f}:round=up:start_time=0,scale={w}:{h}", "-frames:v", most,
                                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], timeout=3600)
    size = w * h * 3
    for i in range(len(data) // size):
        yield i * every, np.frombuffer(data, np.uint8, size, i * size).reshape(h, w, 3)
