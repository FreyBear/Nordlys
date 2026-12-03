"""Block mixer for the four transition types.

Crossfade is equal-power. Bass swap is a 3-band split (RBJ cookbook
filters, public domain) so the lows can trade before the rest of the
spectrum. Echo-out is a dotted-eighth delay whose wet mix rises from
silence, so the join does not step. A cut ramps across 8 ms.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from nordlys_engine.transitions.planner import CUT_RAMP_MS, KINDS

_LOW_HZ = 150.0
_HIGH_HZ = 4000.0


@dataclass
class _Biquad:
    b0: float = 1.0
    b1: float = 0.0
    b2: float = 0.0
    a1: float = 0.0
    a2: float = 0.0
    z1: float = 0.0
    z2: float = 0.0

    def process(self, samples: np.ndarray) -> np.ndarray:
        out = np.empty(samples.shape[0], dtype=np.float32)
        z1, z2 = self.z1, self.z2
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        for index, sample in enumerate(samples):
            value = float(sample)
            rendered = b0 * value + z1
            z1 = b1 * value - a1 * rendered + z2
            z2 = b2 * value - a2 * rendered
            out[index] = rendered
        self.z1, self.z2 = z1, z2
        return out


@dataclass
class _Split:
    low: _Biquad
    high: _Biquad

    def bands(self, channel: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        low = self.low.process(channel)
        high = self.high.process(channel)
        mid = channel - low - high
        return low, mid, high


@dataclass
class Echo:
    """One delay line per channel. The buffer starts empty."""

    delay_samples: int
    feedback: float = 0.4
    buf: np.ndarray = field(init=False)
    pos: int = 0

    def __post_init__(self) -> None:
        if self.delay_samples < 1:
            raise ValueError("echo delay must be at least one sample")
        self.buf = np.zeros((self.delay_samples, 2), dtype=np.float32)

    def step(self, sample: np.ndarray) -> np.ndarray:
        delayed = self.buf[self.pos].copy()
        self.buf[self.pos] = sample + delayed * self.feedback
        self.pos += 1
        if self.pos >= self.delay_samples:
            self.pos = 0
        return delayed


@dataclass
class MixState:
    """Filter and delay memory for one transition. Create it when the plan starts."""

    sample_rate: int
    bpm: float
    kind: str
    outgoing: tuple[_Split, _Split]
    incoming: tuple[_Split, _Split]
    echo: Echo

    @classmethod
    def create(cls, sample_rate: int, bpm: float, kind: str) -> MixState:
        if kind not in KINDS:
            raise ValueError(f"unknown transition {kind}")
        if sample_rate <= 0 or bpm <= 0:
            raise ValueError("sample_rate and bpm must be positive")
        beat_samples = max(1, int(round(sample_rate * 60.0 / bpm)))
        delay = max(1, int(round(beat_samples * 0.75)))
        return cls(
            sample_rate=sample_rate,
            bpm=bpm,
            kind=kind,
            outgoing=(_split(sample_rate), _split(sample_rate)),
            incoming=(_split(sample_rate), _split(sample_rate)),
            echo=Echo(delay),
        )


def mix_block(
    outgoing: np.ndarray,
    incoming: np.ndarray,
    *,
    kind: str,
    into_sample: int,
    total_samples: int,
    state: MixState,
) -> np.ndarray:
    """Mix one block. Both arrays are ``(frames, 2)`` float32."""
    if kind not in KINDS:
        raise ValueError(f"unknown transition {kind}")
    left = _stereo(outgoing)
    right = _fit(incoming, left.shape[0])
    frames = left.shape[0]
    if frames == 0:
        return left
    ramp_samples = max(1, int(round(state.sample_rate * CUT_RAMP_MS / 1000)))
    span = max(1, total_samples)
    if kind == "bass_swap":
        return _bass_swap(left, right, into_sample, span, ramp_samples, state)
    out = np.empty_like(left)
    echo = kind == "echo_out"
    for index in range(frames):
        progress = min(1.0, max(0.0, (into_sample + index) / span))
        out_gain, in_gain, wet = _gains(kind, progress, into_sample + index, ramp_samples)
        sample = left[index] * out_gain[3] + right[index] * in_gain[3]
        if echo and wet > 0.0:
            delayed = state.echo.step(sample)
            sample = sample * (1.0 - wet) + delayed * wet
        out[index] = sample
    return out.astype(np.float32)


def _bass_swap(
    left: np.ndarray,
    right: np.ndarray,
    into_sample: int,
    span: int,
    ramp_samples: int,
    state: MixState,
) -> np.ndarray:
    outgoing_bands = _bands(state.outgoing, left)
    incoming_bands = _bands(state.incoming, right)
    out = np.empty_like(left)
    for index in range(left.shape[0]):
        progress = min(1.0, max(0.0, (into_sample + index) / span))
        out_gain, in_gain, _wet = _gains("bass_swap", progress, into_sample + index, ramp_samples)
        sample = np.zeros(2, dtype=np.float32)
        for channel in range(2):
            sample[channel] = (
                out_gain[0] * outgoing_bands[channel][0][index]
                + out_gain[1] * outgoing_bands[channel][1][index]
                + out_gain[2] * outgoing_bands[channel][2][index]
                + in_gain[0] * incoming_bands[channel][0][index]
                + in_gain[1] * incoming_bands[channel][1][index]
                + in_gain[2] * incoming_bands[channel][2][index]
            )
        out[index] = sample
    return out


def _bands(
    splits: tuple[_Split, _Split], audio: np.ndarray
) -> tuple[tuple[np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray, np.ndarray]]:
    return (
        splits[0].bands(audio[:, 0]),
        splits[1].bands(audio[:, 1]),
    )


def _fit(audio: np.ndarray, frames: int) -> np.ndarray:
    right = _stereo(audio)
    if right.shape[0] == frames:
        return right
    fitted = np.zeros((frames, 2), dtype=np.float32)
    take = min(frames, right.shape[0])
    fitted[:take] = right[:take]
    return fitted


def _gains(
    kind: str, progress: float, into_sample: int, ramp_samples: int
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float], float]:
    """Low, mid, high and broadband gains for the outgoing and incoming decks."""
    if kind == "cut":
        ramp = min(1.0, into_sample / ramp_samples)
        out_level = math.cos(ramp * math.pi / 2)
        in_level = math.sin(ramp * math.pi / 2)
        return _flat(out_level), _flat(in_level), 0.0
    if kind == "crossfade":
        out_level = math.cos(progress * math.pi / 2)
        in_level = math.sin(progress * math.pi / 2)
        return _flat(out_level), _flat(in_level), 0.0
    if kind == "echo_out":
        out_level = math.cos(progress * math.pi / 2)
        in_level = math.sin(progress * math.pi / 2)
        wet = min(0.55, progress * 1.2)
        return _flat(out_level), _flat(in_level), wet
    swap = min(1.0, progress / 0.35) if progress < 0.35 else 1.0
    fade = 0.0 if progress < 0.35 else min(1.0, (progress - 0.35) / 0.65)
    out_rest = math.cos(fade * math.pi / 2)
    in_rest = math.sin(fade * math.pi / 2)
    outgoing = (1.0 - swap, out_rest, out_rest, out_rest)
    incoming = (swap, in_rest, in_rest, in_rest)
    return outgoing, incoming, 0.0


def _flat(level: float) -> tuple[float, float, float, float]:
    return (level, level, level, level)


def _stereo(audio: np.ndarray) -> np.ndarray:
    data = np.asarray(audio, dtype=np.float32)
    if data.ndim != 2 or data.shape[1] != 2:
        raise ValueError("audio must have shape (frames, 2)")
    return np.ascontiguousarray(data)


def _split(sample_rate: int) -> _Split:
    return _Split(
        _biquad(_LOW_HZ, sample_rate, lowpass=True), _biquad(_HIGH_HZ, sample_rate, lowpass=False)
    )


def _biquad(frequency: float, sample_rate: int, *, lowpass: bool) -> _Biquad:
    """Butterworth lowpass or highpass from the Audio EQ Cookbook."""
    omega = 2.0 * math.pi * frequency / sample_rate
    cosine = math.cos(omega)
    sine = math.sin(omega)
    alpha = sine / (2.0 * 0.70710678118)
    if lowpass:
        b0 = (1.0 - cosine) / 2.0
        b1 = 1.0 - cosine
        b2 = (1.0 - cosine) / 2.0
    else:
        b0 = (1.0 + cosine) / 2.0
        b1 = -(1.0 + cosine)
        b2 = (1.0 + cosine) / 2.0
    a0 = 1.0 + alpha
    a1 = -2.0 * cosine
    a2 = 1.0 - alpha
    return _Biquad(b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)
