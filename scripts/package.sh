#!/usr/bin/env bash
# Puts everything a release needs into dist/: a zip for each program with all
# licence texts, and the complete source with the scripts that build it.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=$(python3 -c "import json;print(json.load(open('manifest.json'))['version'])")
rm -rf dist && mkdir -p dist work
scripts/docker.sh bash -c 'cp /opt/toolchain/LICENSE.TXT work/licence-llvm.txt
  cp /opt/toolchain/x86_64-w64-mingw32/share/mingw32/COPYING.MinGW-w64-runtime.txt work/licence-mingw.txt'
python3 scripts/notices.py > work/LICENCES.txt
cp work/licences.json dist/licences.json
python3 - "$VERSION" <<'PY'
import hashlib, json, pathlib, sys, zipfile
hashes = {}
for name in ("ffmpeg", "ffprobe"):
    with zipfile.ZipFile(f"dist/{name}-{sys.argv[1]}-win-x64.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for file in (f"out/{name}.exe", "work/LICENCES.txt"):
            # A fixed time, so that the same files give the same archive.
            entry = zipfile.ZipInfo(pathlib.Path(file).name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(entry, pathlib.Path(file).read_bytes())
    hashes[f"{name}.exe"] = hashlib.sha256(pathlib.Path(f"out/{name}.exe").read_bytes()).hexdigest()
# What the app's manifest needs besides SHA256SUMS: the programs themselves.
pathlib.Path("dist/programs.json").write_text(json.dumps(hashes, indent=2) + "\n")
PY
# Sorted and without times or owners, so the same sources give the same archive.
tar --sort=name --mtime=@1762300800 --owner=0 --group=0 --numeric-owner --exclude=__pycache__ \
  -cJf "dist/ffmpeg-$VERSION-source.tar.xz" \
  src patches scripts licences tests manifest.json Dockerfile README.md RELEASE.md LICENSE .gitignore .github
( cd dist && sha256sum * > SHA256SUMS && cat SHA256SUMS )
