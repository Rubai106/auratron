"""Local clap detection: double-clap wake, triple-clap sleep, barge-in.

Pure logic, no audio dependencies, so it is fully unit-testable.
Feed it (timestamp_seconds, peak_amplitude_0_to_1) frames from the mic.
Audio never leaves the machine for this stage.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from enum import Enum


class ClapEvent(Enum):
    WAKE = "wake"          # double clap while idle
    SLEEP = "sleep"        # triple clap
    BARGE_IN = "barge_in"  # any clap while TTS is speaking


@dataclass
class ClapConfig:
    # A frame is a "spike" if peak exceeds max(absolute, noise_floor * ratio).
    absolute_threshold: float = 0.18
    noise_ratio: float = 5.0
    # Ignore further spikes for this long after one (a clap rings ~50-100ms).
    refractory_s: float = 0.14
    # Valid gap between claps in a sequence.
    min_gap_s: float = 0.16
    max_gap_s: float = 0.85
    # After the 2nd clap, wait this long for a possible 3rd before firing WAKE.
    triple_wait_s: float = 0.55


@dataclass
class ClapDetector:
    config: ClapConfig = field(default_factory=ClapConfig)
    speaking: bool = False

    _noise_floor: float = 0.01
    _last_spike_at: float = -1e9
    _claps: list[float] = field(default_factory=list)

    # -- calibration -----------------------------------------------------
    def calibrate(self, ambient_peaks: list[float]) -> float:
        """Set noise floor from ~2s of room tone. Returns the spike threshold."""
        if ambient_peaks:
            # Median is robust against a stray noise during calibration.
            self._noise_floor = max(statistics.median(ambient_peaks), 0.002)
        return self.threshold

    @property
    def threshold(self) -> float:
        return min(0.95, max(self.config.absolute_threshold,
                             self._noise_floor * self.config.noise_ratio))

    def set_speaking(self, speaking: bool) -> None:
        self.speaking = speaking
        if speaking:
            self._claps.clear()

    # -- main entry ------------------------------------------------------
    def feed(self, now: float, peak: float) -> ClapEvent | None:
        """Feed one mic frame. Returns an event when one is decided."""
        # Slowly track room tone from non-spike frames.
        if peak < self.threshold:
            self._noise_floor = 0.98 * self._noise_floor + 0.02 * max(peak, 0.001)
            return self._poll(now)

        # Spike frame.
        if now - self._last_spike_at < self.config.refractory_s:
            return None  # same clap still ringing
        self._last_spike_at = now

        if self.speaking:
            self._claps.clear()
            return ClapEvent.BARGE_IN

        # Drop stale claps outside the sequence window.
        self._claps = [t for t in self._claps
                       if now - t <= self.config.max_gap_s * 2]
        if self._claps and now - self._claps[-1] < self.config.min_gap_s:
            return None  # too fast to be a deliberate second clap (echo/slam)
        self._claps.append(now)

        if len(self._claps) >= 3:
            gaps_ok = all(
                self.config.min_gap_s <= b - a <= self.config.max_gap_s
                for a, b in zip(self._claps[-3:], self._claps[-2:])
            )
            self._claps.clear()
            return ClapEvent.SLEEP if gaps_ok else None
        return None  # 1st clap: wait; 2nd clap: wait to rule out a 3rd

    def _poll(self, now: float) -> ClapEvent | None:
        """Fire WAKE once a double clap is old enough that no 3rd is coming."""
        if len(self._claps) == 2 and now - self._claps[-1] >= self.config.triple_wait_s:
            gap = self._claps[1] - self._claps[0]
            self._claps.clear()
            if self.config.min_gap_s <= gap <= self.config.max_gap_s:
                return ClapEvent.WAKE
        if len(self._claps) == 1 and now - self._claps[0] > self.config.max_gap_s:
            self._claps.clear()  # lone clap, forget it
        return None

    def poll(self, now: float) -> ClapEvent | None:
        """Call periodically (e.g. every mic frame) so WAKE can fire."""
        return self._poll(now)
