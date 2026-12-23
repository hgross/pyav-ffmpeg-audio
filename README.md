# wheels branch

Prebuilt `av` (PyAV 16.1.0) wheels linked against the **LGPL-2.1-or-later
FFmpeg 8.0** built by this repository, in two flavours:

- `+lgpl.audio.N` — audio-only (build recipe: the `audio-lgpl` branch);
- `+lgpl.vp8.N` — the same audio build plus exactly one video component, the
  decode-only libvpx VP8 decoder (`libvpx_vp8`, runtime name `libvpx`); no
  video encoder, no VP9 (build recipe: the `video-vp8-libvpx` branch).

See the releases for the FFmpeg dev tarballs and the matching
FFmpeg/libopus/libvpx source archives.

The wheels live on a git branch rather than as release assets because GitHub
release asset names mangle the `+` of PEP 440 local versions.

**This branch is append-only and must never be force-pushed or rewritten** —
consumers pin wheels by commit SHA, and rewriting history would eventually let
GitHub garbage-collect the pinned commits and 404 every consumer.

Consume them via SHA-pinned raw URLs so the artifact can never change under
you, e.g. in `uv`:

```toml
[tool.uv.sources]
av = [
  { url = "https://raw.githubusercontent.com/hgross/pyav-ffmpeg-audio/<commit-sha>/av-16.1.0+lgpl.audio.1-cp312-cp312-win_amd64.whl", marker = "sys_platform == 'win32' and python_full_version < '3.13'" },
]
```

Built by the `build` workflow. `+lgpl.audio.1`: win_amd64/macosx_14_0_arm64
from run 28967206168, macosx_11_0_x86_64/manylinux_2_28 from run 28974964723;
every wheel passed that branch's `scripts/wheel_smoke_test.py` (no GPL
configure flags, no video codecs, working libopus/resampler audio path).
`+lgpl.vp8.1`: all ten wheels from run 47948255835 (attempt 2), commit
`c94fda67e7811fd247a85ec25f780fba8acca207` on `video-vp8-libvpx`; every wheel
passed that branch's smoke test (no GPL configure flags, exact codec
inventory — the libvpx VP8 decoder is the only video codec and there is no
video encoder — working libopus/resampler audio path, an embedded VP8
keyframe decoding through libvpx + swscale). `+lgpl.vp8.2`: FFmpeg 8.0.3,
libvpx 1.17.0, libopus 1.6.1, commit `50cfa3bba111d8006c0d262edcf5f724a03e74e4`,
from run 51126756511, except macosx_14_0_arm64 from run 51269709190 (same build
scripts, one-job workflow); same smoke test. Integrity: see `SHA256SUMS`.
