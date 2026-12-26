"""Tries architectures and settings, chooses on every river, and sends the best two to the full exam.

The choice looks at floods of all rivers in 2023 and 2024, each forecast from the years before.
Recipes are compared at the same number of false alarms: each one gets the alarm line that keeps
it within the limit, and wins by floods caught and hours of warning. Otherwise the recipe that
shouts most would win. 2025, 2026 and the towns in network.UNSEEN stay out of it, to show whether the choice holds.
A river is in flood here when it is half again above the level it passes 1% of the time.
Run: python research/search.py   (writes data/search.json and data/net-best1.npz, net-best2.npz)
"""
import json
import os
import time
from pathlib import Path

import network
import numpy as np
import torch
from network import BATCH, HOURS, TOWNS, UNSEEN, ask, channels, device, learn
from torch import nn

QUICK, FULL = int(os.environ.get("QUICK", "1500")), int(os.environ.get("FULL", "2500"))
BASE = {"kind": "lstm", "width": 128, "layers": 1, "length": 96, "drop": 0.2, "speed": 2e-3, "short": 2.0, "brakes": True, "physical": True}
TRIES = [{}, {"seed": 1}, {"seed": 2}, {"width": 64}, {"width": 256}, {"length": 48}, {"length": 168}, {"layers": 2}, {"drop": 0.4}, {"short": 1.0}, {"short": 4.0},
         {"brakes": False}, {"speed": 8e-4}, {"physical": False}, {"kind": "gru"}, {"kind": "conv"}, {"kind": "lstm+attention"},
         {"kind": "transformer", "width": 96, "layers": 3, "speed": 8e-4}]
FLOOD = 1.5
LINES = np.arange(1.0, 3.01, 0.05)  # where the forecast has to reach for the alarm to sound
LIMITS = (0.25, 0.5, 1.0)  # false alarms per river per year


class Net(nn.Module):
    """One body among several, and the same way out for all."""

    def __init__(self, wide: int, s: dict) -> None:
        super().__init__()
        self.kind, w = s["kind"], s["width"]
        self.enter = nn.Linear(wide, w)
        if self.kind.startswith(("lstm", "gru")):
            self.body = (nn.LSTM if "lstm" in self.kind else nn.GRU)(w, w, s["layers"], batch_first=True, dropout=s["drop"] if s["layers"] > 1 else 0)
        elif self.kind == "conv":
            self.body = nn.ModuleList(nn.Conv1d(w, 2 * w, 3, dilation=2**i) for i in range(6))
        else:
            self.place = nn.Parameter(torch.randn(s["length"], w) * 0.02)
            layer = nn.TransformerEncoderLayer(w, 4, 2 * w, 0.1, "gelu", batch_first=True, norm_first=True)
            self.body = nn.TransformerEncoder(layer, s["layers"], enable_nested_tensor=False)
        if "+attention" in self.kind:
            self.look = nn.MultiheadAttention(w, 4, batch_first=True)
        self.leave = nn.Sequential(nn.Dropout(s["drop"]), nn.Linear(w + wide, 64), nn.GELU(), nn.Linear(64, 4))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        z = torch.tanh(self.enter(x))
        if self.kind == "conv":
            z = z.transpose(1, 2)
            for step in self.body:
                a, b = step(nn.functional.pad(z, (2 * step.dilation[0], 0))).chunk(2, 1)
                z = z + torch.tanh(a) * torch.sigmoid(b)
            z = z.transpose(1, 2)
        elif self.kind == "transformer":
            z = self.body(z + self.place)
        else:
            z, _ = self.body(z)
        last = z[:, -1]
        if "+attention" in self.kind:
            last = last + self.look(z[:, -1:], z, z, need_weights=False)[0][:, 0]
        return self.leave(torch.cat([last, x[:, -1]], 1)).view(-1, 2, 2)


def starts(flags: np.ndarray, gap: int) -> list[int]:
    hits = np.flatnonzero(flags)
    return [int(h) for i, h in enumerate(hits) if i == 0 or h - hits[i - 1] > gap]


class Lab:
    """The data once on the card, and a way to train on it with any settings."""

    def __init__(self) -> None:
        with np.load("data/network.npz") as saved:
            self.d = d = dict(saved)
        table = channels(d)
        self.plain = table.shape[2]
        with np.load("data/network-physical.npz") as saved:
            flow = np.sqrt(np.maximum(saved["flow"], 0))
        self.x = torch.from_numpy(np.concatenate([table, flow, flow[:, :, 1:] - flow[:, :, :1]], 2)).to(device)
        self.year = d["at"].astype("datetime64[Y]").astype(int) + 1970
        gauges = self.x.shape[1]
        self.rises = np.stack([np.vstack([d["truth"][h:], np.full((h, gauges), np.nan, np.float32)]) - d["level"] for h in HOURS], 2)
        self.known = np.isfinite(self.rises).all(2) & np.isfinite(d["level"])
        self.known[:200] = False
        self.y = torch.from_numpy(np.nan_to_num(self.rises)).to(device)
        self.codes = [str(c) for c in d["codes"]]

    def train(self, s: dict, test_year: int, seed: int, steps: int) -> tuple[nn.Module, torch.Tensor, torch.Tensor]:
        x = self.x if s["physical"] else self.x[:, :, :self.plain]
        at, river = np.nonzero(self.known & (self.year < test_year)[:, None])
        chance = 0.08 + np.clip(self.rises[at, river].max(1), 0, 1) + 0.2 * (np.abs(self.rises[at, river, 0]) > 0.05)
        drawn = np.random.default_rng(seed).choice(len(at), steps * BATCH, p=chance / chance.sum())
        torch.manual_seed(seed)
        net = Net(x.shape[2], s).to(device)
        windows = torch.arange(-s["length"] + 1, 1, device=device)
        network.SHORT = s["short"]
        learn(net, x, self.y, windows, *(torch.from_numpy(v[drawn]).to(device) for v in (at, river)), steps, s["speed"], True, s["brakes"])
        return net, x, windows

    def exam(self, net: nn.Module, x: torch.Tensor, windows: torch.Tensor, test_year: int) -> dict:
        """Every river in a year, for each alarm line: floods caught, hours of warning, false alarms."""
        lines, floods, rivers, errors = np.zeros((len(LINES), 3)), 0, 0, []
        rows = np.flatnonzero(self.year == test_year)
        for r in range(len(self.codes)):
            seen = np.isfinite(self.d["level"][rows, r])
            if seen.sum() < 2000:
                continue
            said = np.full((len(rows), 2), -9.0)
            said[seen] = ask(net, x, windows, self.d, self.year, test_year, r)[:, :, 0] + self.d["level"][rows, r][seen][:, None]
            heard = np.isfinite(self.d["truth"][rows, r])
            truth, top = np.nan_to_num(self.d["truth"][rows, r], nan=-9), said.max(1)
            hits = starts(truth >= FLOOD, 72)
            floods, rivers = floods + len(hits), rivers + 1
            for i, line in enumerate(LINES):
                alarm = top >= line
                for hour in hits:
                    before = np.flatnonzero(alarm[max(0, hour - 24):hour])
                    lead = min(24, hour) - before[0] if len(before) else 0
                    lines[i] += (lead >= 3, lead, 0)
                # A gauge that went silent after the alarm says nothing about the alarm.
                lines[i, 2] += sum(truth[h:h + 36].max() < FLOOD and heard[h:h + 36].sum() >= 12 for h in starts(alarm, 24))
            big = self.known[rows, r] & (self.rises[rows, r, 1] > 0.3)
            errors += list(np.abs(said[big, 1] - self.d["level"][rows, r][big] - self.rises[rows, r, 1][big]))
        return {"floods": floods, "rivers": rivers, "lines": lines, "error": float(np.mean(errors))}


def main() -> None:
    lab, results = Lab(), []

    def attempt(change: dict) -> None:
        s, start = BASE | change, time.time()
        if any(BASE | r["change"] == s for r in results):
            return
        try:
            parts = [lab.exam(*lab.train(s, y, change.get("seed", 0), QUICK), y) for y in (2023, 2024)]
        except RuntimeError as error:
            print(change, "failed:", str(error)[:100], flush=True)
            return
        floods, rivers, lines = (sum(p[k] for p in parts) for k in ("floods", "rivers", "lines"))
        within = []
        for limit in LIMITS:
            fits = np.flatnonzero(lines[:, 2] <= limit * rivers)
            i = int(fits[0]) if len(fits) else len(LINES) - 1
            within.append({"line": float(LINES[i]), "caught": int(lines[i, 0]), "hours": lines[i, 1] / floods, "false": int(lines[i, 2])})
        points = float(np.mean([w["hours"] + 6 * w["caught"] / floods for w in within]))
        results.append({"points": points, "change": change, "floods": floods, "rivers": rivers, "within": within, "error": np.mean([p["error"] for p in parts])})
        told = " | ".join(f"{w['caught']} {w['hours']:4.1f} h {w['false']:3d} false (line {w['line']:.2f})" for w in within)
        print(f"{points:5.2f} of {floods}: {told}, error {results[-1]['error']:.3f}, {time.time() - start:.0f} s  {change}", flush=True)
        Path("data/search.json").write_text(json.dumps(results, indent=1))

    for change in TRIES:
        attempt(change)
    same = [r["points"] for r in results if set(r["change"]) <= {"seed"}]
    others = [r for r in results if r["points"] > max(same) and not set(r["change"]) <= {"seed"}]
    better, kinds = [r for r in others if "kind" not in r["change"]], [r for r in others if "kind" in r["change"]]
    joined: dict = {}
    for r in sorted(better, key=lambda r: r["points"]):
        joined |= r["change"]
    if len(better) > 1:
        attempt(joined)
    if kinds:
        attempt(joined | max(kinds, key=lambda r: r["points"])["change"])
    print(f"three equal runs: {min(same):.2f} to {max(same):.2f}", flush=True)
    best = sorted((r for r in results if "seed" not in r["change"]), key=lambda r: -r["points"])[:2]
    towns = [c for c in (*TOWNS, *UNSEEN) if c in lab.codes]
    for place, r in enumerate(best, 1):
        s, out = BASE | r["change"], {}
        print("full exam", place, r["change"], flush=True)
        for y in range(2021, 2027):
            nets = [lab.train(s, y, seed, FULL) for seed in range(2)]
            whole = [lab.exam(*n, y) for n in nets]
            lines, n = np.mean([w["lines"] for w in whole], 0), whole[0]["floods"]
            told = " | ".join("{:.0f}, {:.1f} h, {:.0f} false".format(*lines[int(np.argmin(abs(LINES - w["line"])))] / (1, max(n, 1), 1)) for w in r["within"])
            print(f"   {y}: {n} floods in {whole[0]['rivers']} rivers: {told}, error {np.mean([w['error'] for w in whole]):.3f}", flush=True)
            for code in towns:
                g = lab.codes.index(code)
                here = lab.year == y
                seen = np.isfinite(lab.d["level"][here, g])
                full = np.full((here.sum(), 2, 2), np.nan, np.float32)
                full[seen] = np.mean([ask(*n, lab.d, lab.year, y, g) for n in nets], 0) + lab.d["level"][here, g][seen][:, None, None]
                out[f"past|{y}|{code}"] = full * lab.d["size"][g] + lab.d["middle"][g]
            np.savez(f"data/net-best{place}.npz", **out)


if __name__ == "__main__":
    main()
