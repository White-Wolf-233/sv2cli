"""Measure timing repeatability of retained short WAVs, without moving any audio.

Use the same project, voice, format and render settings. Pass a cold reference
first, then one or more repeats. Any nonzero best lag fails this regression.
"""
import argparse
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from sv2cli.timing import read_pcm


def compare(reference, candidate):
    """Normalized linear correlation. Positive lag means the candidate is late."""
    if reference.shape != candidate.shape or reference.ndim != 2:
        raise ValueError('Expected matching channel and frame counts')
    # Accumulate per-channel products so opposite-polarity stereo does not cancel.
    frames = reference.shape[1]
    length = 1 << (2 * frames - 1).bit_length()
    spectrum = sum(np.fft.rfft(y, length) * np.conj(np.fft.rfft(x, length))
                   for x, y in zip(reference, candidate))
    scale = np.sqrt(np.sum(reference**2) * np.sum(candidate**2))
    if not np.isfinite(scale) or scale == 0:
        raise ValueError('Empty, silent or non-finite probe')
    correlation = np.fft.irfft(spectrum, length) / scale
    peak = int(np.argmax(correlation))
    return peak if peak < frames else peak - length, float(correlation[peak])


def read(path):
    with wave.open(str(path), 'rb') as stream:
        if stream.getnframes() > 30 * stream.getframerate():
            raise ValueError('Use an isolated probe of at most 30 seconds')
    return read_pcm(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidates', type=Path, nargs='+')
    args = parser.parse_args()
    original, rate, bits = read(args.reference)
    results = []
    for path in args.candidates:
        audio, sr, depth = read(path)
        if (rate, bits) != (sr, depth):
            raise ValueError(f'Format differs: {path}')
        lag, peak = compare(original, audio)
        results.append(dict(path=str(path), lagSamples=lag, lagMs=1000 * lag / rate,
                            correlation=peak, passed=lag == 0 and peak >= .9999))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(row['passed'] for row in results) else 1


if __name__ == '__main__':
    sys.exit(main())
