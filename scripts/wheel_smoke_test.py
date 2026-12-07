"""Smoke test and licence gate for the audio + VP8-decode LGPL PyAV wheel.

Run against a freshly built wheel (cibuildwheel test step). Fails if the
bundled FFmpeg contains GPL configure flags, any video codec other than the
libvpx VP8 decoder, any video encoder, or if the audio path used by aiortc
voice (libopus encode/decode, AudioResampler) or the VP8 decode path used by
aiortc's Vp8Decoder does not work.
"""

import base64
import sys

import av
import numpy as np
from av._core import library_meta

# The licence-relevant fingerprint of the audio-only build.
FORBIDDEN_CONFIGURE = ("--enable-gpl", "--enable-nonfree", "--enable-version3", "libx264", "libx265")
REQUIRED_CONFIGURE = (
    "--disable-everything", "--disable-autodetect", "--enable-libopus",
    "--enable-libvpx", "--enable-decoder=libvpx_vp8",
)
# Runtime codec names as aiortc requests them (the configure components are
# libopus/pcm_alaw/pcm_mulaw/adpcm_g722; the G.722 implementation registers
# itself as plain "g722").
REQUIRED_CODECS = ("libopus", "pcm_alaw", "pcm_mulaw", "g722")
# Every codec in the build, by direction. "libvpx" is the runtime name of
# FFmpeg's libvpx_vp8 decoder (aiortc's Vp8Decoder opens it by that name).
EXPECTED_DECODERS = {"libopus", "pcm_alaw", "pcm_mulaw", "g722", "libvpx"}
EXPECTED_ENCODERS = {"libopus", "pcm_alaw", "pcm_mulaw", "g722"}
FORBIDDEN_CODECS = (
    "libx264", "libx265", "libopenh264", "h264", "hevc",
    "libvpx-vp9", "libaom-av1", "libsvtav1", "mpeg4", "vp8", "vp9", "av1",
    "mjpeg", "aac", "mp3", "libmp3lame", "vorbis", "libvorbis",
)
# A 64x48 VP8 keyframe (left half red, right half blue), 100 bytes, encoded
# once with the stock PyPI av 19.0.2 wheel's libvpx encoder.
VP8_KEYFRAME = base64.b64decode(
    "EAUAnQEqQAAwAABHCIWFiJmEiAICAnXVC/gP4A8pUxHgP4A/qBuIAKJJ8kaB/3FKIAD+/W6t"
    "7gRng/ZsDOyp4NU/ft2ODUeL+ytqvq95Sb/tiIAAAAAAAAf/88eAAAAAAAAAAA=="
)

failures: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def main() -> int:
    print(f"av {av.__version__}, FFmpeg {av.ffmpeg_version_info}")

    # --- licence / build-flavour gate ------------------------------------
    for name, meta in library_meta.items():
        cfg = meta["configuration"]
        lic = meta["license"]
        for flag in FORBIDDEN_CONFIGURE:
            check(flag not in cfg, f"{name}: configuration free of {flag}")
        for flag in REQUIRED_CONFIGURE:
            check(flag in cfg, f"{name}: configuration contains {flag}")
        check(lic.startswith("LGPL version 2.1"), f"{name}: licence is LGPL 2.1+ (got {lic!r})")

    avail = av.codecs_available
    for codec in REQUIRED_CODECS:
        check(codec in avail, f"codec available: {codec}")
    for codec in FORBIDDEN_CODECS:
        check(codec not in avail, f"codec absent: {codec}")

    # Exact inventory by direction: the only video codec is the libvpx VP8
    # decoder, and there is no video encoder at all.
    decoders, encoders = set(), set()
    for name in avail:
        for mode, bucket in (("r", decoders), ("w", encoders)):
            try:
                codec = av.Codec(name, mode)
            except Exception:
                continue
            bucket.add(name)
            if mode == "w":
                check(codec.type == "audio", f"encoder {name} is audio (got {codec.type})")
    check(decoders == EXPECTED_DECODERS,
          f"decoders == {sorted(EXPECTED_DECODERS)} (got {sorted(decoders)})")
    check(encoders == EXPECTED_ENCODERS,
          f"encoders == {sorted(EXPECTED_ENCODERS)} (got {sorted(encoders)})")
    vpx = av.Codec("libvpx", "r")
    check(vpx.type == "video" and "vp8" in vpx.long_name.lower(),
          f"libvpx decoder is VP8 video ({vpx.type}, {vpx.long_name!r})")
    for name, mode in (("libvpx", "w"), ("libvpx-vp9", "w"), ("libvpx-vp9", "r"),
                       ("vp8", "w"), ("vp9", "r"), ("vp9", "w")):
        try:
            av.Codec(name, mode)
        except Exception:
            check(True, f"av.Codec({name!r}, {mode!r}) unavailable")
        else:
            check(False, f"av.Codec({name!r}, {mode!r}) unavailable")
    # PyAV falls back from an unknown codec name to the codec *ID*, so "vp8"
    # (the native FFmpeg decoder, absent from codecs_available above) resolves
    # to whatever decoder serves AV_CODEC_ID_VP8 -- which must be libvpx.
    vp8_by_id = av.Codec("vp8", "r")
    check(vp8_by_id.name == "libvpx",
          f"VP8 codec id decodes via libvpx only (got {vp8_by_id.name!r})")

    # --- the exact voice path used by ApexRelay Pilot + aiortc ------------
    # 20 ms of 440 Hz s16 mono at 48 kHz, as produced by the Pilot microphone track.
    sample_rate = 48000
    samples = (np.sin(2 * np.pi * 440 * np.arange(960) / sample_rate) * 10000).astype(np.int16)
    frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
    frame.sample_rate = sample_rate
    frame.pts = 0

    # AudioResampler drives a libavfilter graph (abuffer/aformat/aresample/abuffersink).
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    out = resampler.resample(frame)
    check(bool(out) and out[0].to_ndarray().size > 0, "AudioResampler resample round-trip")

    # Opus encode/decode exactly as aiortc.codecs.opus does it.
    encoder = av.CodecContext.create("libopus", "w")
    encoder.bit_rate = 96000
    encoder.format = "s16"
    encoder.layout = "stereo"
    encoder.options = {"application": "voip"}
    encoder.sample_rate = sample_rate
    enc_resampler = av.AudioResampler(format="s16", layout="stereo", rate=sample_rate, frame_size=960)

    packets = []
    for resampled in enc_resampler.resample(frame):
        packets += encoder.encode(resampled)
    packets += encoder.encode(None)  # flush
    check(bool(packets), f"libopus encode produced packets ({len(packets)})")

    decoder = av.CodecContext.create("libopus", "r")
    decoder.format = "s16"
    decoder.layout = "stereo"
    decoder.sample_rate = sample_rate
    decoded = []
    for packet in packets:
        decoded += decoder.decode(packet)
    check(bool(decoded) and decoded[0].to_ndarray().size > 0,
          f"libopus decode produced audio ({len(decoded)} frames)")

    # --- the VP8 receive path used by aiortc's Vp8Decoder -----------------
    vp8 = av.CodecContext.create("libvpx", "r")
    frames = vp8.decode(av.Packet(VP8_KEYFRAME))
    check(len(frames) == 1, f"libvpx decoded the VP8 keyframe ({len(frames)} frame(s))")
    if frames:
        vf = frames[0]
        check((vf.width, vf.height) == (64, 48),
              f"VP8 frame is 64x48 (got {vf.width}x{vf.height})")
        # to_ndarray(rgb24) goes through libswscale, as aiortc consumers do.
        rgb = vf.to_ndarray(format="rgb24")
        left, right = rgb[24, 8], rgb[24, 56]
        check(left[0] > 200 and left[2] < 60 and right[2] > 200 and right[0] < 60,
              f"VP8 frame colours survive decode + swscale "
              f"(left={left.tolist()}, right={right.tolist()})")

    print(f"\n{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
