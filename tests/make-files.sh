#!/usr/bin/env bash
# Generates the files that tests/commands.py reads. Needs an FFmpeg with every
# encoder (Ubuntu's); the files are never published.
# Usage: tests/make-files.sh <directory>
set -euo pipefail
mkdir -p "$1" && cd "$1"
ff() { ffmpeg -v error -nostdin -y "$@"; }
IN=(-f lavfi -i "testsrc2=size=320x240:rate=24:duration=6" -f lavfi -i "sine=frequency=440:sample_rate=48000:duration=6")
printf '1\n00:00:01,000 --> 00:00:03,000\nПривет\n' > s.srt
ff -i s.srt s.ass
printf ';FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=2000\ntitle=Opening\n' > chapters.txt
ff "${IN[@]}" -c:v libx264 -pix_fmt yuv420p -g 24 -c:a aac -movflags +faststart h264.mp4
ff -i h264.mp4 -i s.ass -map 0 -map 1 -c copy ass.mkv
ff -i h264.mp4 -i s.srt -map 0 -map 1 -c copy srt.mkv
ff -i h264.mp4 -i s.srt -map 0 -map 1 -c copy -c:s webvtt vtt.mkv
ff -i h264.mp4 -i s.srt -map 0 -map 1 -c copy -c:s mov_text movtext.mp4
ff "${IN[@]}" -c:v libx265 -x265-params log-level=error -pix_fmt yuv420p -c:a aac hevc.mkv
ff "${IN[@]}" -c:v libx265 -x265-params log-level=error -pix_fmt yuv420p10le -c:a aac hevc10.mkv
ff "${IN[@]}" -c:v libx264 -pix_fmt yuv420p10le -c:a aac h264-10bit.mkv
sound() { local name=$1; shift; ff -i h264.mp4 -c:v copy -c:a "$@" "sound-$name.mkv"; }
sound opus libopus; sound flac flac; sound ac3 ac3; sound eac3 eac3; sound dts dca -strict -2
sound truehd truehd -strict -2; sound mlp mlp -strict -2; sound mp3 libmp3lame; sound mp2 mp2; sound vorbis libvorbis
sound alac alac; sound wavpack wavpack; sound pcm16 pcm_s16le; sound pcm24 pcm_s24le; sound pcm32f pcm_f32le
