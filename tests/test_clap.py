"""Synthetic spike sequences for the clap detector."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from auratron.clap import ClapDetector, ClapEvent

SPIKE = 0.9
QUIET = 0.01


def run(detector, frames):
    """frames: list of (t, peak). Returns list of events fired."""
    events = []
    for t, peak in frames:
        ev = detector.feed(t, peak)
        if ev:
            events.append(ev)
    return events


def frames_for(clap_times, until):
    frames = [(t, SPIKE) for t in clap_times]
    t = 0.0
    while t <= until:  # quiet poll frames every 50ms
        frames.append((round(t, 3), QUIET))
        t += 0.05
    return sorted(frames)


def test_double_clap_wakes():
    d = ClapDetector()
    events = run(d, frames_for([1.0, 1.4], until=3.0))
    assert events == [ClapEvent.WAKE]


def test_triple_clap_sleeps_not_wakes():
    d = ClapDetector()
    events = run(d, frames_for([1.0, 1.35, 1.7], until=3.5))
    assert events == [ClapEvent.SLEEP]


def test_single_clap_ignored():
    d = ClapDetector()
    assert run(d, frames_for([1.0], until=3.0)) == []


def test_slow_claps_ignored():
    d = ClapDetector()
    assert run(d, frames_for([1.0, 2.2], until=4.0)) == []


def test_too_fast_second_spike_is_echo():
    # 80ms apart = one clap ringing / echo, not a deliberate double.
    d = ClapDetector()
    assert run(d, frames_for([1.0, 1.08], until=3.0)) == []


def test_quiet_frames_never_trigger():
    d = ClapDetector()
    assert run(d, frames_for([], until=5.0)) == []


def test_below_threshold_ignored():
    d = ClapDetector()
    frames = [(1.0, 0.1), (1.4, 0.1), (2.5, QUIET)]
    assert run(d, frames) == []


def test_barge_in_while_speaking():
    d = ClapDetector()
    d.set_speaking(True)
    assert d.feed(1.0, SPIKE) is ClapEvent.BARGE_IN
    d.set_speaking(False)
    # And normal double-clap works again afterwards.
    events = run(d, frames_for([3.0, 3.4], until=5.5))
    assert events == [ClapEvent.WAKE]


def test_calibration_raises_threshold_in_noisy_room():
    d = ClapDetector()
    threshold = d.calibrate([0.08] * 40)  # fan noise
    assert threshold > 0.18
    # A spike that would trigger in a quiet room no longer does.
    assert run(d, [(1.0, 0.35), (1.4, 0.35), (2.6, QUIET)]) == []
    # A real loud clap still does.
    assert run(d, frames_for([4.0, 4.4], until=6.5)) == [ClapEvent.WAKE]


def test_two_separate_double_claps():
    d = ClapDetector()
    events = run(d, frames_for([1.0, 1.4, 5.0, 5.4], until=7.5))
    assert events == [ClapEvent.WAKE, ClapEvent.WAKE]
