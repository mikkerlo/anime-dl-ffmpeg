# ffmpeg and ffprobe for Anime DL

Small builds of [FFmpeg](https://ffmpeg.org)'s `ffmpeg` and `ffprobe` for Windows x64, made for [Anime DL](https://github.com/mikkerlo/anime-downloader). They contain what the app uses and nothing else: about 32 MB for both, where a full build is 134 MB for each.

## Licence

The programs are under the **GNU General Public License, version 3 or later**, because they contain x264 and x265. Anime DL starts them as separate programs. Every release contains:

- a zip for each program, with all licence texts in `LICENCES.txt`;
- the licence found for every compiled file (`licences.json`);
- the complete source with the scripts that build it (`…-source.tar.xz`);
- the compiler it was built with.

**Releases are never deleted or changed.** The licence requires the source to stay available as long as the programs are.

**FFmpeg is modified.** `patches/` has our changes, and `ffmpeg -version` says `anime-dl`. The scripts in this repository are under the MIT licence (`LICENSE`).

## Building

```bash
python3 scripts/fetch.py                    # the sources, at the commits in manifest.json, with patches/
scripts/docker.sh bash scripts/build.sh     # out/ffmpeg.exe and out/ffprobe.exe
scripts/docker.sh python3 scripts/licences.py
scripts/package.sh                          # dist/
```

- `manifest.json` pins every source by commit, and the compiler and the container by hash.
- `scripts/config.sh` lists what goes in, with a reason for each item, and what was left out on purpose. Everything else is off.
- `scripts/licences.py` reads the list of files from the compilers themselves, headers included. It fails on a licence that can't be combined with the GPL, version 3, such as "GPL version 2 only", and on a file whose licence it can't tell. `licences/listings.json` says how many files each library has at least, so that a lost list fails too: after an update that really removes files, lower the number there.
- `tests/commands.py` runs the app's kinds of commands on Windows, and compares the contents of the programs with `tests/lists/`.
- `tests/https.py` tests certificates: expired, untrusted, wrong and known revoked ones have to fail. No revocation server may be asked, because Windows waits 30 seconds for one that doesn't answer. It changes the machine's trusted certificates, so it only runs in CI.

The NVIDIA encoders need driver 522.25 or later.

## Releasing

1. Raise `version` in `manifest.json`: FFmpeg's version and a build number, such as `9.1-2`.
2. Tag the commit `v<version>`. The workflow builds, checks, tests and publishes.
