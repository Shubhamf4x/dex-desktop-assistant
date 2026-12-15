import numpy as np

WINDOW = np.hanning(320)
BANDS = np.round(np.geomspace(2, 150, 25)).astype(int)
BANDS = np.maximum.accumulate(BANDS - np.arange(25)) + np.arange(25)


def features(pcm, gate):
    x = np.frombuffer(pcm, np.int16).astype(float).reshape(-1, 320)
    voiced = np.mean(x * x, axis=1) > (32768 * 10 ** (gate / 20)) ** 2
    energy = np.abs(np.fft.rfft(x * WINDOW)) ** 2
    powers = np.add.reduceat(energy, BANDS, axis=1)[:, :-1]
    shape = np.log(powers + powers.max(axis=1, keepdims=True) * 1e-5 + 1)
    shape -= shape.mean(axis=1, keepdims=True)
    tilt = np.linspace(-1, 1, 24)
    shape -= (shape @ tilt)[:, None] * tilt / (tilt @ tilt)
    shape /= np.maximum(1.0, np.linalg.norm(shape, axis=1, keepdims=True))
    shape[~voiced] = 0
    return shape.astype(np.float32)


def sample(pcm, gate):
    frames = features(pcm, gate)
    speech = np.flatnonzero(np.any(frames, axis=1))
    if len(speech) < 8:
        raise ValueError("Too little speech. Say Hey Dex at your normal volume.")

    dense = speech[np.r_[speech[2:] - speech[:-2] <= 4, False, False]]
    if len(dense) < 4:
        raise ValueError("Too little continuous speech. Please try again.")

    groups = np.split(dense, np.where(np.diff(dense) > 16)[0] + 1)
    dense = max(groups, key=len)
    clip = frames[dense[0] : dense[-1] + 3]
    if len(clip) > 95:
        raise ValueError("Say only Hey Dex once per sample, with no command.")
    return np.rint(clip * 100).astype(np.int8).tolist()


def score(template, window):

    n, m = len(template), len(window)
    if m < 0.68 * n:
        return 0.0
    active = np.flatnonzero(np.any(template, axis=1))
    if not len(active):
        return 0.0
    sims = np.einsum("ik,jk->ij", template[active], window)
    lengths = np.rint(n * np.array([0.75, 0.88, 1.0, 1.12, 1.25])).astype(int)
    lengths = lengths[lengths <= m + 2]
    if not len(lengths):
        return 0.0
    centers = m - 1 - np.rint((n - 1 - active) * lengths[:, None] / n).astype(int)
    centers = centers[:, None, :] - np.array([0, 3, 6])[None, :, None]
    indices = centers[..., None] + np.arange(-3, 4)
    values = sims[np.arange(len(active))[:, None], indices.clip(0, m - 1)]
    values[(indices < 0) | (indices >= m)] = 0
    return float(values.max(axis=-1).mean(axis=-1).max())


def enroll(clips, settings):
    gate = int(np.clip(settings.get("gate", -65), -69, -55))
    patterns = [sample(pcm, gate) for pcm in clips]
    return build(patterns, settings)


def build(patterns, settings):
    gate = int(np.clip(settings.get("gate", -65), -69, -55))
    templates = [np.asarray(p, np.float32) / 100 for p in patterns]
    validation = [
        max(score(other, item) for other in templates if other is not item) for item in templates
    ]
    if np.median(validation) < 0.38:
        raise ValueError("The samples varied too much. Read each line at the same distance.")
    threshold = round(float(np.clip(np.median(validation) - 0.065, 0.69, 0.86)), 3)
    return {"patterns": patterns, "pattern_gate": gate, "pattern_threshold": threshold}


class Matcher:
    def __init__(self, settings):
        self.templates = [np.asarray(p, np.float32) / 100 for p in settings["patterns"]]
        self.gate = settings["pattern_gate"]
        self.threshold = settings["pattern_threshold"]
        self.history = np.empty((0, 24), np.float32)

    def match(self, pcm):
        self.history = np.concatenate((self.history, features(pcm, self.gate)))[-130:]
        if not self.history[-10:].any():
            return False
        return any(score(t, self.history) >= self.threshold for t in self.templates)
