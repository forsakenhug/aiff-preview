# AIFF Preview

Generate a browser-friendly PCM WAV copy for preview when your library accepts AIFF, but the preview player only accepts WAV. This is a file-format conversion, not a resample or lossy re-encode.

```sh
python aiff_preview.py track.aiff preview.wav
```

The original stays untouched. The output path must be new: the tool won't replace another preview. Audio is read in bounded blocks. No FFmpeg, third-party Python packages, or deprecated `aifc` module required.

**Supported:** uncompressed AIFF, mono/stereo integer PCM, 8/16/24/32 bits, integer sample rates, ordinary unblocked sound chunks. WAV retains channel count, rate, sample width and sample values. The container changes from big-endian AIFF to little-endian WAV (8-bit changes from signed to unsigned storage).

**Not supported:** AIFF-C, float PCM, clipping/resampling, multichannel files, or AIFF metadata such as text and loop markers. This is meant for a derived preview file, not an archival replacement. Python 3.10+.

```sh
python -m unittest -v
```
