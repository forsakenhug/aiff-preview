"""Write an uncompressed AIFF track to a separate PCM WAV preview."""
import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import struct
import sys


@dataclass
class Audio:
    channels: int
    frames: int
    width: int
    rate: int
    start: int


def read_exact(stream, n):
    data = stream.read(n)
    if len(data) != n:
        raise ValueError("truncated AIFF data")
    return data


def sample_rate(data):
    sign_exponent, mantissa = struct.unpack(">HQ", data)
    exponent = sign_exponent - 16383 - 63
    if not -63 <= exponent <= -43 or mantissa < (1 << 63):
        raise ValueError("unsupported AIFF sample rate")
    value, remainder = divmod(mantissa, 1 << -exponent)
    if remainder or not 1 <= value <= 768000:
        raise ValueError("WAV preview requires an integer sample rate up to 768000 Hz")
    return value


def parse(stream):
    file_size = os.fstat(stream.fileno()).st_size
    tag, size, variant = struct.unpack(">4sI4s", read_exact(stream, 12))
    if tag != b"FORM" or variant != b"AIFF":
        raise ValueError("expected uncompressed AIFF; AIFF-C is not supported")
    end = 8 + size
    if end < 12 or end != file_size:
        raise ValueError("AIFF FORM size does not match the file")
    common = sound = None
    while stream.tell() < end:
        if end - stream.tell() < 8:
            raise ValueError("incomplete chunk header")
        name, n = struct.unpack(">4sI", read_exact(stream, 8))
        start = stream.tell()
        next_chunk = start + n + n % 2
        if next_chunk > end:
            raise ValueError("chunk extends past FORM")
        if name == b"COMM":
            if common is not None or n != 18:
                raise ValueError("expected one standard AIFF COMM chunk")
            channels, frames, bits = struct.unpack(">HIH", read_exact(stream, 8))
            rate = sample_rate(read_exact(stream, 10))
            if not 1 <= channels <= 2 or bits not in (8, 16, 24, 32) or not frames:
                raise ValueError("supports mono/stereo 8-, 16-, 24-, or 32-bit integer PCM with audio")
            common = channels, frames, bits // 8, rate
        if name == b"SSND":
            if sound is not None or n < 8:
                raise ValueError("expected one complete AIFF SSND chunk")
            offset, block = struct.unpack(">II", read_exact(stream, 8))
            if block or offset > n - 8:
                raise ValueError("invalid offset or unsupported blocked AIFF sound")
            sound = start + 8 + offset, n - 8 - offset
        stream.seek(next_chunk)
    if common is None or sound is None:
        raise ValueError("missing COMM or SSND chunk")
    channels, frames, width, rate = common
    payload = channels * frames * width
    if payload != sound[1] or payload + payload % 2 > 0xffffffff - 36:
        raise ValueError("sample count does not match SSND or is too large for WAV")
    return Audio(channels, frames, width, rate, sound[0])


def pcm_to_wav(data, width):
    if width == 1:
        return data.translate(bytes(n ^ 128 for n in range(256)))
    result = bytearray(len(data))
    for i in range(width):
        result[i::width] = data[width - 1 - i::width]
    return result


def convert(source, output):
    if output.suffix.lower() != ".wav":
        raise ValueError("the output must end in .wav")
    with source.open("rb") as stream:
        audio = parse(stream)
        stream.seek(audio.start)
        left = audio.frames * audio.channels * audio.width
        block = 32768 * audio.channels * audio.width
        with output.open("xb") as dest:
            try:
                pad = left % 2
                frame_size = audio.channels * audio.width
                dest.write(struct.pack(
                    "<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + left + pad, b"WAVE",
                    b"fmt ", 16, 1, audio.channels, audio.rate, audio.rate * frame_size,
                    frame_size, audio.width * 8, b"data", left,
                ))
                while left:
                    data = read_exact(stream, min(block, left))
                    dest.write(pcm_to_wav(data, audio.width))
                    left -= len(data)
                if pad:
                    dest.write(b"\x00")
            except (OSError, ValueError):
                dest.close()
                output.unlink()
                raise
    return audio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="new WAV file; never overwritten")
    args = parser.parse_args()
    try:
        audio = convert(args.source, args.output)
    except (OSError, ValueError) as error:
        print(f"aiff-preview: {error}", file=sys.stderr)
        return 1
    print(f"{args.output.name}: {audio.channels} channel(s), {audio.rate} Hz, "
          f"{audio.width * 8}-bit, {audio.frames} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
