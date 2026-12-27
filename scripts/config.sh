# What goes into the two programs, and why. Everything that isn't named here is
# off: FFmpeg is configured with --disable-everything and --disable-autodetect.

BOTH=(
  --disable-everything --disable-autodetect --enable-w32threads
  --enable-static --disable-shared --disable-ffplay --disable-doc --disable-debug
  # x264 and x265 need the GPL. Nothing needs version 3 yet; it keeps an
  # Apache-2.0 TLS library possible.
  --enable-gpl --enable-version3

  # Compressed headers in MP4 and MKV files, and gzip over HTTP.
  --enable-zlib
  # Windows' own TLS, with Windows' own certificates.
  --enable-schannel

  # Files and pipes, and the streams that skip detection reads. httpproxy is for
  # people who set http_proxy themselves. FFmpeg adds dtls and udp by itself, and
  # its code for Windows' TLS doesn't link without them.
  --enable-protocol=file,pipe,http,https,httpproxy,tcp,tls

  # The app's downloads (MP4) and merges (MKV), their subtitles, chapters, and
  # the NUT stream between ffmpeg and ffprobe when the app measures a seek.
  --enable-demuxer=matroska,mov,ass,ffmetadata,nut

  # Picture. wrapped_avframe carries the generated picture of the encoder check:
  # without it the app would take every graphics card encoder for a broken one.
  --enable-decoder=h264,hevc,wrapped_avframe
  # Sound found in anime releases.
  --enable-decoder=aac,aac_latm,ac3,eac3,dca,truehd,mlp,flac,opus,vorbis,mp3float,mp2float,alac,wavpack
  --enable-decoder=pcm_s16le,pcm_s24le,pcm_f32le
  # Subtitles inside a file.
  --enable-decoder=ass,ssa,subrip,webvtt,movtext

  # No demuxer or decoder above asks for these by itself.
  --enable-parser=h264,hevc,aac,aac_latm,ac3,dca,flac,opus,vorbis,mpegaudio,mlp
  --enable-bsf=extract_extradata,aac_adtstoasc
)

# ffprobe has no encoders, so it is configured separately: in one build it would
# carry x264 and x265 as well.
FFMPEG_ONLY=(
  --disable-ffprobe

  # Encoding on the CPU.
  --enable-libx264 --enable-libx265
  # Encoding on the graphics card: NVIDIA, AMD, Intel. Intel's only starts
  # through Direct3D 11 on current hardware.
  --enable-ffnvcodec --enable-nvenc --enable-amf --enable-libvpl --enable-d3d11va
  --enable-encoder=libx264,libx265,h264_nvenc,hevc_nvenc,h264_qsv,hevc_qsv,hevc_amf

  # Sound for Built-in and for skip detection, and subtitles for merges.
  --enable-encoder=aac,pcm_s16le,ass
  --enable-muxer=matroska,mp4,nut,ass,wav,null

  # The generated picture of the encoder check, and conversions of picture and sound.
  --enable-indev=lavfi --enable-filter=testsrc,scale,format,aresample,aformat
)

FFPROBE_ONLY=(--disable-ffmpeg)

# Left out on purpose:
# - av1 and vp9 decoding: Built-in and merges take only H.264 and HEVC.
# - the mpegts, srt and webvtt demuxers: the app never opens such a file with ffmpeg.
# - the wrapped_avframe encoder: every `-f null` call names its encoder.
# - h264_amf: the app doesn't offer it.
# - cuda_nvcc, cuda_sdk, libnpp: not free, so they can't be combined with the GPL.
