#!/usr/bin/env python3
"""Checks out/*.exe after the build: only DLLs that every Windows 10 has, and no
larger than manifest.json allows. The DLL list is written out, so that a new one
is a decision. Also that no part of winpthread is linked in, because its licence
isn't in LICENCES.txt."""
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WINDOWS = {"advapi32", "bcrypt", "crypt32", "gdi32", "kernel32", "ncrypt", "ole32", "secur32", "shell32", "user32", "ws2_32"}

problems = []
for name, limit in json.loads((ROOT / "manifest.json").read_text())["maxBytes"].items():
    program = ROOT / "out" / name
    size = program.stat().st_size
    text = subprocess.run([f"{os.environ['HOST']}-objdump", "-p", program], check=True, stdout=subprocess.PIPE, text=True).stdout
    dlls = {d.lower().removesuffix(".dll") for d in re.findall(r"DLL Name: (\S+)", text)}
    other = {d for d in dlls - WINDOWS if not d.startswith("api-ms-win-crt-")}
    print(f"{name}: {size} bytes, {' '.join(sorted(dlls & WINDOWS))}")
    if not dlls:
        problems.append(f"{name}: no DLLs found, so the list couldn't be read")
    if other:
        problems.append(f"{name} needs {', '.join(sorted(other))}")
    link_map = (ROOT / "work" / program.stem / f"{program.stem}.map").read_text(errors="replace")
    if "crt2.o" not in link_map:
        problems.append(f"{name}: its link map couldn't be read")
    if "libwinpthread" in link_map:
        problems.append(f"{name} contains winpthread: add its licence to scripts/notices.py")
    if size > limit:
        problems.append(f"{name} is larger than {limit} bytes")
if problems:
    sys.exit("\n".join(problems))
