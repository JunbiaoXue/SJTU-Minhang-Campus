#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
「方寸交大 / A CAMPUS IN MINIATURE」— original procedural score
================================================================

96 BPM, 4/4, 94 beats = 58.75 s = exactly 2 820 000 samples @ 48 kHz.
Every sample in score.wav is generated from this file (no samples, no audio
assets, no network).  Run:

    python3 score.py            # writes score.wav (+ analysis.json, optional stems)
    python3 score.py --no-stems

Design outline
--------------
Beat 0 is t=0, 1 beat = 0.625 s, 1 bar = 2.5 s.  Shot cuts are hard sync
points (see SECTIONS).  Harmony is  Dm(add9) / Bbmaj9 / F(add9) / C(add9) /
Gm(add9) in F major (D minor relative), resolving to Fmaj9 at beat 88
(55.0 s), exactly when the end card lands.

The mix is built from 25+ synthesised layers: sub bass, side-chained bass
pulse, detuned-saw string pad with automatic filtering + stereo chorus,
opening / halo pad, formant choir pad, FM glass bell theme, glass lead,
plucked arpeggio (8th -> 16th -> 32nd densification), octave arp glitter,
water mallets + droplets, guzheng-like pentatonic plucks, xiao-like breathy
lead, soft kick, heartbeat / data pulse, clap & snare, rim/snap, closed /
open hats, shaker, snare rolls, impacts (sub boom + noise crash), braam-lite,
noise risers / reverse sweeps, whooshes, air noise bed, sparkle grains.

All the synthesis is deterministic (fixed seeds) and original.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
from scipy import signal

# =============================================================================
# 0. Constants / timing / harmony
# =============================================================================

SR = 48000
BPM = 96.0
BEAT = 60.0 / BPM              # 0.625 s
BAR = 4.0 * BEAT               # 2.5 s
SPB = 30000                    # samples per beat (exact)
N = 2820000                    # 94 beats * 30000 -> 58.75 s
DUR = N / SR                   # 58.75
FPS = 24
SEED = 960625
HERE = Path(__file__).resolve().parent
OUT_WAV = HERE / "score.wav"
STEMS = HERE / "stems"


def mtof(m):
    """MIDI note number -> Hz."""
    return 440.0 * 2.0 ** ((np.asarray(m, dtype=float) - 69.0) / 12.0)


CHORDS = {
    # bass: sub-bass MIDI note; pad: warm chord voicing; arp: 8-note chord-tone ladder
    "Dm9":    dict(bass=38, pad=[50, 57, 65, 72, 76], arp=[62, 65, 69, 72, 74, 76, 77, 81]),
    "Bbmaj9": dict(bass=34, pad=[46, 53, 62, 69, 72], arp=[58, 62, 65, 69, 72, 74, 77, 81]),
    "Bbadd9": dict(bass=34, pad=[46, 53, 62, 65, 72], arp=[58, 62, 65, 67, 72, 74, 77, 79]),
    "Fmaj9":  dict(bass=41, pad=[53, 57, 60, 67, 76], arp=[65, 67, 69, 72, 76, 79, 81, 84]),
    "Fadd9":  dict(bass=41, pad=[53, 57, 60, 67, 72], arp=[65, 67, 69, 72, 77, 79, 81, 84]),
    "Cadd9":  dict(bass=36, pad=[48, 55, 64, 67, 74], arp=[60, 62, 64, 67, 72, 74, 76, 79]),
    "Gmadd9": dict(bass=43, pad=[43, 50, 58, 65, 69], arp=[55, 58, 62, 65, 67, 69, 74, 79]),
}

# (start beat, end beat, chord).  Chord changes deliberately land on every shot cut.
CHORD_TL = [
    (8, 12, "Dm9"), (12, 16, "Bbmaj9"), (16, 20, "Fmaj9"),
    (20, 24, "Cadd9"), (24, 27, "Dm9"),
    (27, 30, "Bbmaj9"), (30, 34, "Fadd9"),
    (34, 37, "Dm9"), (37, 39, "Cadd9"),
    (39, 42, "Bbadd9"), (42, 45, "Fadd9"),
    (45, 48, "Dm9"), (48, 52, "Bbmaj9"),
    (52, 56, "Gmadd9"), (56, 58, "Cadd9"),
    (58, 62, "Fadd9"), (62, 64, "Cadd9"),
    (64, 68, "Dm9"), (68, 70, "Cadd9"),
    (70, 74, "Bbadd9"), (74, 78, "Cadd9"),
    (78, 82, "Fadd9"), (82, 86, "Bbadd9"), (86, 88, "Cadd9"),
    (88, 94, "Fmaj9"),
]

# editorial sections (frames @24 fps are given for the picture editor)
SECTIONS = [
    ("INTRO", 0, 8, 0, 120, "blueprint -> golden title"),
    ("S01", 8, 20, 120, 300, "glass diorama panorama"),
    ("S02", 20, 27, 300, 405, "East Gate"),
    ("S03", 27, 34, 405, 510, "New Library"),
    ("S04", 34, 39, 510, 585, "Huo Yingdong Sports Centre"),
    ("S05", 39, 45, 585, 675, "student residence roofs"),
    ("S06", 45, 52, 675, 780, "Siyuan Lake"),
    ("S07", 52, 58, 780, 870, "Baoyugang Library"),
    ("S08", 58, 64, 870, 960, "Siyuan Gate"),
    ("S09", 64, 70, 960, 1050, "South Gate / Arc de Triomphe"),
    ("S10", 70, 78, 1050, 1170, "Central Lawn & Zhiyuan Lake"),
    ("S11", 78, 88, 1170, 1320, "final ascent panorama"),
    ("END", 88, 94, 1320, 1410, "end card: A CAMPUS IN MINIATURE"),
]


def chord_at(b):
    for b0, b1, ch in CHORD_TL:
        if b0 <= b < b1:
            return CHORDS[ch]
    return CHORDS["Fmaj9"]


# =============================================================================
# 1. Small DSP toolbox
# =============================================================================

def db(x):
    return 20.0 * np.log10(np.maximum(np.asarray(x, dtype=float), 1e-15))


def rms(x):
    x = np.asarray(x)
    return float(np.sqrt(np.mean(np.square(x.astype(np.float64)))))


def peak(x):
    return float(np.max(np.abs(x)))


def lpf(x, fc, order=2):
    sos = signal.butter(order, min(fc, SR * 0.49), btype="lowpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def hpf(x, fc, order=2):
    sos = signal.butter(order, fc, btype="highpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def bpf(x, lo, hi, order=2):
    sos = signal.butter(order, [lo, min(hi, SR * 0.49)], btype="bandpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def fade_env(n, attack, release):
    """Raised-cosine attack/release gain envelope of n samples."""
    env = np.ones(n, dtype=np.float64)
    a = min(n, max(0, int(round(attack * SR))))
    r = min(n, max(0, int(round(release * SR))))
    if a > 0:
        env[:a] *= np.sin(np.linspace(0.0, np.pi / 2.0, a)) ** 2
    if r > 0:
        env[n - r:] *= np.cos(np.linspace(0.0, np.pi / 2.0, r)) ** 2
    return env


def norm_peak(x, p=0.98):
    m = peak(x)
    return x * (p / m) if m > 1e-12 else x


def norm_rms(x, target_db=-20.0):
    r = rms(x)
    return x * (10.0 ** (target_db / 20.0) / r) if r > 1e-15 else x


def automation(points, smooth_s=0.0):
    """Piecewise linear automation over the whole 94-beat timeline (points in beats)."""
    xb = np.arange(N, dtype=np.float64) / SPB
    xs = np.array([p[0] for p in points], dtype=float)
    ys = np.array([p[1] for p in points], dtype=float)
    v = np.interp(xb, xs, ys)
    if smooth_s > 0:
        w = int(smooth_s * SR) | 1
        ker = np.hanning(w)
        ker /= ker.sum()
        v = np.convolve(v, ker, mode="same")
    return v


def place(buf, beat, sig, gain=1.0, pan=0.0):
    """Add a mono or stereo signal into a stereo buffer at beat position.
    pan in [-1, 1]; equal-power for mono, balance for stereo."""
    i = int(round(beat * SPB))
    if i >= N:
        return
    if i < 0:
        sig = sig[-i:]
        i = 0
    m = min(len(sig), N - i)
    if m <= 0:
        return
    s = sig[:m]
    if s.ndim == 1:
        ang = (pan + 1.0) * np.pi / 4.0
        buf[i:i + m, 0] += s * (np.cos(ang) * gain)
        buf[i:i + m, 1] += s * (np.sin(ang) * gain)
    else:
        if pan != 0.0:
            ang = (pan + 1.0) * np.pi / 4.0
            bl = min(1.0, np.cos(ang) * math.sqrt(2.0))
            br = min(1.0, np.sin(ang) * math.sqrt(2.0))
            s = np.stack([s[:, 0] * bl, s[:, 1] * br], axis=1)
        buf[i:i + m] += s * gain


# =============================================================================
# 2. Instruments
# =============================================================================

def pad_chord(notes, dur, seed, attack=0.14, release=0.35):
    """Detuned 4-voice-per-note sawtooth ensemble, wide stereo.  Returns (n,2)."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    L = np.zeros(n)
    R = np.zeros(n)
    dets = (-8.0, -2.5, 2.5, 8.0)
    pans = (-0.82, -0.27, 0.27, 0.82)
    for m in notes:
        f = float(mtof(m))
        for d, p in zip(dets, pans):
            ph = rng.uniform(0.0, 2.0 * np.pi)
            s = signal.sawtooth(2.0 * np.pi * f * (2.0 ** (d / 1200.0)) * t + ph)
            rate = rng.uniform(0.04, 0.15)
            dep = rng.uniform(0.03, 0.085)
            s *= 1.0 + dep * np.sin(2.0 * np.pi * rate * t + rng.uniform(0, 2 * np.pi))
            ang = (p + 1.0) * np.pi / 4.0
            L += s * np.cos(ang)
            R += s * np.sin(ang)
    sig = np.stack([L, R], axis=1) / np.sqrt(len(notes) * len(dets))
    sig *= fade_env(n, attack, release)[:, None]
    return sig


def intro_drone(notes, dur, seed, attack=2.6, release=0.45):
    """Dark, slowly opening drone for the intro (low-passed saw ensemble)."""
    sig = pad_chord(notes, dur, seed, attack=attack, release=release)
    sig = lpf(sig, 820, 2)
    sig = hpf(sig, 40, 2)
    n = len(sig)
    t = np.arange(n) / SR
    sig *= (1.0 + 0.10 * np.sin(2 * np.pi * 0.21 * t + 0.4))[:, None]
    return sig


def halo_chord(notes, dur, seed, attack=0.45, release=0.9):
    """Sparse high sine-triangle halo, two detuned voices per note."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    L = np.zeros(n)
    R = np.zeros(n)
    for m in notes:
        f = float(mtof(m))
        for det, p in ((-4.0, -0.62), (4.0, 0.62)):
            ph = rng.uniform(0, 2 * np.pi)
            w = 2 * np.pi * f * (2.0 ** (det / 1200.0)) * t + ph
            s = np.sin(w) + 0.16 * np.sin(2 * w + 0.3) + 0.045 * np.sin(3 * w + 0.7)
            s *= 0.86 + 0.14 * np.sin(2 * np.pi * rng.uniform(0.07, 0.17) * t + rng.uniform(0, 6.28))
            ang = (p + 1.0) * np.pi / 4.0
            L += s * np.cos(ang)
            R += s * np.sin(ang)
    sig = np.stack([L, R], axis=1) / np.sqrt(max(1, len(notes)) * 2.0)
    sig *= fade_env(n, attack, release)[:, None]
    return sig


def vowel_chord(notes, dur, seed, attack=0.55, release=0.9):
    """Soft 'aah' formant choir pad built from detuned saws + three formants."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    L = np.zeros(n)
    R = np.zeros(n)
    for m in notes:
        f = float(mtof(m))
        for det, p in ((-5.0, -0.45), (5.0, 0.45)):
            ph = rng.uniform(0, 2 * np.pi)
            w = 2 * np.pi * f * (2.0 ** (det / 1200.0)) * t + ph
            w += 0.22 * np.sin(2 * np.pi * 4.9 * t + rng.uniform(0, 6.28))  # gentle vibrato
            s = signal.sawtooth(w)
            ang = (p + 1.0) * np.pi / 4.0
            L += s * np.cos(ang)
            R += s * np.sin(ang)
    x = np.stack([L, R], axis=1) / np.sqrt(max(1, len(notes)) * 2.0)
    out = np.zeros_like(x)
    # vowel-like formants (warm "ah/aw" hybrid)
    for fc, bw, wgt in ((380.0, 0.22, 1.0), (860.0, 0.24, 0.55), (2400.0, 0.30, 0.18)):
        sos = signal.butter(2, [fc * (1 - bw), fc * (1 + bw)], btype="bandpass", fs=SR, output="sos")
        f = signal.sosfilt(sos, x, axis=0)
        out += f * wgt
    out = np.tanh(out * 1.2) / 1.2
    # RMS-normalise so the gain staging below is repeatable
    r = np.sqrt(np.mean(out ** 2)) + 1e-12
    out = out / r * 0.12
    out *= fade_env(n, attack, release)[:, None]
    return out


def chorus_stereo(x, rate=0.21, depth_ms=2.4, delay_ms=14.0, mix=0.35):
    """Simple stereo chorus (LFO modulated short delay), wet 35%."""
    n = len(x)
    t = np.arange(n, dtype=np.float64) / SR
    idx = np.arange(n, dtype=np.float64)
    out = x * (1.0 - mix * 0.55)
    for ch in (0, 1):
        lfo = np.sin(2 * np.pi * rate * t + ch * 2.1)
        d = (delay_ms + depth_ms * lfo) * SR / 1000.0
        y = np.interp(idx - d, idx, x[:, ch], left=0.0, right=0.0)
        out[:, ch] += mix * y
    return out


def make_kick(heavy=0.0, seed=11, dur=0.62):
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = 126.0 - 20.0 * heavy
    f1 = 44.0
    f = f1 + (f0 - f1) * np.exp(-t / (0.030 + 0.012 * heavy))
    phase = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(phase) * np.exp(-t / (0.115 + 0.065 * heavy))
    body *= (1.0 - np.exp(-t / 0.0015))
    rng = np.random.default_rng(seed)
    click = np.zeros(n)
    nc = int(0.016 * SR)
    click[:nc] = hpf(rng.standard_normal(nc), 1300.0) * np.exp(-np.arange(nc) / (0.0028 * SR))
    click *= 0.11
    sig = np.tanh(1.45 * (body + click)) / 1.45
    sig *= fade_env(n, 0.0, 0.06)
    sig = norm_peak(lpf(sig, 7200.0, 2), 0.985)
    return sig


def make_heartbeat(seed=12):
    n = int(0.42 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f = 46.0 + 16.0 * np.exp(-t / 0.045)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.105)
    body += 0.25 * np.sin(2 * np.pi * 2.0 * np.cumsum(f) / SR) * np.exp(-t / 0.05)
    body *= (1.0 - np.exp(-t / 0.004))
    body = lpf(body, 240.0, 2)
    rng = np.random.default_rng(seed)
    thud = lpf(rng.standard_normal(n) * np.exp(-t / 0.035), 180.0, 2) * 0.35
    sig = norm_peak(body + thud, 0.95) * fade_env(n, 0.0, 0.06)
    return sig


def _clap_core(seed, n, dur_tail, burst_gain=0.75, body_gain=0.35, tone=185.0):
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2))
    for ch in (0, 1):
        w = rng.standard_normal(n)
        env = np.exp(-t / dur_tail)
        for d in (0.0, 0.0105, 0.0225):
            k = int(d * SR)
            env[k:] += burst_gain * np.exp(-(t[k:] - d) / 0.0065)
        w = bpf(w, 850.0, 4800.0, 2)
        out[:, ch] = w * env
    out *= 0.55
    tone_f = tone * (1.0 + 0.25 * np.exp(-t / 0.018))
    b = np.sin(2 * np.pi * np.cumsum(tone_f) / SR) * np.exp(-t / 0.055) * body_gain
    out[:, 0] += b
    out[:, 1] += b
    out = lpf(out, 6800.0, 2)
    out = hpf(out, 130.0, 2)
    out *= fade_env(n, 0.0, 0.05)[:, None]
    return norm_peak(out, 0.97)


def make_clap(seed=21):
    return _clap_core(seed, int(0.42 * SR), 0.135, 0.78, 0.22, 180.0)


def make_snare(seed=22):
    x = _clap_core(seed, int(0.50 * SR), 0.20, 0.65, 0.55, 172.0)
    rng = np.random.default_rng(seed + 1)
    t = np.arange(len(x)) / SR
    snap = bpf(rng.standard_normal(len(x)), 1500, 3800, 2) * np.exp(-t / 0.06) * 0.12
    x[:, 0] += snap
    x[:, 1] -= snap * 0.7
    return norm_peak(hpf(lpf(x, 7000.0, 2), 120.0, 2), 0.97)


def make_snare_roll(seed=23):
    return _clap_core(seed, int(0.20 * SR), 0.065, 0.5, 0.12, 195.0)


def make_hat(seed=31, open_=False):
    rng = np.random.default_rng(seed)
    if open_:
        dur, tau = 0.42, 0.115
        lo, hi = 5200.0, 11500.0
    else:
        dur, tau = 0.11, 0.024
        lo, hi = 6200.0, 12300.0
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    x = rng.standard_normal((n, 2))
    x = bpf(x, lo, hi, 2)
    env = np.exp(-t / tau) * (1.0 - np.exp(-t / 0.0015))
    x *= env[:, None]
    x *= fade_env(n, 0.0, 0.03)[:, None]
    return norm_peak(x, 0.97)


def make_shaker(seed=41):
    rng = np.random.default_rng(seed)
    n = int(0.16 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    x = rng.standard_normal((n, 2))
    x = bpf(x, 3200.0, 8200.0, 2)
    env = (1.0 - np.exp(-t / 0.018)) * np.exp(-t / 0.045)
    x *= env[:, None] * fade_env(n, 0.0, 0.02)[:, None]
    x = lpf(x, 9000.0, 1)
    return norm_peak(x, 0.95)


def make_rim(seed=42):
    """Dry, small rim click / finger-snap-ish tick for airy sections."""
    rng = np.random.default_rng(seed)
    n = int(0.12 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    w = bpf(rng.standard_normal(n), 1700.0, 4200.0, 2) * np.exp(-t / 0.017)
    tone = np.sin(2 * np.pi * 720.0 * t) * np.exp(-t / 0.012)
    sig = norm_peak(w * 0.8 + tone * 0.35, 0.9)
    sig *= fade_env(n, 0.0, 0.02)
    return sig


def water_drop(freq, seed=51, dur=0.9):
    """A soft upward water droplet / tiny glass mallet."""
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    chirp = 0.82 + 0.18 * (1.0 - np.exp(-t / 0.028))
    ph = 2 * np.pi * np.cumsum(freq * chirp) / SR
    s = np.sin(ph) * np.exp(-t / (dur * 0.30))
    s += 0.28 * np.sin(2.01 * ph + 0.4) * np.exp(-t / (dur * 0.13))
    s += 0.12 * np.sin(3.02 * ph + 1.1) * np.exp(-t / (dur * 0.06))
    na = int(0.025 * SR)
    splash = hpf(rng.standard_normal(na), 2500.0) * np.exp(-np.arange(na) / (0.006 * SR))
    s[:na] += splash * 0.08
    s *= (1 - np.exp(-t / 0.004))
    s *= fade_env(n, 0.0, 0.05)
    return norm_peak(s, 0.9)


def pluck(freq, vel=1.0, dur=1.0, bright=0.80, decay=0.36, seed=0, bend=False, vib=False):
    """Additive plucked-string / glass-mallet hybrid (deterministic)."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed + int(freq * 7) % 10007)
    K = int(min(26, max(3, 8000.0 / max(freq, 30.0))))
    sig = np.zeros(n)
    if bend or vib:
        cents = 14.0 * np.exp(-t / 0.055) if bend else np.zeros(n)
        if vib:
            cents = cents + 4.0 * np.clip((t - 0.16) / 0.2, 0, 1) * np.sin(2 * np.pi * 5.2 * t)
        fmul = 2.0 ** (cents / 1200.0)
        phase = 2 * np.pi * np.cumsum(freq * fmul) / SR
    else:
        phase = 2 * np.pi * freq * t
    for k in range(1, K + 1):
        amp = (bright ** (k - 1)) / (k ** 1.05)
        tau = decay / (1.0 + 0.33 * (k - 1))
        sig += amp * np.sin(k * phase + rng.uniform(0, 2 * np.pi)) * np.exp(-t / tau)
    sig *= (1.0 - np.exp(-t / 0.002))
    na = int(0.012 * SR)
    sig[:na] += bpf(rng.standard_normal(na), 1500.0, 5200.0, 2) * np.exp(-np.arange(na) / (0.003 * SR)) * 0.05
    sig *= fade_env(n, 0.0, 0.06)
    sig = norm_peak(sig, 0.95)
    return sig * vel


def fm_bell(freq, vel=1.0, dur=1.8, bright=0.5, decay=0.75, seed=0):
    """Warm FM glass bell with two inharmonic glockenspiel modes."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed + int(freq * 3) % 9973)
    idx = (0.25 + 2.0 * bright) * np.exp(-t / (0.055 + 0.075 * bright)) * (1 + 0.12 * bright)
    mod = np.sin(2 * np.pi * freq * 3.0 * t + rng.uniform(0, 0.5))
    car = np.sin(2 * np.pi * freq * t + idx * mod)
    body = np.sin(2 * np.pi * freq * t + rng.uniform(0, 1.0))
    sig = 0.64 * car + 0.36 * body
    sig += 0.13 * np.sin(2 * np.pi * freq * 2.756 * t + rng.uniform(0, 6.28)) * np.exp(-t / (0.11 * (decay ** 0.5)))
    sig += 0.035 * np.sin(2 * np.pi * freq * 5.404 * t + rng.uniform(0, 6.28)) * np.exp(-t / 0.055)
    env = (1.0 - np.exp(-t / 0.0035)) * np.exp(-t / decay)
    sig *= env
    sig = lpf(sig, 9000.0, 2)
    sig *= fade_env(n, 0.0, min(0.08, dur * 0.2))
    sig = norm_peak(sig, 0.96)
    return sig * vel


def glass_lead(freq, dur_s, vel=1.0, seed=0):
    """Soft, singing glass/sine lead with a hint of vibrato."""
    n = int(max(0.25, dur_s + 0.18) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    vib = 1.0 + 0.0018 * np.clip((t - 0.15) / 0.25, 0.0, 1.0) * np.sin(2 * np.pi * 5.0 * t + rng.uniform(0, 6.28))
    ph = 2 * np.pi * np.cumsum(freq * vib) / SR + rng.uniform(0, 6.28)
    sig = np.sin(ph) + 0.16 * np.sin(2 * ph + 0.3) + 0.055 * np.sin(3 * ph + 0.8) + 0.02 * np.sin(4 * ph)
    env = fade_env(n, 0.035, 0.16)
    env *= 0.82 + 0.18 * np.exp(-t / 0.35)
    sig *= env
    sig = lpf(sig, 4200.0, 2)
    sig = hpf(sig, 120.0, 2)
    return norm_peak(sig, 0.92) * vel


def xiao_note(freq, dur_s, vel=1.0, seed=0):
    """Breathy bamboo-flute-like sine lead (Chinese colour for the East Gate shot)."""
    n = int((dur_s + 0.16) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    cents = -22.0 * np.exp(-t / 0.07)
    cents += 8.0 * np.clip((t - 0.18) / 0.3, 0, 1) * np.sin(2 * np.pi * 4.7 * t + 0.5)
    ph = 2 * np.pi * np.cumsum(freq * 2.0 ** (cents / 1200.0)) / SR
    sig = 0.85 * np.sin(ph) + 0.22 * np.sin(2 * ph + 0.4) + 0.10 * np.sin(3 * ph + 0.9) + 0.035 * np.sin(4 * ph)
    breath = bpf(rng.standard_normal(n), max(500.0, freq * 1.5), min(7000.0, freq * 4.5), 2)
    b_env = (1 - np.exp(-t / 0.045)) * np.exp(-t / max(0.3, dur_s * 1.2)) * 0.055
    sig = sig + breath * b_env
    env = fade_env(n, 0.065, 0.16)
    env *= 0.86 + 0.14 * np.exp(-t / 0.5)
    sig *= env
    sig = lpf(sig, 4200.0, 2)
    sig = hpf(sig, 120.0, 2)
    return norm_peak(sig, 0.92) * vel


def sub_note(freq, dur_s, attack=0.025, release=0.12):
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    s = np.sin(2 * np.pi * freq * t) + 0.22 * np.sin(4 * np.pi * freq * t + 0.2)
    s = np.tanh(1.35 * s) / 1.35
    s *= fade_env(n, attack, release)
    return norm_peak(s, 0.96)


def bass_pulse_note(freq, dur_s, vel=1.0):
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    w = 2 * np.pi * freq * t
    s = (0.80 * np.sin(w) + 0.33 * np.sin(2 * w + 0.3) + 0.19 * np.sin(3 * w + 0.6)
         + 0.11 * np.sin(4 * w + 0.1) + 0.07 * np.sin(5 * w + 0.9) + 0.045 * np.sin(6 * w + 0.2))
    env = 0.70 + 0.30 * np.exp(-t / 0.14)
    a = int(0.004 * SR)
    env[:a] *= np.linspace(0.0, 1.0, a) ** 2
    env *= fade_env(n, 0.0, min(0.05, dur_s * 0.45))
    s = np.tanh(1.25 * s) * env
    s = hpf(lpf(s, 520.0, 2), 42.0, 2)
    return norm_peak(s, 0.95) * vel


def impact_boom(freq, dur=2.2, decay=0.55):
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f = freq * (1.0 + 0.55 * np.exp(-t / 0.055))
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t / decay) + 0.3 * np.sin(2 * ph) * np.exp(-t / (decay * 0.55))
    s *= 1 - np.exp(-t / 0.003)
    s = np.tanh(1.3 * s) / 1.3
    s = lpf(s, 240.0, 2)
    s *= fade_env(n, 0.0, 0.25)
    return norm_peak(s, 0.95)


def crash_noise(seed=71, dur=3.0, decay=0.75, bright=0.65, pre_attack=0.004):
    """Stereo soft cymbal-ish air crash (band-limited noise, no harsh top)."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, 2))
    lo = bpf(x, 1100.0, 4200.0, 2) * 0.9
    hi = bpf(x, 3600.0, 8200.0, 2) * (0.55 + 0.35 * bright)
    x = lo + hi
    env = (1 - np.exp(-t / pre_attack)) * np.exp(-t / decay)
    env *= 0.55 + 0.45 * np.exp(-t / (decay * 0.35))
    x *= env[:, None]
    x = hpf(x, 700.0, 2)
    x *= fade_env(n, 0.0, 0.35)[:, None]
    return norm_peak(x, 0.95)


def braam(root_hz, notes, dur=2.2, seed=81, cutoff=620.0):
    """Braam-lite: low detuned saw stack with a slow filter opening, soft saturation."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    L = np.zeros(n)
    R = np.zeros(n)
    for i, m in enumerate(notes):
        f = float(mtof(m))
        for det, p in ((-6.0, -0.55), (0.0, 0.0), (6.0, 0.55)):
            w = 2 * np.pi * f * (2.0 ** (det / 1200.0)) * t + rng.uniform(0, 6.28)
            s = signal.sawtooth(w)
            ang = (p + 1) * np.pi / 4.0
            L += s * np.cos(ang) * (0.8 if i == 0 else 0.5)
            R += s * np.sin(ang) * (0.8 if i == 0 else 0.5)
    x = np.stack([L, R], axis=1) / np.sqrt(len(notes) * 3.0)
    x = lpf(x, cutoff, 2)
    env = (1 - np.exp(-t / 0.02)) * np.exp(-t / 0.6) * (0.45 + 0.55 * np.exp(-t / 1.2))
    x *= env[:, None]
    x = np.tanh(1.4 * x) / 1.4
    x *= fade_env(n, 0.0, 0.3)[:, None]
    x = hpf(x, 45.0, 2)
    return norm_peak(x, 0.95)


def sweep_noise(dur_s, f0, f1, seed=91, curve=2.0, q=1.6, bands=7, tail_fade=0.03,
                stereo=True):
    """Noise whose band centre travels exponentially from f0 to f1 (riser / whoosh)."""
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    centers = np.geomspace(f0, f1, bands)
    fpos = np.log(f0) + (np.log(f1) - np.log(f0)) * (t / max(dur_s, 1e-6))
    base = rng.standard_normal((n, 2)) if stereo else rng.standard_normal(n)
    out = np.zeros((n, 2)) if stereo else np.zeros(n)
    sigma = 0.42 * (np.log(f1) - np.log(f0) + 0.35) / max(2, bands - 1) + 0.12
    for c in centers:
        lo, hi = c / (1 + 0.5 / q), c * (1 + 0.5 / q)
        lo = max(40.0, lo)
        hi = min(hi, SR * 0.45)
        fil = signal.sosfilt(signal.butter(2, [lo, hi], btype="bandpass", fs=SR, output="sos"), base, axis=0)
        w = np.exp(-0.5 * ((np.log(c) - fpos) / sigma) ** 2)
        if stereo:
            out += fil * w[:, None]
        else:
            out += fil * w
    out = norm_peak(out, 0.95)
    env = (t / max(dur_s, 1e-6)) ** curve
    env *= fade_env(n, 0.0, tail_fade)
    out *= env[:, None] if stereo else env
    return out


def sparkle_grain(freq, dur=0.35, seed=0):
    """Tiny high glass grain for random glitter."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    s = (np.sin(2 * np.pi * freq * t) + 0.28 * np.sin(2 * np.pi * freq * 2.756 * t + rng.uniform(0, 6))
         + 0.1 * np.sin(2 * np.pi * freq * 4.0 * t + rng.uniform(0, 6)))
    s *= np.exp(-t / (dur * 0.22)) * (1 - np.exp(-t / 0.002))
    s *= fade_env(n, 0.0, 0.04)
    s = hpf(s, 1200.0, 2)
    return norm_peak(s, 0.85)


# =============================================================================
# 3. Arrangement plan (beats -> samples)
# =============================================================================

THEME = [
    (0.0, 0.5, 69), (0.5, 0.5, 72), (1.0, 1.0, 74), (2.0, 0.5, 72),
    (2.5, 0.5, 69), (3.0, 1.0, 67), (4.0, 0.5, 69), (4.5, 0.5, 72),
    (5.0, 1.0, 74), (6.0, 0.5, 77), (6.5, 0.5, 74), (7.0, 1.0, 72),
]
MEL_S3 = [
    (0.0, 0.5, 74), (0.5, 0.5, 77), (1.0, 1.0, 81), (2.0, 0.5, 79),
    (2.5, 0.5, 77), (3.0, 0.5, 79), (3.5, 0.5, 81), (4.0, 1.0, 84),
    (5.0, 0.5, 81), (5.5, 0.5, 79), (6.0, 1.0, 77),
]
MEL_S4 = [
    (0.0, 0.5, 81), (0.5, 0.5, 84), (1.0, 0.5, 81), (1.5, 0.5, 79),
    (2.0, 1.0, 76), (3.0, 0.5, 79), (3.5, 0.5, 81), (4.0, 0.5, 79), (4.5, 0.5, 76),
]
MEL_S7 = [
    (0.0, 0.5, 67), (0.5, 0.5, 70), (1.0, 1.0, 74), (2.0, 0.5, 77),
    (2.5, 0.5, 74), (3.0, 0.5, 70), (3.5, 0.5, 74), (4.0, 0.5, 79),
    (4.5, 0.5, 76), (5.0, 0.5, 74), (5.5, 0.5, 76),
]
MEL_S8 = [
    (0.0, 0.5, 69), (0.5, 0.5, 72), (1.0, 1.0, 77), (2.0, 0.5, 76),
    (2.5, 0.5, 74), (3.0, 1.0, 72), (4.0, 0.5, 74), (4.5, 0.5, 76), (5.0, 1.0, 79),
]
MEL_S9 = [
    (0.0, 1.0, 74), (1.0, 0.5, 77), (1.5, 0.5, 76), (2.0, 1.0, 74),
    (3.0, 0.5, 69), (3.5, 0.5, 72), (4.0, 1.0, 76), (5.0, 0.5, 74), (5.5, 0.5, 79),
]
DREAM = [
    (0.0, 1.0, 74), (1.0, 0.5, 77), (1.5, 1.0, 81), (2.5, 0.5, 79), (3.0, 1.0, 77),
]
CAD_RUN = [(i * 0.25, 0.25, m) for i, m in enumerate([79, 81, 84, 86, 88, 86, 84, 81])]
END_BELLS = [
    (0.0, 0.75, 77), (0.75, 0.5, 81), (1.25, 0.75, 84), (2.0, 0.75, 88),
    (2.75, 0.5, 86), (3.25, 0.75, 84), (4.0, 0.5, 81), (4.5, 1.25, 77),
]
XIAO_SEQ = [
    (1.0, 1.0, 76), (2.0, 0.5, 79), (2.5, 0.5, 81), (3.0, 1.0, 79),
    (4.0, 1.0, 76), (5.0, 0.5, 74), (5.5, 0.5, 76), (6.0, 1.0, 74),
]

# arpeggio index patterns (into the 8-note chord ladder)
PATS = {
    "A8": [0, 2, 4, 3, 5, 4, 2, 1],
    "B8": [0, 2, 4, 5, 4, 3, 2, 1],
    "C8": [0, 3, 2, 4, 5, 4, 3, 1],
    "A16": [0, 1, 2, 3, 4, 3, 2, 1, 0, 2, 4, 5, 4, 3, 2, 1],
    "B16": [0, 2, 1, 3, 2, 4, 3, 5, 4, 3, 2, 1, 2, 4, 5, 3],
    "C16": [0, 2, 4, 5, 4, 2, 3, 1, 0, 2, 4, 6, 5, 4, 2, 1],
    "D16": [0, 1, 2, 3, 4, 5, 6, 7, 6, 5, 4, 3, 2, 1, 0, 1],
}

# (b0, b1, step, pattern, level, style, octave_double)
ARP_PLAN = [
    (8, 12, 0.5, "A8", 0.55, "pluck", False),
    (12, 16, 0.5, "B8", 0.66, "pluck", False),
    (16, 20, 0.25, "A16", 0.70, "pluck", False),
    (20, 24, 0.5, "C8", 0.55, "pluck", False),
    (24, 27, 0.5, "A8", 0.58, "pluck", False),
    (27, 30, 0.25, "C16", 0.74, "pluck", False),
    (30, 34, 0.25, "A16", 0.80, "pluck", False),
    (34, 37, 0.5, "B8", 0.56, "mallet", False),
    (37, 39, 0.5, "C8", 0.56, "mallet", False),
    (39, 42, 0.25, "C16", 0.76, "pluck", False),
    (42, 45, 0.25, "B16", 0.78, "pluck", False),
    (45, 48, 0.5, "A8", 0.42, "water", False),
    (48, 52, 0.5, "B8", 0.50, "water", False),
    (52, 56, 0.25, "A16", 0.77, "pluck", False),
    (56, 58, 0.25, "D16", 0.79, "pluck", False),
    (58, 62, 0.25, "C16", 0.81, "pluck", True),
    (62, 64, 0.25, "B16", 0.82, "pluck", False),
    (64, 68, 0.25, "A16", 0.84, "pluck", False),
    (68, 70, 0.25, "C16", 0.86, "pluck", False),
    (70, 74, 0.25, "C16", 0.87, "pluck", True),
    (74, 78, 0.25, "D16", 0.89, "pluck", True),
    (78, 82, 0.25, "A16", 0.92, "pluck", True),
    (82, 86, 0.25, "C16", 0.92, "pluck", True),
    (86, 88, 0.25, "D16", 0.93, "pluck", True),
]

IMPACTS = [
    (8, 1.00, "Dm9"), (20, 0.46, "Cadd9"), (27, 0.40, "Bbmaj9"),
    (34, 0.28, "Dm9"), (39, 0.38, "Bbadd9"), (45, 0.20, "Dm9"),
    (52, 0.40, "Gmadd9"), (58, 0.45, "Fadd9"), (64, 0.56, "Dm9"),
    (70, 0.52, "Bbadd9"), (78, 1.00, "Fadd9"), (88, 0.78, "Fmaj9"),
]

# (end beat, duration seconds, f0, f1, gain, curve, seed)
RISERS = [
    (8, 2.25, 230, 5200, 0.46, 2.3, 101),
    (20, 1.20, 380, 3800, 0.20, 2.0, 102),
    (27, 0.95, 420, 4200, 0.17, 2.0, 103),
    (34, 0.85, 430, 4000, 0.13, 2.0, 104),
    (39, 0.90, 380, 3800, 0.16, 2.0, 105),
    (45, 1.20, 300, 2600, 0.14, 1.9, 106),
    (52, 1.35, 330, 4000, 0.23, 2.1, 107),
    (58, 1.10, 380, 4200, 0.24, 2.1, 108),
    (64, 1.25, 340, 4200, 0.28, 2.1, 109),
    (70, 1.20, 340, 4400, 0.28, 2.1, 110),
    (78, 2.50, 250, 6000, 0.48, 2.4, 111),
    (88, 1.15, 450, 4400, 0.32, 2.2, 112),
]

# short falling air-trail after cuts (beat, dur_s, f0, f1, gain, seed)
WHOOSHES = [
    (20, 0.55, 3200, 500, 0.15, 201), (27, 0.50, 2600, 500, 0.12, 202),
    (34, 0.45, 2500, 500, 0.09, 203), (39, 0.50, 2600, 500, 0.11, 204),
    (45, 0.70, 2000, 500, 0.10, 205), (52, 0.60, 3000, 500, 0.13, 206),
    (58, 0.55, 3000, 500, 0.13, 207), (64, 0.65, 3000, 450, 0.16, 208),
    (70, 0.60, 3200, 450, 0.16, 209), (78, 0.95, 5000, 400, 0.22, 210),
    (88, 1.10, 3200, 400, 0.16, 211),
]

# =============================================================================
# 4. Mix buses
# =============================================================================

GROUP_NAMES = ["bass", "pads", "bells", "arp", "textures", "drums", "fx"]
GROUP = {k: np.zeros((N, 2), dtype=np.float64) for k in GROUP_NAMES}
SEND_HALL = np.zeros((N, 2), dtype=np.float64)
SEND_PLATE = np.zeros((N, 2), dtype=np.float64)
SEND_DELAY = np.zeros((N, 2), dtype=np.float64)


def mixin(buf, group, dry=1.0, hall=0.0, plate=0.0, delay=0.0):
    if dry:
        GROUP[group] += buf * dry
    if hall:
        SEND_HALL[:] += buf * hall
    if plate:
        SEND_PLATE[:] += buf * plate
    if delay:
        SEND_DELAY[:] += buf * delay


# ---- global mix gain staging (calibrated by the measurement pass) -----------
G_PAD = 0.250
G_INTRO_PAD = 0.235
G_HALO = 0.100
G_CHOIR = 0.360
G_SUB = 0.265
G_PULSE = 0.250
G_ARP = 0.335
G_GUZHENG = 0.260
G_BELL = 0.270
G_LEAD = 0.225
G_XIAO = 0.300
G_KICK = 0.62
G_HB = 0.36
G_CLAP = 0.40
G_SNARE = 0.48
G_ROLL = 0.24
G_RIM = 0.34
G_HAT = 0.125
G_OPEN = 0.135
G_SHAKER = 0.10
G_BOOM = 0.52
G_CRASH = 0.24
G_BRAAM = 0.28
G_RISER = 0.45
G_WHOOSH = 0.40
G_AIR = 0.090
G_SPARKLE = 0.16
G_WATER = 0.18
G_BLIP = 0.12


# ---- kick plan / sidechain --------------------------------------------------

def kick_plan():
    k = []

    def add(b, v=1.0, h=0):
        k.append((round(float(b), 4), float(v), int(h)))

    for b in range(8, 20):
        add(b, 0.95 if b in (8, 12, 16) else 0.82, 0)
    add(19.5, 0.50, 0)
    for b in range(20, 27):
        add(b, 0.96 if b in (20, 24) else 0.84, 0)
    add(26.5, 0.50, 0)
    for b in range(27, 34):
        add(b, 0.95 if b in (27, 30) else 0.84, 0)
    add(33.5, 0.50, 0)
    for b, v in [(34, 0.90), (35.5, 0.55), (36, 0.80), (37.5, 0.55), (38, 0.82), (38.5, 0.45)]:
        add(b, v, 0)
    for b in range(39, 45):
        add(b, 0.95 if b in (39, 42) else 0.84, 0)
    add(44.5, 0.50, 0)
    for b, v in [(45, 0.95), (47, 0.55), (49, 0.90), (51, 0.55)]:
        add(b, v, 0)
    for b in range(52, 58):
        add(b, 0.95 if b in (52, 56) else 0.84, 0)
    add(57.5, 0.52, 0)
    for b in range(58, 64):
        add(b, 0.95 if b in (58, 62) else 0.86, 0)
    add(63.5, 0.52, 0)
    for b in range(64, 70):
        add(b, 0.98 if b in (64, 68) else 0.88, 1)
    add(69.5, 0.55, 1)
    for b in range(70, 78):
        add(b, 0.95 if b in (70, 74) else 0.88, 1 if b >= 74 else 0)
    add(77.5, 0.55, 1)
    for b in range(78, 88):
        add(b, 1.00 if b in (78, 82, 84, 86) else 0.91, 1)
    add(87.5, 0.60, 1)
    return k


KICKS = kick_plan()


def build_duck():
    duck = np.zeros(N, dtype=np.float64)
    w = int(0.0015 * SR)
    for b, v, h in KICKS:
        i = int(round(b * SPB))
        n = min(int(0.50 * SR), N - i)
        if n <= 0:
            continue
        tt = np.arange(n) / SR
        c = np.exp(-tt / 0.135) * v
        c[:w] *= np.linspace(0.0, 1.0, w)
        np.maximum(duck[i:i + n], c, out=duck[i:i + n])
    return duck


DUCK = build_duck()


# =============================================================================
# 5. Section builders
# =============================================================================

def build_pads():
    # main detuned-saw string pad + intro drone ------------------------------
    pad = np.zeros((N, 2))
    intro = intro_drone([38, 45, 50, 52, 57], 5.25, SEED + 101, attack=2.45, release=0.48)
    place(pad, 0.0, intro, gain=G_INTRO_PAD)

    n_ch = len(CHORD_TL)
    for i, (b0, b1, ch) in enumerate(CHORD_TL):
        dur_sec = (b1 - b0) * BEAT
        if i == 0:
            start = b0 - 0.10
            dur = dur_sec + 0.10 + 0.38
            atk, rel = 0.20, 0.36
        elif i == n_ch - 1:
            start = b0 - 0.03
            dur = (94.0 - start) * BEAT
            atk, rel = 0.07, 1.10
        else:
            start = b0 - 0.025
            dur = dur_sec + 0.025 + 0.38
            atk, rel = 0.15, 0.36
        sig = pad_chord(CHORDS[ch]["pad"], dur, SEED + 1100 + i, attack=atk, release=rel)
        place(pad, start, sig, gain=G_PAD)

    br = automation([(0, 0.08), (6, 0.12), (8, 0.32), (14, 0.36), (20, 0.44),
                     (27, 0.58), (34, 0.48), (39, 0.52), (45, 0.42), (52, 0.56),
                     (58, 0.66), (64, 0.72), (70, 0.78), (78, 0.92), (88, 0.80),
                     (94, 0.60)], smooth_s=0.25)
    pad_f = lpf(pad, 1050.0, 2) * (1.0 - br[:, None]) + lpf(pad, 4300.0, 2) * br[:, None]
    pad_f = hpf(pad_f, 95.0, 2)
    pad_f = chorus_stereo(pad_f, rate=0.21, depth_ms=2.4, delay_ms=14.0, mix=0.35)
    pad_f *= automation([(0, 1.0), (8, 1.0), (20, 1.0), (34, 0.96), (39, 1.0),
                         (45, 0.95), (52, 0.97), (58, 1.0), (64, 1.04), (70, 1.07),
                         (78, 1.12), (88, 1.0), (94, 0.95)], smooth_s=0.10)[:, None]
    pad_f *= (1.0 - 0.25 * DUCK)[:, None]
    mixin(pad_f, "pads", hall=0.34)

    # halo (high airy chord tones) ------------------------------------------
    halo = np.zeros((N, 2))
    for i, (b0, b1, ch) in enumerate(CHORD_TL):
        notes = [n + 12 for n in CHORDS[ch]["pad"][-3:]]
        dur_sec = (b1 - b0) * BEAT
        if i == n_ch - 1:
            start = b0 - 0.03
            dur = (94.0 - start) * BEAT
            atk, rel = 0.30, 1.05
        else:
            start = b0 - 0.04
            dur = dur_sec + 0.04 + 0.70
            atk, rel = 0.45, 0.70
        sig = halo_chord(notes, dur, SEED + 2100 + i, attack=atk, release=rel)
        place(halo, start, sig, gain=G_HALO)
    halo = lpf(hpf(halo, 300.0, 2), 5200.0, 2)
    halo *= automation([(0, 0.0), (7.8, 0.0), (8, 0.60), (20, 0.60), (27, 0.82),
                        (34, 0.65), (39, 0.66), (45, 0.88), (52, 0.70), (58, 0.90),
                        (64, 0.80), (70, 0.86), (78, 1.00), (88, 0.86),
                        (93.0, 0.62), (94, 0.0)], smooth_s=0.12)[:, None]
    halo *= (1.0 - 0.15 * DUCK)[:, None]
    mixin(halo, "pads", hall=0.55)

    # formant choir pad -----------------------------------------------------
    choir = np.zeros((N, 2))
    for i, (b0, b1, ch) in enumerate(CHORD_TL):
        notes = CHORDS[ch]["pad"][-3:]
        dur_sec = (b1 - b0) * BEAT
        if i == n_ch - 1:
            start = b0 - 0.03
            dur = (94.0 - start) * BEAT
            atk, rel = 0.40, 1.15
        else:
            start = b0 - 0.04
            dur = dur_sec + 0.04 + 0.65
            atk, rel = 0.45, 0.65
        sig = vowel_chord(notes, dur, SEED + 3100 + i, attack=atk, release=rel)
        place(choir, start, sig, gain=G_CHOIR)
    choir = hpf(choir, 170.0, 2)
    choir = lpf(choir, 3800.0, 2)
    choir *= automation([(0, 0.0), (44.0, 0.0), (45.4, 0.72), (48, 0.85), (52, 0.55),
                         (52.3, 0.18), (58, 0.20), (59.5, 0.40), (64, 0.50),
                         (70, 0.55), (74, 0.65), (78, 0.82), (82, 0.95),
                         (88, 1.0), (91, 0.88), (93.0, 0.5), (94, 0.0)],
                        smooth_s=0.12)[:, None]
    choir *= (1.0 - 0.15 * DUCK)[:, None]
    mixin(choir, "pads", hall=0.62)


def _run_pulse(ev, b0, b1, root, vels=(1.0, 0.52, 0.80, 0.52), gate=0.34, octaves=()):
    b = b0
    k = 0
    while b < b1 - 1e-6:
        v = vels[k % len(vels)]
        m = root + (12 if round(b, 4) in octaves else 0)
        ev.append((round(b, 4), gate, m, v))
        b += 0.5
        k += 1


def bass_pulse_events():
    ev = []
    _run_pulse(ev, 8, 12, 38)
    _run_pulse(ev, 12, 16, 34, octaves={15.5})
    _run_pulse(ev, 16, 20, 41, octaves={19.5})
    _run_pulse(ev, 20, 24, 36, octaves={23.5})
    _run_pulse(ev, 24, 27, 38, octaves={26.5})
    _run_pulse(ev, 27, 30, 34, octaves={29.5})
    _run_pulse(ev, 30, 34, 41, octaves={33.5})
    ev += [(29.75, 0.15, 46, 0.42), (33.75, 0.15, 53, 0.42)]
    for b, v in zip([34, 35.5, 36, 37.5, 38, 38.5], [0.95, 0.55, 0.80, 0.55, 0.82, 0.45]):
        ev.append((b, 0.32, 38 if b < 37 else 36, v))
    _run_pulse(ev, 39, 42, 34, octaves={41.5})
    _run_pulse(ev, 42, 45, 41, octaves={44.5})
    # S6: no rhythmic bass pulse (drums halved, dream section)
    _run_pulse(ev, 52, 56, 43, octaves={55.5})
    _run_pulse(ev, 56, 58, 36, octaves={57.5})
    ev += [(55.75, 0.15, 55, 0.45), (57.75, 0.15, 48, 0.45)]
    _run_pulse(ev, 58, 62, 41, octaves={61.5})
    _run_pulse(ev, 62, 64, 36, octaves={63.5})
    ev += [(63.75, 0.15, 48, 0.45)]
    _run_pulse(ev, 64, 68, 38, octaves={65.5, 67.5})
    _run_pulse(ev, 68, 70, 36, octaves={69.5})
    ev += [(69.75, 0.15, 48, 0.45)]
    _run_pulse(ev, 70, 74, 34, octaves={73.5})
    _run_pulse(ev, 74, 76, 36, octaves={75.5})
    for k in range(8):                       # 16th-note push into the finale
        ev.append((76 + 0.25 * k, 0.16, 36 + (12 if k >= 4 else 0), 0.68 + 0.30 * k / 7.0))
    _run_pulse(ev, 78, 82, 41, octaves={79.5, 81.5})
    _run_pulse(ev, 82, 86, 34, octaves={83.5, 85.5})
    _run_pulse(ev, 86, 88, 36, octaves={86.5, 87.5})
    return ev


def build_bass():
    # sub bass --------------------------------------------------------------
    sub = np.zeros((N, 2))
    intro_s = sub_note(float(mtof(38)), 5.30, attack=2.50, release=0.42)
    place(sub, 0.0, intro_s, gain=0.90 * G_SUB)
    for i, (b0, b1, ch) in enumerate(CHORD_TL):
        f = float(mtof(CHORDS[ch]["bass"]))
        if i == len(CHORD_TL) - 1:
            st = b0 - 0.02
            d = (94.0 - st) * BEAT
            sig = sub_note(f, d, attack=0.025, release=1.10)
        else:
            st = b0 - 0.03
            d = (b1 - b0) * BEAT + 0.10
            sig = sub_note(f, d, attack=0.022, release=0.11)
        place(sub, st, sig, gain=G_SUB)
    sub = hpf(sub, 28.0, 2)
    sub *= (1.0 - 0.37 * DUCK)[:, None]
    mixin(sub, "bass")

    # rhythmic bass pulse ----------------------------------------------------
    pulse = np.zeros((N, 2))
    for (b, dur_b, midi, v) in bass_pulse_events():
        dur_s = max(0.08, dur_b * BEAT)
        sig = bass_pulse_note(float(mtof(midi)), dur_s, vel=1.0)
        place(pulse, b, sig, gain=G_PULSE * v)
    pulse = hpf(lpf(pulse, 900.0, 2), 42.0, 2)
    pulse *= (1.0 - 0.50 * DUCK)[:, None]
    mixin(pulse, "bass")


def build_arps():
    arp = np.zeros((N, 2))
    for ai, (b0, b1, step, pname, level, style, high) in enumerate(ARP_PLAN):
        ch = chord_at(b0)
        pool = ch["arp"]
        pat = PATS[pname]
        steps = int(round((b1 - b0) / step))
        for i in range(steps):
            b = b0 + i * step
            if b >= b1 - 1e-9:
                break
            midi = pool[pat[i % len(pat)]]
            if step == 0.25:
                v = [1.0, 0.58, 0.80, 0.58][i % 4]
            elif step == 0.5:
                v = [1.0, 0.72][i % 2]
            else:
                v = [1.0, 0.5, 0.72, 0.5][i % 4]
            pan = 0.30 * math.sin(0.8 + i * 1.7 + ai * 0.3)
            f = float(mtof(midi))
            if style == "water":
                sig = water_drop(f, seed=SEED + 3000 + ai * 53 + i, dur=0.95)
                place(arp, b, sig, gain=G_WATER * level * v, pan=pan)
            elif style == "mallet":
                sig = pluck(f, vel=1.0, dur=1.05, bright=0.46, decay=0.55,
                            seed=SEED + 5100 + ai * 97 + i)
                place(arp, b, sig, gain=G_ARP * level * v * 0.78, pan=pan)
            else:
                d = 0.62 if step == 0.25 else 0.95
                dec = 0.26 if step == 0.25 else 0.42
                sig = pluck(f, vel=1.0, dur=d, bright=0.80, decay=dec,
                            seed=SEED + 5200 + ai * 101 + i)
                place(arp, b, sig, gain=G_ARP * level * v, pan=pan)
                if high and (i % (4 if step == 0.25 else 2) == 0):
                    sig2 = pluck(f * 2.0, vel=1.0, dur=d * 0.8, bright=0.74,
                                 decay=dec * 0.8, seed=SEED + 5300 + ai * 101 + i)
                    place(arp, b, sig2, gain=G_ARP * level * v * 0.30, pan=-pan)
    # 32nd-note density lift in the last beat before 78 and 88 ----------------
    for (b0, chname) in ((77.0, "Cadd9"), (87.0, "Cadd9")):
        pool = CHORDS[chname]["arp"]
        order = [0, 2, 3, 4, 5, 6, 7, 7]
        for j, ix in enumerate(order):
            f = float(mtof(pool[ix]))
            sig = pluck(f, vel=1.0, dur=0.5, bright=0.82, decay=0.20,
                        seed=SEED + 5400 + int(b0) * 7 + j)
            place(arp, b0 + j * 0.125, sig, gain=G_ARP * 0.55, pan=0.28 * (-1) ** j)
    # final Fmaj9 rolled harp-glass flourish at 88.0 --------------------------
    roll_notes = [65, 69, 72, 76, 79, 81, 84, 88]
    for j, m in enumerate(roll_notes):
        sig = pluck(float(mtof(m)), vel=1.0, dur=2.4, bright=0.78, decay=0.85,
                    seed=SEED + 5500 + j)
        place(arp, 88.0 + j * 0.25, sig, gain=G_ARP * 0.50 * (1.0 - 0.045 * j),
              pan=0.25 * (-1) ** j)
    arp = hpf(lpf(arp, 8500.0, 2), 140.0, 2)
    arp *= (1.0 - 0.14 * DUCK)[:, None]
    mixin(arp, "arp", hall=0.30, plate=0.06, delay=0.40)

    # guzheng-like pentatonic pluck ornaments for the East Gate ---------------
    gu = np.zeros((N, 2))
    gl1 = [(20.0 + 0.125 * j, m, 0.45 + 0.05 * j) for j, m in
           enumerate([72, 74, 76, 79, 81, 84, 86, 88])]
    gl2 = [(24.0 + 0.125 * j, m, 0.40 + 0.045 * j) for j, m in
           enumerate([74, 77, 79, 81, 84, 86])]
    extras = [(22.5, 67, 0.42), (23.0, 72, 0.46), (25.25, 79, 0.40),
              (26.0, 76, 0.42), (26.5, 72, 0.38), (23.5, 79, 0.36)]
    for j, (b, m, v) in enumerate(gl1 + gl2 + extras):
        sig = pluck(float(mtof(m)), vel=1.0, dur=1.8, bright=0.88, decay=0.62,
                    seed=SEED + 6000 + j, bend=True, vib=True)
        place(gu, b, sig, gain=G_GUZHENG * v, pan=0.22 * math.sin(j * 2.1))
    gu = hpf(lpf(gu, 7500.0, 2), 150.0, 2)
    mixin(gu, "arp", hall=0.36, delay=0.24)


def _bell_line(bus, start, seq, level, bright, decay, ring_extra, seedbase, pan_amp=0.12):
    for i, (off, dur, midi) in enumerate(seq):
        ring = max(0.72, dur * BEAT + ring_extra)
        sig = fm_bell(float(mtof(midi)), vel=1.0, dur=ring, bright=bright,
                      decay=decay, seed=seedbase + i * 11)
        place(bus, start + off, sig, gain=G_BELL * level,
              pan=pan_amp * math.sin(i * 1.9 + start * 0.37))


def _lead_line(bus, start, seq, level, seedbase):
    for i, (off, dur, midi) in enumerate(seq):
        d = max(0.18, dur * BEAT * 0.98)
        sig = glass_lead(float(mtof(midi)), d, vel=1.0, seed=seedbase + i * 5)
        place(bus, start + off, sig, gain=G_LEAD * level, pan=0.06 * math.sin(i * 1.1))


def build_bells():
    bells = np.zeros((N, 2))
    leads = np.zeros((N, 2))

    # S1 reveal theme (starts at beat 12) + tiny pre-echoes after the impact
    _bell_line(bells, 12.0, THEME, 0.62, 0.55, 0.58, 0.55, SEED + 7000)
    for j, (b, m, lv) in enumerate([(9.0, 81, 0.42), (10.0, 84, 0.44), (11.0, 88, 0.40), (8.0, 86, 0.46)]):
        sig = fm_bell(float(mtof(m)), dur=1.7, bright=0.42, decay=0.9, seed=SEED + 7050 + j)
        place(bells, b, sig, gain=G_BELL * lv, pan=0.12 * (-1) ** j)
    # S3 New Library melody
    _bell_line(bells, 27.0, MEL_S3, 0.78, 0.68, 0.50, 0.45, SEED + 7100)
    # S4 airy sports-centre figure (soft mallet-like bell)
    _bell_line(bells, 34.0, MEL_S4, 0.48, 0.40, 0.42, 0.40, SEED + 7150, pan_amp=0.2)
    # S5 theme (starts 2 beats early, carries through the dorm flyover)
    _bell_line(bells, 37.0, THEME, 0.70, 0.55, 0.60, 0.55, SEED + 7200)
    _lead_line(leads, 37.0, THEME, 0.42, SEED + 7200)
    # S6 dreamy lake melody + sparse water bells
    _bell_line(bells, 48.0, DREAM, 0.58, 0.32, 1.00, 0.80, SEED + 7300, pan_amp=0.22)
    for j, (b, m) in enumerate([(46.0, 81), (46.75, 88), (47.5, 86), (50.0, 93)]):
        sig = fm_bell(float(mtof(m)), dur=1.7, bright=0.28, decay=1.0, seed=SEED + 7330 + j)
        place(bells, b, sig, gain=G_BELL * 0.35, pan=0.3 * (-1) ** j)
    # S7 rhythm return
    _bell_line(bells, 52.0, MEL_S7, 0.72, 0.58, 0.52, 0.45, SEED + 7400)
    _lead_line(leads, 52.0, MEL_S7, 0.40, SEED + 7400)
    # S8 Siyuan Gate melody
    _bell_line(bells, 58.0, MEL_S8, 0.82, 0.68, 0.52, 0.45, SEED + 7500)
    _lead_line(leads, 58.0, MEL_S8, 0.48, SEED + 7500)
    # S9 South Gate (stately, lower, warmer)
    _bell_line(bells, 64.0, MEL_S9, 0.78, 0.52, 0.58, 0.50, SEED + 7600)
    _lead_line(leads, 64.0, MEL_S9, 0.46, SEED + 7600)
    # S10 Central Lawn build: full theme
    _bell_line(bells, 70.0, THEME, 0.88, 0.68, 0.56, 0.50, SEED + 7700)
    _lead_line(leads, 70.0, THEME, 0.55, SEED + 7700)
    # S11 finale: full theme + octave-up sparkle bells + cadence run
    _bell_line(bells, 78.0, THEME, 0.98, 0.80, 0.56, 0.50, SEED + 7800, pan_amp=0.16)
    _bell_line(bells, 78.0, [(o, d, m + 12) for (o, d, m) in THEME], 0.25, 0.70, 0.46, 0.42,
               SEED + 7850, pan_amp=0.22)
    _lead_line(leads, 78.0, THEME, 0.68, SEED + 7800)
    _bell_line(bells, 86.0, CAD_RUN, 0.80, 0.78, 0.36, 0.35, SEED + 7900, pan_amp=0.18)
    # END final cadence: broad, slow bells + lead halo
    _bell_line(bells, 88.0, END_BELLS, 0.58, 0.42, 1.15, 0.95, SEED + 8000, pan_amp=0.18)
    _lead_line(leads, 88.0, END_BELLS, 0.36, SEED + 8000)
    # East Gate thick gong-bell accent
    for j, m in enumerate([60, 67, 72]):
        sig = fm_bell(float(mtof(m)), dur=2.8, bright=0.22, decay=1.6, seed=SEED + 8100 + j)
        place(bells, 20.0 + 0.012 * j, sig, gain=G_BELL * (0.38 - 0.05 * j), pan=0.22 * (-1) ** j)

    bells = hpf(lpf(bells, 9500.0, 2), 180.0, 2)
    leads = hpf(lpf(leads, 6000.0, 2), 150.0, 2)
    mixin(bells, "bells", hall=0.50, delay=0.30, plate=0.05)
    mixin(leads, "bells", hall=0.48, delay=0.20)

    # xiao-like breathy flute for the East Gate ------------------------------
    xiao = np.zeros((N, 2))
    for i, (off, dur, midi) in enumerate(XIAO_SEQ):
        sig = xiao_note(float(mtof(midi)), dur * BEAT, vel=1.0, seed=SEED + 9000 + i)
        place(xiao, 20.0 + off, sig, gain=G_XIAO * (0.86 if i != 0 else 0.9),
              pan=-0.06 + 0.05 * math.sin(i * 1.7))
    xiao = hpf(lpf(xiao, 5000.0, 2), 180.0, 2)
    mixin(xiao, "bells", hall=0.62, delay=0.22)


def build_drums():
    drums = np.zeros((N, 2))

    # kicks -----------------------------------------------------------------
    kick_soft = make_kick(0.0, 11)
    kick_heavy = make_kick(1.0, 13)
    for b, v, h in KICKS:
        place(drums, b, kick_heavy if h else kick_soft, gain=G_KICK * v)

    # heartbeat in the intro ------------------------------------------------
    hb = make_heartbeat(12)
    for b in range(0, 8):
        g = G_HB * (0.52 + 0.055 * b)
        place(drums, b, hb, gain=g)
        place(drums, b + 0.27, hb, gain=g * 0.62)

    # claps / snares on every odd beat (= beats 2 & 4) ------------------------
    clap = make_clap(21)
    snare = make_snare(22)
    for b in range(21, 88, 2):
        if 45 <= b < 52:
            continue
        if b in (35, 37):
            continue
        if b < 27:
            v = 0.38 + 0.05 * ((b - 21) // 2)
            place(drums, b, clap, gain=G_CLAP * v)
        elif b < 34:
            place(drums, b, clap, gain=G_CLAP * 0.56)
        elif b < 45:
            place(drums, b, clap, gain=G_CLAP * (0.56 + 0.01 * (b - 39)))
        elif b < 58:
            place(drums, b, clap, gain=G_CLAP * (0.60 + 0.015 * (b - 52)))
        elif b < 64:
            place(drums, b, clap, gain=G_CLAP * 0.72)
        elif b < 70:
            place(drums, b, snare, gain=G_SNARE * (0.80 + 0.01 * (b - 64)))
        elif b < 78:
            place(drums, b, snare, gain=G_SNARE * (0.82 + 0.015 * (b - 70)))
        else:
            place(drums, b, snare, gain=G_SNARE * (0.86 + 0.017 * (b - 78)))

    # S4 rim / snap ticks on 2 & 4 ------------------------------------------
    rim = make_rim(42)
    for b in (35, 37):
        place(drums, b, rim, gain=G_RIM * 0.85, pan=-0.2 if b == 35 else 0.2)

    # closed hats -----------------------------------------------------------
    hats = [make_hat(31 + i, False) for i in range(4)]
    opens = [make_hat(51 + i, True) for i in range(2)]
    shakers = [make_shaker(41 + i) for i in range(3)]

    def hat_run(b0, b1, step, lvl, ramp=None, skip=None):
        k = 0
        b = b0
        while b < b1 - 1e-6:
            if skip is not None and skip(k):
                b += step
                k += 1
                continue
            if step == 0.25:
                av = [1.0, 0.42, 0.72, 0.42][k % 4]
            elif step == 0.5:
                av = [1.0, 0.62][k % 2]
            else:
                av = [1.0, 0.38, 0.62, 0.38, 0.8, 0.38, 0.62, 0.38][k % 8]
            gain = lvl * av
            if ramp is not None:
                gain *= ramp(b)
            place(drums, b, hats[k % len(hats)], gain=G_HAT * gain, pan=0.10 * ((k % 3) - 1))
            b += step
            k += 1

    hat_run(8, 16, 0.5, 0.76)
    hat_run(16, 20, 0.25, 0.70)
    hat_run(20, 27, 0.25, 0.68)
    hat_run(27, 34, 0.25, 0.80)
    hat_run(34, 39, 0.5, 0.72)
    hat_run(39, 45, 0.25, 0.82)
    # S6: shaker 8ths only, slow and airy
    for k, b in enumerate(np.arange(45.0, 52.0, 0.5)):
        place(drums, b, shakers[k % 3], gain=G_SHAKER * (0.44 if k % 2 else 0.62))
    hat_run(52, 58, 0.25, 0.74, ramp=lambda b: 0.85 + 0.22 * (b - 52) / 6.0)
    hat_run(58, 64, 0.25, 0.84)
    hat_run(64, 70, 0.25, 0.88)
    hat_run(70, 78, 0.25, 0.86)
    hat_run(78, 88, 0.25, 0.92)
    # 32nd hat flourishes
    hat_run(76.0, 78.0, 0.125, 0.55)
    hat_run(80.0, 84.0, 0.125, 0.44)
    # shaker layers in S4 / S9
    for k, b in enumerate(np.arange(34.0, 39.0, 0.25)):
        place(drums, b, shakers[k % 3], gain=G_SHAKER * (0.46 if k % 2 else 0.32))
    for k, b in enumerate(np.arange(64.0, 70.0, 0.25)):
        place(drums, b, shakers[k % 3], gain=G_SHAKER * (0.42 if k % 2 else 0.28))

    # open hats
    open_beats = [17.5, 19.5, 22.5, 25.5, 30.5, 32.5, 35.5, 40.5, 43.5,
                  54.5, 56.5, 60.5, 62.5, 66.5, 68.5, 71.5, 73.5, 75.5, 77.5,
                  79.5, 81.5, 83.5, 85.5]
    for i, b in enumerate(open_beats):
        lv = 0.58 + 0.40 * (i / max(1, len(open_beats) - 1))
        place(drums, b, opens[i % 2], gain=G_OPEN * lv, pan=0.16 * (-1) ** i)

    # snare rolls building into cuts ----------------------------------------
    roll = make_snare_roll(23)
    rolls = [(6.5, 8.0, .10, .64), (18.75, 20.0, .05, .40), (26.0, 27.0, .05, .34),
             (33.0, 34.0, .05, .34), (38.25, 39.0, .04, .30), (43.75, 45.0, .05, .40),
             (50.75, 52.0, .05, .42), (56.5, 58.0, .06, .52), (62.75, 64.0, .06, .52),
             (68.5, 70.0, .06, .58), (76.0, 78.0, .08, .82), (86.25, 88.0, .05, .56)]
    for (b0, b1, v0, v1) in rolls:
        n = int(round((b1 - b0) / 0.25))
        for k in range(n):
            b = b0 + 0.25 * k
            v = v0 + (v1 - v0) * (k / max(1, n - 1)) ** 1.5
            place(drums, b, roll, gain=G_ROLL * v, pan=-0.08 + 0.14 * (k % 2))
    # extra 32nd roll before the biggest hit (77 -> 78)
    for k in range(8):
        b = 77.0 + 0.125 * k
        v = 0.45 + 0.4 * k / 7.0
        place(drums, b, roll, gain=G_ROLL * v, pan=0.10 * (-1) ** k)

    drums = hpf(drums, 28.0, 2)
    mixin(drums, "drums", plate=0.12, hall=0.04)

    # tiny data blips in the intro (kept in "textures" group)
    tex = np.zeros((N, 2))
    rng = np.random.default_rng(SEED + 12345)
    pitches = [77, 79, 81, 84, 86, 89, 93]
    for k in range(32):
        b = 0.5 + 0.25 * k
        prob = 0.14 + 0.30 * (b / 8.0)
        if rng.random() < prob:
            m = int(rng.choice(pitches))
            sig = sparkle_grain(float(mtof(m)), dur=0.18, seed=SEED + 13000 + k)
            place(tex, b, sig, gain=G_BLIP * (0.5 + 0.45 * b / 8.0),
                  pan=float(rng.uniform(-0.55, 0.55)))
    mixin(tex, "textures", hall=0.45, delay=0.35)


def build_textures():
    tex = np.zeros((N, 2))
    rng = np.random.default_rng(SEED + 22222)

    # air noise bed ---------------------------------------------------------
    air = rng.standard_normal((N, 2))
    air = bpf(air, 2600.0, 7600.0, 2)
    # slow breathing modulation (very low frequency smoothed noise)
    lfo = rng.standard_normal(N)
    sos = signal.butter(2, 0.22, btype="lowpass", fs=SR, output="sos")
    lfo = signal.sosfilt(sos, lfo)
    lfo = lfo / (np.max(np.abs(lfo)) + 1e-12)
    air *= (0.78 + 0.22 * lfo)[:, None]
    r_air = rms(air)
    air *= (10.0 ** (-20.0) / r_air) * G_AIR
    air *= automation([(0, 0.45), (2.5, 0.8), (4.5, 1.0), (8, 0.72), (20, 0.55),
                       (34, 0.56), (45, 0.86), (48, 1.08), (52, 0.78), (58, 0.68),
                       (64, 0.68), (70, 0.78), (76, 0.96), (78, 1.12), (88, 0.86),
                       (92.0, 0.6), (94, 0.0)], smooth_s=0.20)[:, None]
    texture_all = air
    mixin(texture_all, "textures", hall=0.18)

    # random high sparkle grains ------------------------------------------------
    grain_bus = np.zeros((N, 2))
    pitches_sp = [84, 86, 88, 89, 91, 93, 96]
    spark_zones = [(0.5, 8.0, 0.25, 0.34), (8.0, 20.0, 0.5, 0.20),
                   (20.0, 45.0, 0.5, 0.10), (45.0, 52.0, 0.25, 0.26),
                   (52.0, 70.0, 0.5, 0.11), (70.0, 78.0, 0.25, 0.20),
                   (78.0, 88.0, 0.25, 0.30), (88.0, 92.0, 0.5, 0.28)]
    for zi, (z0, z1, st, prob) in enumerate(spark_zones):
        b = z0
        k = 0
        while b < z1 - 1e-9:
            if rng.random() < prob:
                m = int(rng.choice(pitches_sp))
                dur = float(rng.uniform(0.35, 0.7))
                sig = sparkle_grain(float(mtof(m)), dur=dur, seed=SEED + 23000 + zi * 100 + k)
                g = G_SPARKLE * float(rng.uniform(0.4, 1.0))
                place(grain_bus, b, sig, gain=g, pan=float(rng.uniform(-0.6, 0.6)))
            b += st
            k += 1
    # extra sparkle at the finale impact & final chord
    for i, m in enumerate([84, 88, 91, 96, 93]):
        sig = sparkle_grain(float(mtof(m)), dur=0.9, seed=SEED + 23900 + i)
        place(grain_bus, 78.0 + i * 0.25, sig, gain=G_SPARKLE * 0.85,
              pan=0.35 * (-1) ** i)
    for i, m in enumerate([84, 88, 91, 96]):
        sig = sparkle_grain(float(mtof(m)), dur=1.1, seed=SEED + 23950 + i)
        place(grain_bus, 88.0 + i * 0.5, sig, gain=G_SPARKLE * 0.7,
              pan=0.32 * (-1) ** i)
    mixin(grain_bus, "textures", hall=0.55, delay=0.35)

    # S6 water droplets ------------------------------------------------------
    water = np.zeros((N, 2))
    wrng = np.random.default_rng(SEED + 33333)
    wp = [79, 81, 84, 86, 88, 91, 93]
    for k in range(22):
        b = 45.0 + wrng.uniform(0, 7.0)
        m = int(wrng.choice(wp))
        sig = water_drop(float(mtof(m)), seed=SEED + 24000 + k, dur=float(wrng.uniform(0.7, 1.1)))
        g = G_WATER * float(wrng.uniform(0.35, 0.85))
        place(water, b, sig, gain=g, pan=float(wrng.uniform(-0.75, 0.75)))
    # a few sun-glint droplets at the very end
    for i, (b, m) in enumerate([(89.5, 88), (90.5, 93), (91.5, 84)]):
        sig = water_drop(float(mtof(m)), seed=SEED + 24500 + i, dur=1.1)
        place(water, b, sig, gain=G_WATER * 0.42, pan=0.45 * (-1) ** i)
    mixin(water, "textures", hall=0.72, delay=0.42)


def build_fx():
    fx = np.zeros((N, 2))
    # impacts ---------------------------------------------------------------
    for i, (b, g, ch) in enumerate(IMPACTS):
        bass_m = CHORDS[ch]["bass"]
        f = float(mtof(bass_m))
        boom = impact_boom(f, dur=2.0 + 0.6 * g, decay=0.45 + 0.25 * g)
        place(fx, b, boom, gain=G_BOOM * g)
        crash = crash_noise(seed=SEED + 31000 + i, dur=2.2 + 1.4 * g,
                            decay=0.45 + 0.45 * g, bright=0.50 + 0.20 * g)
        place(fx, b, crash, gain=G_CRASH * g)
        if g >= 0.40:
            br = braam(f, [bass_m, bass_m + 7, bass_m + 12], dur=2.0 + 0.5 * g,
                       seed=SEED + 32000 + i, cutoff=460.0 + 240.0 * g)
            place(fx, b, br, gain=G_BRAAM * (0.45 + 0.55 * g) * g)
    # risers ----------------------------------------------------------------
    for (endb, d, f0, f1, g, curve, seed) in RISERS:
        sig = sweep_noise(d, f0, f1, seed=SEED + seed, curve=curve, q=1.6,
                          tail_fade=0.035)
        start_beat = endb - d / BEAT
        place(fx, start_beat, sig, gain=G_RISER * g)
    # falling whoosh after cuts (reverse of a rising sweep) -------------------
    for (b, d, f0, f1, g, seed) in WHOOSHES:
        sig = sweep_noise(d, f1, f0, seed=SEED + seed, curve=0.9, q=1.5,
                          tail_fade=0.03)[::-1].copy()
        # reverse yields a falling filter + fading amplitude, starting at b
        place(fx, b, sig, gain=G_WHOOSH * g)
    # airy "breath" reverse swell before the finale at 78? handled by riser
    fx = hpf(fx, 30.0, 2)
    mixin(fx, "fx", hall=0.28)


def build_all():
    t0 = time.time()
    print("[score] building pads ...", flush=True)
    build_pads()
    print("[score] building bass ...", flush=True)
    build_bass()
    print("[score] building arps ...", flush=True)
    build_arps()
    print("[score] building bells / leads ...", flush=True)
    build_bells()
    print("[score] building drums ...", flush=True)
    build_drums()
    print("[score] building textures ...", flush=True)
    build_textures()
    print("[score] building fx ...", flush=True)
    build_fx()
    print(f"[score] arrangement built in {time.time()-t0:.1f}s", flush=True)


def group_report():
    print("\nPer-section RMS (dBFS) by group (dry, pre-master):")
    hdr = "section  " + "".join(f"{g:>10s}" for g in GROUP_NAMES) + "     total"
    print(hdr)
    for (name, b0, b1, f0, f1, desc) in SECTIONS:
        i0, i1 = b0 * SPB, b1 * SPB
        vals = []
        for g in GROUP_NAMES:
            vals.append(db(rms(GROUP[g][i0:i1])) if rms(GROUP[g][i0:i1]) > 0 else -99.0)
        tot = db(rms(sum(GROUP[g][i0:i1] for g in GROUP_NAMES)))
        print(f"{name:7s} " + "".join(f"{v:10.1f}" for v in vals) + f" {tot:9.1f}")
    print()


# =============================================================================
# 6. Reverb / delay / master
# =============================================================================

def make_hall_ir(rt60=3.3, length=4.2, hp=200.0, lp=6200.0, seed=771):
    """Synthesised stereo hall impulse response (frequency-dependent decay)."""
    n = int(length * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((n, 2))
    lo = bpf(noise, hp, 650.0, 2)
    mid = bpf(noise, 650.0, 2400.0, 2)
    hi = bpf(noise, 2400.0, lp, 2)
    k = math.log(1000.0)
    ir = (lo * np.exp(-t * k / (rt60 * 1.15))[:, None] +
          mid * np.exp(-t * k / rt60)[:, None] * 0.92 +
          hi * np.exp(-t * k / (rt60 * 0.55))[:, None] * 0.62)
    ir *= (1.0 - np.exp(-t / 0.028))[:, None]        # diffuse build-up, no slap
    ir *= fade_env(n, 0.0, 0.3)[:, None]
    ir /= np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True))
    return ir


def make_plate_ir(rt60=1.15, length=1.7, hp=260.0, lp=8500.0, seed=772):
    n = int(length * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((n, 2))
    lo = bpf(noise, hp, 700.0, 2)
    hi = bpf(noise, 700.0, lp, 2)
    k = math.log(1000.0)
    ir = lo * np.exp(-t * k / (rt60 * 1.1))[:, None] + hi * np.exp(-t * k / (rt60 * 0.8))[:, None] * 0.85
    ir *= (1.0 - np.exp(-t / 0.008))[:, None]
    ir *= fade_env(n, 0.0, 0.12)[:, None]
    ir /= np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True))
    return ir


def process_delay(send, delay_s=0.46875, fb=0.46, repeats=6, lp_fc=3600.0):
    """Tempo-synced ping-pong delay (3/16 note at 96 BPM = 0.46875 s)."""
    out = np.zeros((N, 2), dtype=np.float64)
    d = int(round(delay_s * SR))
    cur = send.astype(np.float64).copy()
    for k in range(1, repeats + 1):
        # each repeat is slightly darker
        cur = lpf(cur, lp_fc, 1)
        if k % 2 == 1:
            seg = cur[:N - k * d, ::-1]
        else:
            seg = cur[:N - k * d]
        if k * d >= N:
            break
        out[k * d:] += seg * (fb ** k)
    out = hpf(out, 220.0, 2)
    return out


def kweight(x):
    """BS.1770 K-weighting filter (48 kHz coefficients)."""
    b1 = np.array([1.53512485958697, -2.69169618940638, 1.19839281085285])
    a1 = np.array([1.0, -1.69065929318241, 0.73248077421585])
    b2 = np.array([1.0, -2.0, 1.0])
    a2 = np.array([1.0, -1.99004745483398, 0.99007225036621])
    y = signal.lfilter(b1, a1, x, axis=0)
    y = signal.lfilter(b2, a2, y, axis=0)
    return y


def integrated_lufs(x):
    """BS.1770-4 integrated loudness, 400 ms blocks / 100 ms hop, absolute + relative gating."""
    y = kweight(np.asarray(x, dtype=np.float64))
    e = y[:, 0] ** 2 + y[:, 1] ** 2
    cs = np.concatenate(([0.0], np.cumsum(e)))
    blk = int(0.4 * SR)
    hop = int(0.1 * SR)
    starts = np.arange(0, len(e) - blk + 1, hop)
    if len(starts) == 0:
        return -99.0
    block = (cs[starts + blk] - cs[starts]) / blk
    with np.errstate(divide="ignore"):
        l = -0.691 + 10.0 * np.log10(np.maximum(block, 1e-20))
    abs_keep = l > -70.0
    if not np.any(abs_keep):
        return -99.0
    rel = -0.691 + 10.0 * np.log10(np.mean(block[abs_keep])) - 10.0
    keep = (l > -70.0) & (l > rel) & (l > -80.0)
    if not np.any(keep):
        return -99.0
    return float(-0.691 + 10.0 * np.log10(np.mean(block[keep])))


def k_level_ungated(x):
    """K-weighted, ungated level of an excerpt (useful for section-to-section comparison)."""
    y = kweight(np.asarray(x, dtype=np.float64))
    e = float(np.mean(y[:, 0] ** 2 + y[:, 1] ** 2))
    return -0.691 + 10.0 * math.log10(max(e, 1e-20))


def true_peak_4x(x):
    """Inter-sample true peak estimate via 4x polyphase oversampling."""
    y = signal.resample_poly(x, 4, 1, axis=0)
    return float(db(np.max(np.abs(y))))


def limit_lookahead(x, ceiling=0.86, look_ms=5.0):
    """Transparent zero-phase-ish look-ahead peak limiter (max 3x look window).
    Returns (limited, gain, min_gain_db).  Hard guarantee: sample peak <= ceiling."""
    W = max(16, int(look_ms * SR / 1000.0))
    a = np.max(np.abs(x), axis=1)
    # env[n] = max of a over [n, n+3W-1]  (max over look-ahead horizon)
    env = maximum_filter1d(a[::-1], size=3 * W)[::-1]
    gain = np.minimum(1.0, ceiling / np.maximum(env, 1e-12))
    ker = np.ones(W) / W
    gain = np.convolve(gain, ker, mode="same")
    y = x * gain[:, None]
    pk = np.max(np.abs(y))
    if pk > ceiling:                       # safety margin (roundoff)
        f = ceiling / pk
        y *= f
        gain *= f
    return y, gain, float(db(np.min(gain)))


def end_fade_env():
    env = np.ones(N, dtype=np.float64)
    i0 = int(round(57.55 * SR))
    i1 = int(round(58.44 * SR))
    x = np.linspace(0.0, 1.0, i1 - i0)
    env[i0:i1] = 0.5 + 0.5 * np.cos(np.pi * x)
    env[i1:] = 0.0
    return env


TARGET_LUFS = -15.0
CEILING = 0.860     # about -1.31 dBFS sample peak (leaves room for inter-sample peaks)


def master(raw, apply_end_fade=True):
    """HP -> end fade -> loudness normalise -> soft tanh glue -> normalise ->
    look-ahead limiter loop -> true-peak guard."""
    x = hpf(raw, 24.0, 2)
    x = x - x.mean(axis=0, keepdims=True)
    if apply_end_fade:
        x = x * end_fade_env()[:, None]
    info = {}

    x = x * (10.0 ** ((TARGET_LUFS - integrated_lufs(x)) / 20.0))
    # gentle full-band soft saturation (only the top of the waveform touches the knee)
    drive = 1.08
    x = np.tanh(drive * x) / drive
    x = x * (10.0 ** ((TARGET_LUFS - integrated_lufs(x)) / 20.0))
    info["after_saturation"] = dict(lufs=integrated_lufs(x), peak_db=float(db(peak(x))),
                                    true_peak_db=true_peak_4x(x))

    lim = 0
    for it in range(4):
        pk = peak(x)
        if pk <= CEILING and true_peak_4x(x) <= -1.00:
            break
        if pk > CEILING:
            x, g, ming = limit_lookahead(x, CEILING, look_ms=5.0)
            lim += 1
            info["limiter_min_gain_db"] = round(ming, 2)
        # re-normalise loudness (limiter slightly reduces it)
        x = x * (10.0 ** ((TARGET_LUFS - integrated_lufs(x)) / 20.0))
        tp = true_peak_4x(x)
        if tp > -1.00 and peak(x) <= CEILING:
            # true-peak guard: tiny downward trim
            x = x * (10.0 ** ((-1.05 - tp) / 20.0))
            break
    info["limiter_passes"] = lim
    info["integrated_lufs_own"] = integrated_lufs(x)
    info["sample_peak_db"] = float(db(peak(x)))
    info["true_peak_4x_db"] = true_peak_4x(x)
    info["rms_db"] = float(db(rms(x)))
    info["crest_db"] = info["sample_peak_db"] - info["rms_db"]
    return x, info


def write_wav24(path, x):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    x = np.clip(x, -1.0, 1.0)
    ints = np.round(x * 8388607.0).astype(np.int32)
    ints = np.clip(ints, -8388608, 8388607)
    b = np.empty((len(x), 2, 3), dtype=np.uint8)
    b[:, :, 0] = (ints & 0xFF).astype(np.uint8)
    b[:, :, 1] = ((ints >> 8) & 0xFF).astype(np.uint8)
    b[:, :, 2] = ((ints >> 16) & 0xFF).astype(np.uint8)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(SR)
        w.writeframes(b.tobytes())


def run_ffprobe(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                            "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return json.loads(r.stdout)
    except Exception as e:
        print("ffprobe error", e)
    return {}


def run_ffmpeg_ebur128(path):
    """Measure with ffmpeg's ebur128 filter and parse summary; returns dict or None."""
    ff = "/opt/homebrew/bin/ffmpeg" if os.path.exists("/opt/homebrew/bin/ffmpeg") else "ffmpeg"
    try:
        r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", str(path), "-filter_complex",
                            "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=240)
        txt = r.stderr
        import re
        out = {}
        m = re.search(r"Integrated loudness:\s*\n\s*I:\s*([\-0-9.]+)\s*LUFS", txt)
        if m:
            out["integrated_lufs"] = float(m.group(1))
        m = re.search(r"Loudness range:\s*\n\s*LRA:\s*([\-0-9.]+)\s*LU", txt)
        if m:
            out["lra_lu"] = float(m.group(1))
        m = re.search(r"True peak:\s*\n\s*Peak:\s*([\-0-9.]+)\s*dBFS", txt)
        if m:
            out["true_peak_dbfs"] = float(m.group(1))
        return out
    except Exception as e:
        print("ebur128 error:", e)
        return None


def analyze_sections(x):
    rows = []
    for (name, b0, b1, f0, f1, desc) in SECTIONS:
        i0, i1 = b0 * SPB, b1 * SPB
        seg = x[i0:i1]
        rows.append(dict(name=name, beat0=b0, beat1=b1, frame0=f0, frame1=f1,
                         t0=round(b0 * BEAT, 4), t1=round(b1 * BEAT, 4),
                         desc=desc,
                         rms_db=round(float(db(rms(seg))), 2),
                         peak_db=round(float(db(peak(seg))), 2),
                         k_loudness_ungated=round(k_level_ungated(seg), 2)))
    return rows


def print_section_table(rows):
    print("\nMastered section levels:")
    print("sec    t0      t1      RMS dBFS  peak dBFS  K-level  desc")
    for r in rows:
        print(f"{r['name']:6s} {r['t0']:6.2f}  {r['t1']:6.2f}   {r['rms_db']:7.2f}   {r['peak_db']:7.2f}   {r['k_loudness_ungated']:6.2f}  {r['desc']}")


# =============================================================================
# 7. Main
# =============================================================================

def main(argv=None):
    global DUCK
    t_start = time.time()
    no_stems = "--no-stems" in (argv or sys.argv[1:])

    build_all()
    group_report()

    # --- shared reverb / delay network --------------------------------------
    print("[score] convolving reverb buses ...", flush=True)
    dly = process_delay(SEND_DELAY)
    SEND_HALL[:] += dly * 0.30
    hall_send = hpf(SEND_HALL, 180.0, 2)
    plate_send = hpf(SEND_PLATE, 260.0, 2)
    hall_ir = make_hall_ir(rt60=3.3, length=4.2, hp=200.0, lp=6200.0, seed=771)
    plate_ir = make_plate_ir(rt60=1.15, length=1.7, hp=260.0, lp=8500.0, seed=772)
    hall_wet = signal.fftconvolve(hall_send, hall_ir, mode="full", axes=0)[:N]
    plate_wet = signal.fftconvolve(plate_send, plate_ir, mode="full", axes=0)[:N]
    print(f"[score] send rms: hall {db(rms(hall_wet)):.1f} dB, plate {db(rms(plate_wet)):.1f} dB, "
          f"delay {db(rms(dly)):.1f} dB", flush=True)

    dry = sum(GROUP[g] for g in GROUP_NAMES)
    premix = dry + dly + hall_wet * 1.0 + plate_wet * 1.0
    print(f"[score] pre-master rms {db(rms(premix)):.2f} dBFS, peak {db(peak(premix)):.2f} dBFS, "
          f"LUFS {integrated_lufs(premix):.2f}", flush=True)

    master_out, minfo = master(premix)
    print("[score] master info:", json.dumps(minfo, indent=2), flush=True)

    # final guarantee: exact 0.30 s digital silence (58.45 -> 58.75 s)
    silence_start = int(round((DUR - 0.30) * SR))
    master_out[silence_start:] = 0.0
    # (fade end was 58.44 s, so no step is introduced here)

    # write 24-bit PCM WAV
    write_wav24(OUT_WAV, master_out)

    # --- verification -------------------------------------------------------
    probe = run_ffprobe(OUT_WAV)
    ebu = run_ffmpeg_ebur128(OUT_WAV)
    rows = analyze_sections(master_out)

    # raw read-back verification (sample count / exactness / silence)
    with wave.open(str(OUT_WAV), "rb") as w:
        nch = w.getnchannels()
        sw = w.getsampwidth()
        fr = w.getframerate()
        nf = w.getnframes()
        rawb = w.readframes(nf)
    pcm = np.frombuffer(rawb, dtype=np.uint8).reshape(-1, 3)
    ints = (pcm[:, 0].astype(np.int32) | (pcm[:, 1].astype(np.int32) << 8) |
            (pcm[:, 2].astype(np.int32) << 16))
    ints = np.where(ints >= 0x800000, ints - 0x1000000, ints)
    pcm2 = ints.astype(np.float64).reshape(-1, 2) / 8388607.0
    pk_int = int(np.max(np.abs(ints)))
    tail_rms = rms(pcm2[silence_start:])
    tail_zero = bool(np.all(ints.reshape(-1, 2)[silence_start:] == 0))
    diffs = np.diff(pcm2[silence_start - 30:silence_start + 10, 0])
    print("\n[verify] wav: channels", nch, "sampwidth", sw, "rate", fr, "frames", nf,
          "duration", nf / fr)
    print("[verify] sample peak (dBFS) %.2f, true peak (4x) %.2f, tail zero: %s, tail rms %.1f" %
          (float(db(pk_int / 8388607.0)), true_peak_4x(pcm2), tail_zero, db(tail_rms)))

    stream = (probe.get("streams") or [{}])[0]
    fmt = probe.get("format", {})
    print("[verify] ffprobe: codec=%s sr=%s ch=%s sample_fmt=%s duration=%s" % (
        stream.get("codec_name"), stream.get("sample_rate"), stream.get("channels"),
        stream.get("sample_fmt"), fmt.get("duration")))
    if ebu:
        print("[verify] ffmpeg ebur128:", ebu)

    analysis = {
        "file": str(OUT_WAV),
        "sample_rate": int(fr), "channels": int(nch), "bit_depth": int(sw * 8),
        "frames": int(nf), "duration_seconds": nf / fr,
        "tempo_bpm": BPM, "beats": 94, "beat_seconds": BEAT,
        "sample_peak_dbfs": round(float(db(pk_int / 8388607.0)), 3),
        "rms_dbfs": round(float(db(rms(pcm2))), 3),
        "true_peak_4x_dbfs": round(true_peak_4x(pcm2), 3),
        "integrated_lufs_own": round(integrated_lufs(pcm2), 3),
        "ffmpeg_ebur128": ebu,
        "last_0p30s_digital_silence": tail_zero,
        "silence_from_seconds": silence_start / SR,
        "sections": rows,
        "master": minfo,
        "ffprobe": {"codec_name": stream.get("codec_name"), "sample_rate": stream.get("sample_rate"),
                    "channels": stream.get("channels"), "bits_per_sample": stream.get("bits_per_sample"),
                    "duration": fmt.get("duration"), "size": fmt.get("size")},
    }
    (HERE / "analysis.json").write_text(json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8")
    print_section_table(rows)

    # --- optional pre-master group stems -------------------------------------
    if not no_stems:
        try:
            STEMS.mkdir(exist_ok=True)
            scale = 10.0 ** ((TARGET_LUFS - integrated_lufs(premix)) / 20.0)
            for i, g in enumerate(GROUP_NAMES):
                write_wav24(STEMS / f"{i + 1:02d}_{g}.wav", GROUP[g] * scale)
            write_wav24(STEMS / "08_hall.wav", hall_wet * scale)
            write_wav24(STEMS / "09_plate.wav", plate_wet * scale)
            write_wav24(STEMS / "10_delay.wav", dly * scale)
            print("[score] stems written to", STEMS)
        except Exception as e:
            print("[score] stems skipped:", e)

    print(f"[score] done in {time.time() - t_start:.1f}s -> {OUT_WAV}", flush=True)
    return analysis


if __name__ == "__main__":
    main()
