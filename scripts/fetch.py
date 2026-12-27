#!/usr/bin/env python3
"""Checks out every source of manifest.json at its commit into src/ and applies
our patches to it.

The git folders are removed afterwards. Some projects ask git for their version,
and the published source has none: this way both give the same bytes."""
import hashlib
import json
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / "src" / "fetched.json"


def git(*args, cwd):
    command = ["git", "-c", "advice.detachedHead=false", *args]
    return subprocess.run(command, cwd=cwd, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def fetch(source, path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    git("init", "-q", cwd=path)
    git("remote", "add", "origin", source["url"], cwd=path)
    partial = []
    if source.get("only"):
        git("sparse-checkout", "set", "--no-cone", *source["only"], cwd=path)
        partial = ["--filter=blob:none"]
    git("fetch", "-q", "--depth=1", *partial, "origin", source["commit"], cwd=path)
    git("checkout", "-q", "-f", "FETCH_HEAD", cwd=path)
    # Git itself checks the content against the commit; this checks the commit.
    assert git("rev-parse", "HEAD", cwd=path) == source["commit"], source["name"]
    for patch in source.get("patches", ()):
        # git apply takes no fuzz: a patch that no longer fits stops the build.
        git("apply", "--whitespace=error-all", str(ROOT / "patches" / patch), cwd=path)
    for found in list(path.rglob(".git")):
        shutil.rmtree(found) if found.is_dir() else found.unlink()


def key(source):
    """Changes whenever the checked-out files would."""
    patches = [hashlib.sha256((ROOT / "patches" / p).read_bytes()).hexdigest() for p in source.get("patches", ())]
    return " ".join([source["commit"], *source.get("only", ()), *patches])


def main():
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    for source in json.loads((ROOT / "manifest.json").read_text())["sources"]:
        if done.get(source["name"]) != key(source):
            fetch(source, ROOT / "src" / source["name"])
            done[source["name"]] = key(source)
            DONE.write_text(json.dumps(done, indent=2))
        print(f"{source['name']:18} {source['version']:16} {source['commit'][:12]} {' '.join(source.get('patches', ()))}")


if __name__ == "__main__":
    main()
