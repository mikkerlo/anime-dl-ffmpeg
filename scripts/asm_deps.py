#!/usr/bin/env python3
"""Prints every file the assembler sources of a cmake build were made from:
asm_deps.py <build folder>. CMake doesn't record them, so NASM is run again with
the same options, and only lists the files."""
import json
import pathlib
import shlex
import subprocess
import sys

build = pathlib.Path(sys.argv[1])
found = set()
for entry in json.loads((build / "compile_commands.json").read_text()):
    if not entry["file"].endswith(".asm"):
        continue
    words = shlex.split(entry["command"])
    words[words.index("-o"):words.index("-o") + 2] = ["-M"]
    rule = subprocess.run(words, cwd=entry["directory"], check=True, stdout=subprocess.PIPE, text=True).stdout
    found |= set(rule.split(":", 1)[1].replace("\\\n", " ").split())
for path in sorted(found):
    print(path)
