"""Runs the app's kinds of commands with the two programs, on Windows.
Usage: python tests/commands.py <folder with the programs> <folder with the files>

Also compares what the programs contain with tests/lists/. To accept a change,
copy the printed list there."""
import array
import http.server
import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import wave
from concurrent.futures import ThreadPoolExecutor

PROGRAMS, FILES = (pathlib.Path(p).resolve() for p in sys.argv[1:3])
LISTS = pathlib.Path(__file__).parent / "lists"
OUT = pathlib.Path(tempfile.mkdtemp())
SOUNDS = "opus flac ac3 eac3 dts truehd mlp mp3 mp2 vorbis alac wavpack pcm16 pcm24 pcm32f".split()


def run(program, *args):
    return subprocess.run([PROGRAMS / f"{program}.exe", *map(str, args)], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=FILES)

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}/h264.mp4"

FRAGMENTS = ["-avoid_negative_ts", "make_zero", "-muxpreload", "0", "-muxdelay", "0", "-movflags",
             "+frag_keyframe+empty_moov+default_base_moof+separate_moof", "-frag_duration", "1000000", "-f", "mp4"]
CPU = ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "0", "-pix_fmt", "yuv420p", "-profile:v", "high",
       "-level", "4.0", "-force_key_frames", "expr:gte(t,n_forced*1)"]
WAV = ["-vn", "-ac", "1", "-ar", "11025", "-c:a", "pcm_s16le"]


def commands():
    """name, output file, codecs it has to have, arguments."""
    f = lambda name: FILES / name
    sidecar = ["-map", "0:v", "-map", "0:a", "-map", "1:s", "-c:s", "ass", "-disposition:s:0", "default",
               "-metadata:s:s:0", "language=eng", "-metadata:s:s:0", "title=Someone"]
    for codec, name in (("copy", "h264"), ("libx264", "h264"), ("libx265", "hevc")):
        yield f"merge, {codec}", "mkv", [name, "aac", "ass"], ["-i", f("h264.mp4"), "-i", f("s.ass"), "-y", "-c:v", codec, "-c:a", "copy", *sidecar]
    yield "merge, 10 bits stay 10 bits", "mkv", ["hevc", "aac"], ["-i", f("h264-10bit.mkv"), "-y", "-c:v", "libx265", "-c:a", "copy"]
    yield "chapters", "mkv", ["h264", "aac", "ass"], ["-i", f("ass.mkv"), "-i", f("chapters.txt"), "-y", "-map", "0", "-map_chapters", "1", "-c", "copy"]
    yield "fix metadata", "mkv", ["h264", "aac", "ass"], ["-i", f("ass.mkv"), "-y", "-c", "copy", "-disposition:s:0", "default", "-metadata:s:s:0", "title=T"]
    yield "remux", "mp4", ["h264", "aac"], ["-i", f("h264-10bit.mkv"), "-y", "-c", "copy", "-movflags", "+faststart"]
    for name in ("ass.mkv", "srt.mkv", "vtt.mkv", "movtext.mp4"):
        yield f"subtitles of {name}", "tmp.ass", ["ass"], ["-nostdin", "-y", "-v", "error", "-i", f(name), "-map", "0:s:0", "-c:s", "ass", "-f", "ass"]
    for name in ["h264.mp4", *(f"sound-{s}.mkv" for s in SOUNDS)]:
        yield f"sound of {name}", "wav", [], ["-y", "-loglevel", "error", "-nostdin", "-i", f(name), *WAV]
    http_options = ["-y", "-loglevel", "error", "-nostdin", "-user_agent", "test", "-rw_timeout", "20000000"]
    yield "clip over http", "wav", [], [*http_options, "-i", URL, *WAV, "-t", "3"]
    yield "stream, copied", "mp4", ["h264", "aac"], ["-fflags", "+genpts", "-ss", "2.5", "-i", f("ass.mkv"), "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", *FRAGMENTS]
    yield "stream, HEVC copied", "mp4", ["hevc", "aac"], ["-fflags", "+genpts", "-i", f("hevc10.mkv"), "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-tag:v", "hvc1", *FRAGMENTS]
    for name in ("hevc.mkv", "hevc10.mkv", "sound-opus.mkv", "sound-dts.mkv"):
        yield f"stream, {name} converted", "mp4", ["h264", "aac"], ["-fflags", "+genpts", "-ss", "2.5", "-i", f(name), "-map", "0:v:0", "-map", "0:a:0?", *CPU, "-c:a", "aac", "-b:a", "192k", *FRAGMENTS]
    yield "seek probe", "nut", ["h264", "aac"], ["-v", "error", "-ss", "2.5", "-i", f("ass.mkv"), "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-copyts", "-t", "60", "-f", "nut"]


def probe(path):
    result = run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-show_chapters", "-of", "json", path)
    assert result.returncode == 0, f"ffprobe: {result.stderr.decode(errors='replace')[-300:]}"
    return json.loads(result.stdout)


def check_command(case):
    name, suffix, codecs, args = case
    out = OUT / f"{''.join(c if c.isalnum() else '-' for c in name)}.{suffix}"
    result = run("ffmpeg", *args, out)
    assert result.returncode == 0, f"exit {result.returncode}: {result.stderr.decode(errors='replace')[-400:]}"
    if suffix == "wav":
        with wave.open(str(out)) as sound:
            samples = array.array("h", sound.readframes(sound.getnframes()))
        assert len(samples) > 11025 * 2.5, f"only {len(samples)} samples"
        assert max(samples) > 500, "silent"
        return
    info = probe(out)
    assert [s["codec_name"] for s in info["streams"]] == codecs, [s["codec_name"] for s in info["streams"]]
    if "10 bits" in name:
        assert info["streams"][0]["pix_fmt"] == "yuv420p10le", info["streams"][0]["pix_fmt"]
    if name == "chapters":
        assert info["chapters"][0]["tags"]["title"] == "Opening"
    if suffix == "tmp.ass":
        assert "Привет" in out.read_text(encoding="utf-8")


def check_encoder_test():
    """The app's own check of an encoder. It must work on the CPU, and an encoder
    for a card that isn't there has to fail because of the card, not of the build."""
    picture = ["-f", "lavfi", "-i", "testsrc=duration=0.1:size=320x240:rate=30", "-frames:v", "1"]
    result = run("ffmpeg", *picture, *CPU, "-an", "-f", "null", "-")
    assert result.returncode == 0, result.stderr.decode(errors="replace")[-400:]
    for encoder in ("h264_nvenc", "hevc_nvenc", "h264_qsv", "hevc_qsv", "hevc_amf"):
        result = run("ffmpeg", "-v", "error", *picture, "-c:v", encoder, "-an", "-f", "null", "-")
        text = result.stderr.decode(errors="replace")
        print(f"    {encoder}: exit {result.returncode}, {text.strip().splitlines()[0][:150] if text.strip() else 'works'}")
        assert "Unknown encoder" not in text and "no decoder found" not in text, text[-400:]


def check_http_end():
    """The end of a stream, which needs a server that can start in the middle."""
    # Python's server can't, so ffmpeg has to say so instead of hanging.
    result = run("ffmpeg", "-y", "-loglevel", "error", "-sseof", "-3", "-rw_timeout", "20000000", "-i", URL, *WAV, "-t", "3", OUT / "end.wav")
    print(f"    exit {result.returncode}")


def check_licence():
    for program in ("ffmpeg", "ffprobe"):
        text = " ".join(run(program, "-hide_banner", "-L").stdout.decode().split())
        assert "GNU General Public License" in text and "either version 3 of the License" in text, text[:300]
        assert "not legally redistributable" not in text
        first = run(program, "-version").stdout.decode().splitlines()[0]
        assert "9.1-anime-dl-" in first, first
        print(f"    {first}")


def contents(program):
    lines = []
    for kind in ("protocols", "demuxers", "muxers", "decoders", "encoders", "filters", "bsfs"):
        text = run(program, "-hide_banner", f"-{kind}").stdout.decode().replace("\r\n", "\n")
        body = text.split("---\n", 1)[-1] if "---" in text else text
        lines.append(f"[{kind}]")
        names = set()
        for line in body.splitlines():
            if not line.strip() or line.endswith(":") or "=" in line:
                continue
            if kind == "demuxers" or kind == "muxers":
                # The marks are in fixed columns, and a device has one more: " D d lavfi".
                names.add(line[4:].split()[0])
            else:
                names.add(line.split()[0 if kind in ("protocols", "bsfs") else 1])
        # In the order of the alphabet, and protocols once, not for input and output each.
        lines += sorted(names)
    return "\n".join(lines) + "\n"


def check_contents():
    different = []
    for program in ("ffmpeg", "ffprobe"):
        found, file = contents(program), LISTS / f"{program}.txt"
        expected = file.read_text(encoding="utf-8") if file.exists() else ""
        if found != expected:
            print(f"===== {program}.txt\n{found}===== end")
            different.append(program)
    assert not different, f"not what tests/lists/ says: {', '.join(different)}"


checks = [(case[0], lambda case=case: check_command(case)) for case in commands()]
checks += [("the encoder check", check_encoder_test), ("end of a stream", check_http_end),
           ("licence and version", check_licence), ("contents", check_contents)]


def guarded(check):
    try:
        check[1]()
        return None
    except (AssertionError, subprocess.TimeoutExpired, OSError, KeyError, IndexError) as problem:
        return f"{type(problem).__name__}: {problem}"


with ThreadPoolExecutor(4) as pool:
    failed = 0
    for (name, _), problem in zip(checks, pool.map(guarded, checks)):
        print(f"{'FAILED' if problem else 'ok    '} {name}{': ' + problem if problem else ''}")
        failed += bool(problem)
print(f"{len(checks)} checks, {failed} failed")
sys.exit(bool(failed))
