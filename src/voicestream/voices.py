"""Telling the people on the meeting audio apart, on this computer: "Speaker 1", "Speaker 2"… then their names.

Everyone heard through the computer's audio arrives on one channel, ``Others``. Each of those lines is
turned into a *voice embedding* — 256 numbers that are close for two lines of the same voice and far for
two different voices — by a small speaker-recognition model (WeSpeaker's ResNet34, trained on VoxCeleb,
26 MB, run with ONNX Runtime). The lines are then grouped as they come (:class:`VoiceClusters`): a line
close enough to a voice already heard is that voice, else it is a new one. Nothing leaves the computer,
whichever speech-to-text backend runs.

::

    meeting audio ─ utterance ─▶ fbank (80 mel) ─▶ ResNet34 ─▶ embedding ─▶ nearest voice:
        ≥ SAME_VOICE                         that voice (its centroid moves)
        between NEW_VOICE and SAME_VOICE     unsure: the nearest voice, its centroid unmoved
        < NEW_VOICE, a line of ≥ 2 s         maybe someone new: a new voice once CONFIRM such lines agree,
                                             the nearest voice until then
    meeting ends ─▶ consolidate(): every line again against every voice; voices that are one person merged,
                    voices of a few seconds given to the nearest; numbered again in order of appearance

One person is the starting assumption: a second voice needs clear and repeated evidence. Before 0.7.0 one odd
line (a laugh, a noisy second, a network glitch) was enough to make "Speaker 2", and one person on a phone
line could end up as three or four voices.

Only a meeting's own voices are kept, and only while it lasts: the embeddings are dropped with the
meeting, never written to disk (a stored voiceprint that identifies someone is biometric data). What a
meeting keeps is each line's voice number and the names given to the voices (:attr:`Meeting.voices`).

Limits, by design: a line shorter than :data:`MIN_SPEECH_S` has too little voice to tell (it gets the
voice of the line before it when that one was close in time, else none); two people talking over each
other are one line, given to whichever voice dominates; the same person through a different microphone
mid-meeting may become a second voice — you can give both the same name.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import httpx
import numpy as np

from .config import Config

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
MODEL_NAME = "wespeaker_en_voxceleb_resnet34_LM.onnx"
MODEL_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{MODEL_NAME}"
MODEL_SHA256 = "e9848563da86f263117134dfd7ad63c92355b37de492b55e325400c9d9c39012"
MODEL_SIZE = 26_530_550

MIN_SPEECH_S = 1.0
"""Shorter lines carry too little voice to place on their own."""
MAX_SPEECH_S = 20.0
"""Longer lines are embedded from their first this-many seconds: enough for the voice, and bounded work."""
SAME_VOICE = 0.4
"""Cosine similarity from which a line is a voice already heard. Measured on real recordings cut into 1.5–4 s lines:
the same person scores 0.5–0.75, two people below 0.25; at telephone quality 0.4 still puts 97 % of lines on the
right voice (0.35: 90 %). Above it, one person may now and then become two voices — fixed by giving both one name;
below it, two people would share a voice, which no name can undo."""
NEW_VOICE = 0.25
"""Below this against every voice heard, a line may be someone new: two people score under it, the same person
almost never. Between it and :data:`SAME_VOICE` a line is unsure: it goes to the nearest voice, unmoved."""
MIN_NEW_VOICE_S = 2.0
"""A line shorter than this never starts a voice: too little of it to be sure."""
CONFIRM = 2
"""Lines that must agree (≥ :data:`SAME_VOICE` among themselves) before a new voice is told."""
MERGE_VOICES = 0.5
"""At the end, two voices whose average voices are this close are one person (the averages of one person's lines
sit far closer than any two of its lines; two people's, far below)."""
SMALL_VOICE_S = 6.0
"""At the end, a voice with less speech than this is given to the nearest voice (unless you named it)."""
MAX_VOICES = 12
"""A meeting never has more voices than this: past it, a line goes to the nearest one."""
CARRY_OVER_S = 3.0
"""A line too short to place, starting within this long after the previous meeting-audio line, is that voice."""


# ------------------------------------------------------------------ features


@lru_cache(maxsize=4)
def _mel_banks(num_bins: int, fft: int, rate: int, low: float, high: float) -> np.ndarray:
    """Kaldi's triangular mel filters (``mel = 1127 ln(1 + f/700)``), over the ``fft // 2`` first bins."""

    def mel(f: np.ndarray | float) -> np.ndarray:
        return 1127.0 * np.log(1.0 + np.asarray(f, dtype=np.float64) / 700.0)

    half = fft // 2
    bin_mel = mel(np.arange(half) * rate / fft)
    lo, hi = float(mel(low)), float(mel(high))
    delta = (hi - lo) / (num_bins + 1)
    banks = np.zeros((num_bins, half), dtype=np.float64)
    for b in range(num_bins):
        left, center, right = lo + b * delta, lo + (b + 1) * delta, lo + (b + 2) * delta
        up = (bin_mel - left) / (center - left)
        down = (right - bin_mel) / (right - center)
        banks[b] = np.where((bin_mel > left) & (bin_mel < right), np.minimum(up, down), 0.0)
    return banks.astype(np.float32)


def fbank(samples: np.ndarray, num_bins: int = 80) -> np.ndarray:
    """Kaldi-compatible log mel filterbank (25 ms frames every 10 ms, Hamming window, pre-emphasis 0.97, no
    dither, no energy), as WeSpeaker computes it for its models; samples on the int16 scale. ``(frames, bins)``."""
    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    length, shift, fft = 400, 160, 512
    if x.size < length:
        return np.zeros((0, num_bins), dtype=np.float32)
    n = 1 + (x.size - length) // shift
    idx = np.arange(length)[None, :] + shift * np.arange(n)[:, None]
    frames = x[idx]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)
    frames = frames * np.hamming(length).astype(np.float32)
    power = np.abs(np.fft.rfft(frames, n=fft, axis=1)[:, : fft // 2]) ** 2
    energies = power.astype(np.float32) @ _mel_banks(num_bins, fft, SAMPLE_RATE, 20.0, SAMPLE_RATE / 2).T
    return np.log(np.maximum(energies, np.finfo(np.float32).eps)).astype(np.float32)


# --------------------------------------------------------------------- model


class Embedder(Protocol):
    def embed(self, samples: np.ndarray) -> np.ndarray | None:
        """A unit-length voice embedding of ``samples`` (int16, 16 kHz), ``None`` when there is too little."""


class OnnxEmbedder:
    """The WeSpeaker model, run by ONNX Runtime on the CPU (a fraction of a second per line, off the loop)."""

    def __init__(self, path: Path) -> None:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2  # beside speech-to-text, which wants the cores more
        opts.log_severity_level = 3
        self._session = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name

    def embed(self, samples: np.ndarray) -> np.ndarray | None:
        feats = fbank(samples[: int(MAX_SPEECH_S * SAMPLE_RATE)])
        if feats.shape[0] < int(MIN_SPEECH_S * 100):
            return None
        feats = feats - feats.mean(axis=0, keepdims=True)  # per-line mean normalisation, as in training
        emb = self._session.run(None, {self._input: feats[None, :, :]})[0][0].astype(np.float32)
        norm = float(np.linalg.norm(emb))
        return emb / norm if norm > 0 else None


def model_path(cfg: Config) -> Path:
    from .stt_models import models_dir

    return models_dir(cfg) / MODEL_NAME


def is_installed(cfg: Config) -> bool:
    p = model_path(cfg)
    with contextlib.suppress(OSError):
        return p.stat().st_size == MODEL_SIZE
    return False


def available() -> bool:
    """ONNX Runtime is installed (``pip install 'voicestream[voices]'``; the Mac app has it)."""
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


async def download(cfg: Config, client: httpx.AsyncClient | None = None) -> Path:
    """Fetch the model once (resuming a partial file), check its SHA-256 and move it into place."""
    from .stt_models import DownloadError, _fetch, _why

    dest = model_path(cfg)
    if is_installed(cfg):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    own = client is None
    client = client or httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(30.0, read=60.0))
    try:
        await _fetch(client, MODEL_URL, part, None)
    except (httpx.TransportError, httpx.HTTPStatusError) as exc:
        raise DownloadError(f"could not download the voice model: {_why(exc)}") from exc
    finally:
        if own:
            await client.aclose()
    digest = await asyncio.to_thread(lambda: hashlib.sha256(part.read_bytes()).hexdigest())
    if digest != MODEL_SHA256:
        with contextlib.suppress(OSError):
            part.unlink()
        raise DownloadError("the voice model is damaged (checksum mismatch); it is downloaded again next time")
    os.replace(part, dest)
    log.info("voice model ready at %s", dest)
    return dest


# ---------------------------------------------------------------- clustering


@dataclass(eq=False)
class _Voice:
    number: int
    centroid: np.ndarray
    count: int = 1


@dataclass(eq=False)
class _Line:
    t_start: float
    seconds: float
    emb: np.ndarray
    voice: int


def _unit(v: np.ndarray) -> np.ndarray:
    return v / max(float(np.linalg.norm(v)), 1e-9)


def _nearest(voices: list[_Voice], emb: np.ndarray) -> tuple[_Voice | None, float]:
    best, score = None, -1.0
    for v in voices:
        s = float(np.dot(emb, _unit(v.centroid)))
        if s > score:
            best, score = v, s
    return best, score


MAX_REGROUP_LINES = 2500
"""Past this many lines the end-of-meeting pass keeps the voices found live (its time grows with the cube)."""


def _agglomerate(embs: np.ndarray, threshold: float) -> list[list[int]]:
    """Lines grouped from scratch: the two groups whose average voices are closest become one, until no two
    are at least ``threshold`` alike. Returns the groups, as line indexes."""
    n = len(embs)
    sums = embs.astype(np.float64).copy()
    alive = np.ones(n, dtype=bool)
    groups: list[list[int]] = [[i] for i in range(n)]
    units = sums / np.maximum(np.linalg.norm(sums, axis=1, keepdims=True), 1e-9)
    sim = units @ units.T
    np.fill_diagonal(sim, -np.inf)
    while alive.sum() > 1:
        flat = int(np.argmax(sim))
        a, b = divmod(flat, n)
        if sim[a, b] < threshold:
            break
        sums[a] += sums[b]
        groups[a] += groups[b]
        groups[b] = []
        alive[b] = False
        sim[b, :] = -np.inf
        sim[:, b] = -np.inf
        ua = sums[a] / max(float(np.linalg.norm(sums[a])), 1e-9)
        units[a] = ua
        row = units @ ua
        row[~alive] = -np.inf
        row[a] = -np.inf
        sim[a, :] = row
        sim[:, a] = row
    return [g for g in groups if g]


@dataclass
class Consolidation:
    """What :meth:`VoiceClusters.consolidate` decided: each embedded line's voice (by its start, as given to
    :meth:`VoiceClusters.assign`) and, for lines placed without an embedding, each old voice's new number."""

    lines: dict[float, int]
    voices: dict[int, int]


@dataclass
class VoiceClusters:
    """One meeting's voices, grouped as lines come in, then once more when it ends. Lives in memory only."""

    threshold: float = SAME_VOICE
    new_below: float = NEW_VOICE
    voices: list[_Voice] = field(default_factory=list)
    pending: list[_Voice] = field(default_factory=list)
    """Voices maybe heard: lines far from every voice, waiting for :data:`CONFIRM` of them to agree."""
    lines: list[_Line] = field(default_factory=list)
    """Every line placed from its embedding, for :meth:`consolidate` (memory only, gone with the meeting)."""
    _last: tuple[int, float] | None = None
    """(voice, end time) of the last line placed."""

    def assign(self, emb: np.ndarray | None, t_start: float, t_end: float) -> int | None:
        """The voice number (1, 2…) of a line with this embedding, ``None`` when it can't be told."""
        if emb is None:
            last = self._last
            if last is not None and 0 <= t_start - last[1] <= CARRY_OVER_S:
                self._last = (last[0], t_end)
                return last[0]
            return None
        best, score = _nearest(self.voices, emb)
        if best is None:
            best = self._new(emb)
        elif score >= self.threshold or len(self.voices) >= MAX_VOICES:
            best.centroid = best.centroid + (emb - best.centroid) / (best.count + 1)  # running mean
            best.count += 1
        elif score < self.new_below and t_end - t_start >= MIN_NEW_VOICE_S:
            best = self._maybe_new(emb) or best
        # else unsure: the nearest voice, which this line doesn't move
        self.lines.append(_Line(t_start, t_end - t_start, emb, best.number))
        self._last = (best.number, t_end)
        return best.number

    def _new(self, emb: np.ndarray, count: int = 1) -> _Voice:
        v = _Voice(len(self.voices) + 1, emb.copy(), count)
        self.voices.append(v)
        return v

    def _maybe_new(self, emb: np.ndarray) -> _Voice | None:
        """A line far from every voice: a new voice once :data:`CONFIRM` such lines agree, else ``None``."""
        cand, score = _nearest(self.pending, emb)
        if cand is None or score < self.threshold:
            cand = _Voice(0, emb.copy())
            self.pending = [*self.pending[-19:], cand]
        else:
            cand.centroid = cand.centroid + (emb - cand.centroid) / (cand.count + 1)
            cand.count += 1
        if cand.count < CONFIRM:
            return None
        self.pending = [p for p in self.pending if p is not cand]
        return self._new(cand.centroid, cand.count)

    def consolidate(self, names: dict[int, str] | None = None) -> Consolidation:
        """The meeting's voices once it has ended, from all its lines at once: every line goes to the voice it
        is nearest, voices closer than :data:`MERGE_VOICES` become one, a voice with less than
        :data:`SMALL_VOICE_S` of speech joins the nearest, and the voices are numbered again in order of
        appearance. ``names``: voices named so far (by you): two of them with different names stay apart, and
        a named voice is never folded into another."""
        names = {k: " ".join(v.split()).casefold() for k, v in (names or {}).items() if v.strip()}
        if not self.lines:
            return Consolidation({}, {})
        groups: dict[int, list[_Line]] = {}
        if not names and len(self.lines) <= MAX_REGROUP_LINES:
            # nothing named yet: the voices again from scratch, so a person the live pass missed is found too
            found = _agglomerate(np.stack([x.emb for x in self.lines]), MERGE_VOICES)
            for k, idx in enumerate(found):
                groups[-(k + 1)] = [self.lines[i] for i in idx]
        else:
            for line in self.lines:
                groups.setdefault(line.voice, []).append(line)

        def centroid(ls: list[_Line]) -> np.ndarray:
            return _unit(np.mean([x.emb for x in ls], axis=0))

        def label(numbers: set[int]) -> str | None:
            found = {names[n] for n in numbers if n in names}
            return found.pop() if len(found) == 1 else ("" if found else None)

        members: dict[int, set[int]] = {v: {v} for v in groups}  # final voice → the voices it took in
        for _ in range(3):  # each line to its nearest voice, then the voices again from their lines
            cents = {v: centroid(ls) for v, ls in groups.items() if ls}
            if len(cents) < 2:
                break
            regrouped: dict[int, list[_Line]] = {v: [] for v in groups}
            for line in self.lines:
                regrouped[max(cents, key=lambda v: float(np.dot(line.emb, cents[v])))].append(line)
            for v in [v for v, ls in regrouped.items() if not ls and v not in names]:
                # every line of it is nearer another voice: what it stood for goes to the nearest one
                into = max((k for k in cents if k != v and k in regrouped), key=lambda k: float(np.dot(cents[v], cents[k])))
                members[into] |= members.pop(v)
                del regrouped[v]
            groups = regrouped

        def apart(a: int, b: int) -> bool:
            la, lb = label(members[a]), label(members[b])
            return la == "" or lb == "" or (la is not None and lb is not None and la != lb)

        def join(into: int, other: int) -> None:
            groups[into] = groups[into] + groups.pop(other)
            members[into] |= members.pop(other)

        while len(groups) > 1:  # one person heard as several voices
            cents = {v: centroid(ls) for v, ls in groups.items() if ls}
            pairs = [(float(np.dot(cents[a], cents[b])), a, b) for a in cents for b in cents if a < b and not apart(a, b)]
            best = max(pairs, default=None)
            if best is None or best[0] < MERGE_VOICES:
                break
            _, a, b = best
            if sum(x.seconds for x in groups[a]) >= sum(x.seconds for x in groups[b]):
                join(a, b)
            else:
                join(b, a)
        while len(groups) > 1:  # a few seconds of an odd voice
            small = [v for v, ls in groups.items()
                     if ls and sum(x.seconds for x in ls) < SMALL_VOICE_S and label(members[v]) is None]
            if not small:
                break
            v = min(small, key=lambda k: sum(x.seconds for x in groups[k]))
            cents = {k: centroid(ls) for k, ls in groups.items() if ls and k != v and not apart(k, v)}
            settled = {k: c for k, c in cents.items() if k not in small}
            cents = settled or cents  # to a voice that is someone, not to another odd few seconds
            if not cents:
                break
            mine = centroid(groups[v])
            join(max(cents, key=lambda k: float(np.dot(mine, cents[k]))), v)

        order = sorted(groups, key=lambda v: min((x.t_start for x in groups[v]), default=float("inf")))
        number = {v: i + 1 for i, v in enumerate(order)}
        lines = {x.t_start: number[v] for v, ls in groups.items() for x in ls}
        # a live voice's new number: where most of its lines went (for its lines placed without an embedding)
        votes: dict[int, dict[int, float]] = {}
        for x in self.lines:
            new = lines[x.t_start]
            votes.setdefault(x.voice, {}).setdefault(new, 0.0)
            votes[x.voice][new] += x.seconds
        renumber = {old: max(v, key=lambda k: v[k]) for old, v in votes.items()}
        renumber.update({old: number[v] for v, olds in members.items() for old in olds if old > 0 and old not in renumber})
        return Consolidation(lines, renumber)


@dataclass
class AudioRing:
    """The last ``seconds`` of one source's audio, on the capture clock: what a line just transcribed said."""

    seconds: float = 60.0
    _chunks: list[tuple[float, np.ndarray]] = field(default_factory=list)

    def add(self, t_start: float, samples: np.ndarray) -> None:
        self._chunks.append((t_start, samples))
        horizon = t_start - self.seconds
        while self._chunks and self._chunks[0][0] + self._chunks[0][1].size / SAMPLE_RATE < horizon:
            self._chunks.pop(0)

    def clip(self, t_start: float, t_end: float) -> np.ndarray:
        parts: list[np.ndarray] = []
        for t0, s in self._chunks:
            t1 = t0 + s.size / SAMPLE_RATE
            if t1 <= t_start or t0 >= t_end:
                continue
            a = max(0, int(round((t_start - t0) * SAMPLE_RATE)))
            b = min(s.size, int(round((t_end - t0) * SAMPLE_RATE)))
            parts.append(s[a:b])
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.int16)


def make_embedder(cfg: Config) -> Any | None:
    """The embedder when the model and ONNX Runtime are there, else ``None`` (and why, logged once)."""
    if not available():
        log.info("voices: ONNX Runtime is not installed; meeting audio stays one voice (pip install 'voicestream[voices]')")
        return None
    if not is_installed(cfg):
        return None
    try:
        return OnnxEmbedder(model_path(cfg))
    except Exception as exc:  # noqa: BLE001 - a damaged file, an unsupported CPU: one voice, said in the log
        log.info("voices: could not load the voice model (%s); meeting audio stays one voice", exc)
        return None
