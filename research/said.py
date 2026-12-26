"""Asks the networks saved by research/search.py again, for every river, and keeps the answers.

"past" is the honest exam: the networks of a year that only saw the years before it. "seen" asks
the networks of 2026 about years they learned from; the gap between the two is what they memorised.
Run: python research/said.py   (writes data/said.npz, in the units of data/network.npz)
"""
import sys

import numpy as np
import torch
from network import device
from search import BASE, Lab, Net


def main() -> None:
    lab, out = Lab(), {}
    shape = (len(lab.year), len(lab.codes), 2, 2)
    for name in sys.argv[1:] or ("best1", "best2", "before"):
        past, seen = np.full(shape, np.nan, np.float32), np.full(shape, np.nan, np.float32)
        for y in range(2021, 2027):
            nets = []
            for seed in range(2):
                saved = torch.load(f"data/net-{name}-{y}-{seed}.pt", weights_only=False)
                s = BASE | saved["settings"]
                d, x, *_ = lab.view(y, s["fill"])
                x = x if s["physical"] else x[:, :, :lab.plain]
                net = Net(x.shape[2], s).to(device)
                net.load_state_dict(saved["weights"])
                nets.append((net, x, torch.arange(-s["length"] + 1, 1, device=device), d))
            for r in range(len(lab.codes)):
                past[lab.year == y, r] = lab.say(nets, y, r)
                if y == 2026:
                    for old in range(2021, 2026):
                        seen[lab.year == old, r] = lab.say(nets, old, r)
            print(name, y, flush=True)
        out |= {f"past|{name}": past, f"seen|{name}": seen}
    np.savez("data/said.npz", codes=lab.codes, at=lab.d["at"], level=lab.d["level"], truth=lab.d["truth"], **out)


if __name__ == "__main__":
    main()
