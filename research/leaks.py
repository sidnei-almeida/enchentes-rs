"""Compares the inputs of the last week before T with the ones built when nothing after T existed.

Any difference is a leak. The last line is the control: the old way of measuring rivers must fail.
Run with the Python that has torch: python research/leaks.py <repo> <folder of as_of> <T>
"""

import sys

repo, world, T = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, repo + "/research")
import numpy as np
from network import channels, measured

year = int(T[:4])
out = []
for place in (repo, world):
    d = dict(np.load(place + "/data/network.npz"))
    f = np.sqrt(np.maximum(np.load(place + "/data/network-physical.npz")["flow"], 0))
    y = d["at"].astype("datetime64[Y]").astype(int) + 1970
    k = int(np.flatnonzero(d["at"].astype("datetime64[h]") == np.datetime64(T, "h"))[0])
    m = measured(d, y < year)
    pair = [np.concatenate([channels(q), f, f[:, :, 1:] - f[:, :, :1]], 2)[k - 167 : k + 1] for q in (m, d)]
    out.append((pair, [str(c) for c in d["codes"]], d["up"], m))
(a, ca, ua, ma), (b, cb, ub, mb) = out
n = a[0].shape[2]
plain = n - 9
label = lambda j: f"physical {j - plain}" if j >= plain else str(j)
bad = {}
used = 0
worst = 0
for i, c in enumerate(ca):
    if c not in cb:
        continue
    j = cb.index(c)
    if [ca[u] if u >= 0 else None for u in ua[i]] != [cb[u] if u >= 0 else None for u in ub[j]]:
        continue
    used += 1
    p, q = a[0][:, i], b[0][:, j]
    if not (np.isfinite(p).all() and np.isfinite(q).all()):
        continue
    gap = np.abs(p - q)
    worst = max(worst, gap.max())
    for k in np.flatnonzero(gap.max(0) > 1e-3):
        bad.setdefault(label(k), []).append((c, round(float(gap[:, k].max()), 3), int(np.flatnonzero(gap[:, k] > 1e-3)[0]) - 167))
print(f"T {T}: {used} rivers compared, 168 hours, {n} inputs, largest difference {worst:.5f}")
for k, v in bad.items():
    print("   input", k, len(v), "rivers", v[:4])
i = ca.index("86510000")
j = cb.index("86510000")
g = np.abs(a[1][:, i] - b[1][:, j]).max()
print(f"   control, river measured with the whole record as before: difference {g:.3f}, so the test sees a leak" if g > 1e-3 else "   CONTROL FAILED")
