"""Exercise the offline lag detector with known synthetic offsets."""
from pathlib import Path
from runpy import run_path

import pytest

np = pytest.importorskip("numpy")
compare = run_path(str(Path(__file__).resolve().parents[1]/'scripts/probe_worker.py'))['compare']


@pytest.mark.parametrize("delay", [-512, 0, 1, 4098])
def test_relative_delay_with_opposed_stereo(delay):
    data = np.zeros(10000)
    data[1300:3500] = np.random.default_rng(83).normal(size=2200)
    original = np.stack([data, -data])
    lag, score = compare(original, np.roll(original, delay, axis=1))
    assert lag == delay and score == pytest.approx(1.0)


def test_reject_silence_and_mismatched_duration():
    silent = np.zeros((2, 4800))
    with pytest.raises(ValueError, match='silent'):
        compare(silent, silent)
    with pytest.raises(ValueError, match='frame counts'):
        compare(silent, silent[:, :-1])
