#!/usr/bin/env python3
"""Prints LICENCES.txt: what the programs are made of, and every licence text."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
manifest = json.loads((ROOT / "manifest.json").read_text())
found = json.loads((ROOT / "work/licences.json").read_text())
read = lambda path: (ROOT / path).read_text(errors="replace").strip()


def first_comment(path):
    """The copyright lines and licence at the top of a file. For nv-codec-headers
    there is nothing else."""
    text = re.search(r"/\*+\n(.*?)\*+/", read(path), re.S).group(1)
    return "\n".join(re.sub(r"^ ?\*+ ?", "", line).rstrip() for line in text.splitlines()).strip()


TEXTS = {
    "ffmpeg": [read("src/ffmpeg/LICENSE.md"), read("src/ffmpeg/COPYING.LGPLv2.1")],
    "x264": [first_comment("src/x264/x264.h"), read("src/x264/COPYING")],
    "x265": [first_comment("src/x265/source/x265.h")],
    "nv-codec-headers": [first_comment("src/nv-codec-headers/include/ffnvcodec/nvEncodeAPI.h")],
    "amf": [read("src/amf/LICENSE.txt")],
    "libvpl": [read("src/libvpl/LICENSE")],
    "zlib": [read("src/zlib/LICENSE")],
}
line = "=" * 78
print(f"""ffmpeg and ffprobe {manifest['version']} for Anime DL

These programs are free software under the GNU General Public License, version 3
or later. They come without any warranty. On 2026-12-27 we changed one file of
FFmpeg (libavformat/tls_schannel.c) and one of x265 (x265Version.txt). The changes are in the source as patches/.

The complete source, with the scripts that build it, is beside this download:
https://github.com/mikkerlo/anime-dl-ffmpeg/releases/tag/v{manifest['version']}

They contain parts of these projects:
""")
for source in manifest["sources"]:
    print(f"- {source['name']} {source['version']}, {source['url']}")
print("- the C and C++ runtimes of LLVM and MinGW-w64")
if any(name.startswith("IJG") for name in found):
    print("\nThis software is based in part on the work of the Independent JPEG Group.")
print(f"\n{line}\nGNU General Public License, version 3\n{line}\n\n{read('src/ffmpeg/COPYING.GPLv3')}")
for source in manifest["sources"]:
    print(f"\n{line}\n{source['name']}\n{line}\n\n" + "\n\n".join(TEXTS[source["name"]]))
print(f"\n{line}\nLLVM: libc++, libunwind and compiler-rt\n{line}\n\n{read('work/licence-llvm.txt')}")
print(f"\n{line}\nMinGW-w64\n{line}\n\n{read('work/licence-mingw.txt')}")
