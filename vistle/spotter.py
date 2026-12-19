"""Match speech at natural or normalized speed, then verify local sound coverage."""

import numpy as np
from scipy.ndimage import gaussian_filter1d

from vistle.dtw import dtw_distance
from vistle.mfcc import MfccExtractor

# First pass: whole-phrase distance limits.
MATCH_CAP = 2.00
# A match this far under the saved threshold is the phrase, not a near miss.
CLEAR_FRACTION = 0.78
CLEAR_CAP = 2.05
# Lowest allowed local cosine similarity, measured on the speech benchmark.
MIN_COVERAGE = 0.16
MAX_LOCAL_DROP = 0.41
MIN_FRAMES = 20
# Still refuse coughs that are far shorter than the enrolled phrase.
MIN_FAST_FRACTION = 0.18
MAX_SLOW_FRACTION = 2.80
MAX_FRAMES = 340


class SpotResult:
    def __init__(self, accept: bool, distance: float, reason: str):
        self.accept = accept
        self.distance = distance
        self.reason = reason


def _as_39(mfcc: np.ndarray) -> np.ndarray:
    if mfcc.ndim != 2 or mfcc.shape[0] == 0:
        return mfcc
    if mfcc.shape[1] == 39:
        return mfcc
    if mfcc.shape[1] == 13:
        delta = MfccExtractor.compute_deltas(mfcc)
        delta2 = MfccExtractor.compute_deltas(delta)
        return np.hstack([mfcc, delta, delta2]).astype(np.float32)
    return mfcc


def _resample_frames(seq: np.ndarray, target_len: int) -> np.ndarray:
    n, dim = seq.shape
    if n == target_len:
        return seq.astype(np.float32, copy=False)
    if n < 1 or target_len < 1:
        return np.zeros((max(target_len, 0), dim), dtype=np.float32)
    src = seq if n > 1 else np.repeat(seq, 2, axis=0)
    x_old = np.linspace(0.0, 1.0, src.shape[0])
    x_new = np.linspace(0.0, 1.0, target_len)
    out = np.empty((target_len, dim), dtype=np.float32)
    for k in range(dim):
        out[:, k] = np.interp(x_new, x_old, src[:, k])
    return out


def _on_enrollment_clock(mfcc: np.ndarray, target_len: int) -> np.ndarray:
    """Static cepstra warped to the enrolled length, then deltas recomputed.

    Deltas taken on the original clock get larger when the same phrase is
    said faster. Recomputing them after the warp removes that tempo penalty
    without throwing away the phonetic shape.
    """
    feat = _as_39(mfcc)
    static = feat[:, :13]
    warped = _resample_frames(static, target_len)
    delta = MfccExtractor.compute_deltas(warped)
    delta2 = MfccExtractor.compute_deltas(delta)
    # Shape carries identity. Velocity is down-weighted so leftover timing
    # error cannot outvote a correct phrase.
    return np.hstack([warped, delta * 0.65, delta2 * 0.35]).astype(np.float32)


def _robust_distance(query: np.ndarray, templates) -> float:
    """Mean of the two nearest takes. One lucky template cannot fire alone."""
    dists = []
    for tmpl in templates:
        if tmpl.ndim != 2 or tmpl.shape[0] == 0 or tmpl.shape[1] != query.shape[1]:
            continue
        dists.append(dtw_distance(query, tmpl))
    if not dists:
        return float("inf")
    dists.sort()
    if len(dists) == 1:
        return float(dists[0])
    return float(np.mean(dists[:2]))


def _normalized_distance(query: np.ndarray, templates) -> float:
    lengths = [t.shape[0] for t in templates if getattr(t, "ndim", 0) == 2 and t.shape[0] > 0]
    if not lengths:
        return float("inf")
    target = int(np.clip(int(np.median(lengths)), 40, 140))
    q = _on_enrollment_clock(query, target)
    warped = [_on_enrollment_clock(t, target) for t in templates]
    return _robust_distance(q, warped)


def _speech_shape(features: np.ndarray) -> np.ndarray:
    """Compare static cepstra on a common clock without VAD padding."""
    smooth = gaussian_filter1d(features[:, :13], sigma=1.4, axis=0)
    # C0 tracks log energy in standard deviations after normalization.
    active = np.flatnonzero(smooth[:, 0] > -0.35)
    if active.size >= 2:
        smooth = smooth[active[0]:active[-1] + 1]
    shape = _resample_frames(smooth, 40).copy()
    shape -= shape.mean(axis=0)
    shape /= shape.std(axis=0) + 0.1
    return shape


def _covers_phrase(query: np.ndarray, templates) -> bool:
    """Check for both missing and extra sounds, even on clear DTW matches.

    Allow a local shift of 1/8 of the phrase. Average across takes and
    over a tenth of the phrase so a single bad frame cannot veto a match.
    """
    live = _speech_shape(query)
    positions = np.arange(len(live))
    outside = np.abs(positions[:, None] - positions) > 5
    norms = np.linalg.norm(live, axis=1)
    coverage = []
    aligned = []
    for template in templates:
        if template.ndim != 2 or not len(template) or template.shape[1] != query.shape[1]:
            continue
        saved = _speech_shape(template)
        similarity = (live @ saved.T) / (np.outer(norms, np.linalg.norm(saved, axis=1)) + 0.01)
        similarity[outside] = -1
        aligned.append(similarity.diagonal().mean())
        coverage.append([similarity.max(axis=0), similarity.max(axis=1)])
    if not coverage:
        return False
    window = np.full(4, 0.25)
    # Consistent timbre changes lower similarity everywhere. A missing
    # sound causes a much sharper local drop than a change of speaker.
    profile = np.mean(coverage, axis=0)
    mean = float(profile.mean())
    # A high local match that relies on large time shifts can conceal an
    # extra syllable. Allow more drift when noise weakens the whole signal.
    if mean > 0.87 and mean - np.mean(aligned) > 0.25:
        return False
    # In very similar phrases, one substituted consonant can be the only
    # difference. Require more local agreement as the overall fit improves.
    allowance = MAX_LOCAL_DROP - 0.6 * max(0.0, mean - 0.80)
    floor = max(MIN_COVERAGE, mean - allowance)
    for row in profile:
        weakest = np.convolve(row, window, mode="valid").min()
        if weakest < floor:
            return False
    return True


def resembles_ignored(query, templates, ignored):
    """Veto only when a taught soundalike clearly beats the closest true take."""
    if not ignored:
        return False
    live = _speech_shape(query)

    def similarity(take):
        saved = _speech_shape(take)
        return float(np.sum(live * saved) /
                     (np.linalg.norm(live) * np.linalg.norm(saved) + 1e-8))

    best = max(map(similarity, ignored))
    return best >= 0.65 and best > max(map(similarity, templates)) + 0.08


def evaluate(query_mfcc: np.ndarray, templates, threshold: float, avg_frames: float, ignored=()) -> SpotResult:
    if query_mfcc is None or getattr(query_mfcc, "ndim", 0) != 2 or query_mfcc.shape[0] == 0:
        return SpotResult(False, float("inf"), "empty")

    query = _as_39(query_mfcc)
    bank = [_as_39(t) for t in templates]
    frames = int(query.shape[0])
    enrolled = float(avg_frames) if avg_frames and avg_frames > 0 else float(frames)

    lo = max(float(MIN_FRAMES), enrolled * MIN_FAST_FRACTION)
    hi = min(float(MAX_FRAMES), max(enrolled * MAX_SLOW_FRACTION, lo + 30.0))
    if frames < lo or frames > hi:
        return SpotResult(False, float("inf"), "duration")

    raw = _robust_distance(query, bank)
    if not np.isfinite(raw):
        return SpotResult(False, float("inf"), "invalid")

    clear_bar = min(float(threshold) * CLEAR_FRACTION, CLEAR_CAP)
    match_bar = min(float(threshold) * 0.82, MATCH_CAP)

    if raw < clear_bar:
        distance, reason = raw, "clear"
    elif raw > float(threshold) * 1.6:
        return SpotResult(False, raw, "far")
    else:
        distance = _normalized_distance(query, bank)
        if not np.isfinite(distance) or distance >= match_bar:
            return SpotResult(False, raw, "near-miss" if raw < threshold else "far")
        reason = "match"

    if not _covers_phrase(query, bank):
        return SpotResult(False, distance, "near-miss")
    if resembles_ignored(query, bank, ignored):
        return SpotResult(False, distance, "soundalike")
    return SpotResult(True, distance, reason)
