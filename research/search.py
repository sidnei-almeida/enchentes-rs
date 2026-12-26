"""Tries architectures and settings, chooses on every river, and sends the best two to the full exam.

The choice looks at floods of all rivers in 2023 and 2024, each forecast from the years before.
Recipes are compared at the same number of false alarms: each one gets the alarm line that keeps
it within the limit, and wins by floods caught and hours of warning. Otherwise the recipe that
shouts most would win. 2025, 2026 and the towns in network.UNSEEN stay out of it, to show whether the choice holds.
Each river is measured only by the years before the one in test, and the rain forecast is the one
really issued the day before since February 2024 (before that, an archive that knows a little more).
A river is in flood here above the level it passes 1% of the time, close to the official level of the towns.
Run: python research/search.py [final]   (writes data/search.json and data/net-best1.npz, net-best2.npz; final
trains again, on the data of now, the recipes already chosen)
"""
import json
import os
import sys
import time
from pathlib import Path

import network
import numpy as np
import torch
from counting import floods, leads, wrong
from network import BATCH, HOURS, TOWNS, UNSEEN, ask, channels, device, learn, measured
from torch import nn

QUICK, FULL = int(os.environ.get("QUICK", "1500")), int(os.environ.get("FULL", "2500"))
BASE = {"kind": "lstm", "width": 128, "layers": 1, "length": 96, "drop": 0.2, "speed": 2e-3, "short": 2.0, "brakes": True, "physical": True, "fill": False}
TRIES = [{}, {"seed": 1}, {"seed": 2}, {"width": 64}, {"width": 256}, {"length": 48}, {"length": 168}, {"layers": 2}, {"drop": 0.4}, {"short": 1.0}, {"short": 4.0},
         {"brakes": False}, {"speed": 8e-4}, {"physical": False}, {"fill": True}, {"kind": "gru"}, {"kind": "conv"}, {"kind": "lstm+attention"},
         {"kind": "transformer", "width": 96, "layers": 3, "speed": 8e-4}]
FLOOD = 1.0  # the official flood level of the towns goes from 0.85 to 1.7, with most of them near 1.1
LINES = np.arange(0.6, 2.51, 0.02)  # where the forecast has to reach for the alarm to sound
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


class Lab:
    """The data as it could be known before each year, and a way to train on it with any settings."""

    def __init__(self) -> None:
        with np.load("data/network.npz") as saved:
            self.d = dict(saved)
        with np.load("data/network-physical.npz") as saved:
            flow, self.late = np.sqrt(np.maximum(saved["flow"], 0)), saved["late"]
        self.flow = np.concatenate([flow, flow[:, :, 1:] - flow[:, :, :1]], 2)
        self.year = self.d["at"].astype("datetime64[Y]").astype(int) + 1970
        self.codes = [str(c) for c in self.d["codes"]]
        self.kept: dict[tuple[int, bool], tuple] = {}

    def view(self, test_year: int, fill: bool) -> tuple:
        """The data for one year of test: what goes in, what comes out, and the hours that can be used."""
        if (test_year, fill) not in self.kept:
            while len(self.kept) >= 2:
                self.kept.pop(next(iter(self.kept)))
            past = self.year < test_year
            d = measured(self.d, past)
            if fill:  # years with few gauges learn from the satellite, as if there had been as many as today
                empty = past & np.isnan(d["rain"]).all(2).T
                d["rain"] = np.where(empty.T[:, :, None], self.late, d["rain"])
            table = channels(d)
            self.plain = table.shape[2]
            rises = np.stack([np.vstack([d["truth"][h:], np.full((h, len(self.codes)), np.nan, np.float32)]) - d["level"] for h in HOURS], 2)
            known = np.isfinite(rises).all(2) & np.isfinite(d["level"])
            known[:200] = False
            x = torch.from_numpy(np.concatenate([table, self.flow], 2).astype(np.float32)).to(device)
            self.kept[test_year, fill] = d, x, rises, known, torch.from_numpy(np.nan_to_num(rises).astype(np.float32)).to(device)
        return self.kept[test_year, fill]

    def train(self, s: dict, test_year: int, seed: int, steps: int) -> tuple[nn.Module, torch.Tensor, torch.Tensor, dict]:
        d, x, rises, known, y = self.view(test_year, s["fill"])
        x = x if s["physical"] else x[:, :, :self.plain]
        at, river = np.nonzero(known & (self.year < test_year)[:, None])
        chance = 0.08 + np.clip(rises[at, river].max(1), 0, 1) + 0.2 * (np.abs(rises[at, river, 0]) > 0.05)
        drawn = np.random.default_rng(seed).choice(len(at), steps * BATCH, p=chance / chance.sum())
        torch.manual_seed(seed)
        net = Net(x.shape[2], s).to(device)
        windows = torch.arange(-s["length"] + 1, 1, device=device)
        network.SHORT = s["short"]
        learn(net, x, y, windows, *(torch.from_numpy(v[drawn]).to(device) for v in (at, river)), steps, s["speed"], True, s["brakes"])
        return net, x, windows, d

    def say(self, nets: list[tuple], test_year: int, r: int) -> np.ndarray:
        """Level 6 and 12 hours ahead, middle and high side, for each hour of a year, in the units of the file."""
        rows, d = self.year == test_year, nets[0][3]
        out, seen = np.full((rows.sum(), 2, 2), np.nan, np.float32), np.isfinite(d["level"][rows, r])
        if seen.any():
            rise = np.mean([ask(*n, self.year, test_year, r) for n in nets], 0)
            out[seen] = (rise + d["level"][rows, r][seen][:, None, None]) * d["size"][r] + d["middle"][r]
        return (out - self.d["middle"][r]) / self.d["size"][r]

    def exam(self, nets: list[tuple], test_year: int, towns: bool) -> dict:
        """Every river in a year, for each alarm line: floods caught, hours of warning, false alarms."""
        lines, count, silent, rivers, errors = np.zeros((len(LINES), 3)), 0, 0, 0, []
        rows = self.year == test_year
        for r, code in enumerate(self.codes):
            level, truth = self.d["level"][rows, r], self.d["truth"][rows, r]
            if (code in UNSEEN) != towns or np.isfinite(nets[0][3]["level"][rows, r]).sum() < 2000:
                continue
            said = self.say(nets, test_year, r)[:, :, 0]
            top = np.nan_to_num(said, nan=-9).max(1)
            hits, dumb = floods(truth, FLOOD)
            count, silent, rivers = count + len(hits), silent + dumb, rivers + 1
            for i, line in enumerate(LINES):
                hours = leads(top >= line, hits)
                lines[i] += (sum(h >= 3 for h in hours), sum(hours), wrong(truth, top >= line, FLOOD, 0.25)[0])
            then = np.append(truth[HOURS[1]:], np.full(HOURS[1], np.nan))
            big = then - level > 0.3
            errors += list(np.abs(said[big, 1] - then[big]))
        return {"floods": count, "silent": silent, "rivers": rivers, "lines": lines, "error": float(np.nanmean(errors)) if errors else np.nan}


def within(lines: np.ndarray, count: int, rivers: int) -> list[dict]:
    """The best of a recipe inside each limit of false alarms, and nothing when it cannot respect it."""
    out = []
    for limit in LIMITS:
        fits = np.flatnonzero(lines[:, 2] <= limit * rivers)
        i = int(fits[0]) if len(fits) else -1
        caught, hours, false = lines[i] if len(fits) else (0, 0, 0)
        out.append({"line": float(LINES[i]), "caught": int(caught), "hours": hours / count, "false": int(false)})
    return out


def main() -> None:
    lab, results = Lab(), []

    def attempt(change: dict) -> None:
        s, start = BASE | change, time.time()
        if any(BASE | r["change"] == s for r in results):
            return
        try:
            parts = [lab.exam([lab.train(s, y, change.get("seed", 0), QUICK)], y, False) for y in (2023, 2024)]
        except RuntimeError as error:
            print(change, "failed:", str(error)[:100], flush=True)
            return
        count, rivers, lines = (sum(p[k] for p in parts) for k in ("floods", "rivers", "lines"))
        best = within(lines, count, rivers)
        points = float(np.mean([w["hours"] + 6 * w["caught"] / count for w in best]))
        results.append({"points": points, "change": change, "floods": count, "rivers": rivers, "within": best, "error": np.mean([p["error"] for p in parts])})
        told = " | ".join(f"{w['caught']} {w['hours']:4.1f} h {w['false']:3d} false (line {w['line']:.2f})" for w in best)
        print(f"{points:5.2f} of {count}: {told}, error {results[-1]['error']:.3f}, {time.time() - start:.0f} s  {change}", flush=True)
        Path("data/search.json").write_text(json.dumps(results, indent=1))

    if "final" in sys.argv:
        results = json.loads(Path("data/search.json").read_text())
    for change in () if results else TRIES:
        attempt(change)
    same = [r["points"] for r in results if set(r["change"]) <= {"seed"}]
    others = [r for r in results if r["points"] > max(same) and not set(r["change"]) <= {"seed"}]
    better, kinds = [r for r in others if "kind" not in r["change"]], [r for r in others if "kind" in r["change"]]
    joined: dict = {}
    for r in sorted(better, key=lambda r: r["points"]):
        joined |= r["change"]
    if len(better) > 1 and "final" not in sys.argv:
        attempt(joined)
    if kinds and "final" not in sys.argv:
        attempt(joined | max(kinds, key=lambda r: r["points"])["change"])
    print(f"three equal runs: {min(same):.2f} to {max(same):.2f}", flush=True)
    best = sorted((r for r in results[3:]), key=lambda r: -r["points"])[:2]
    # The recipe of before takes the same exam, or there would be no way to know what changed.
    for name, r in (("best1", best[0]), ("best2", best[1]), ("before", results[0])):
        s, out = BASE | r["change"], {"lines": np.array([w["line"] for w in r["within"]])}
        print("full exam", name, r["change"], flush=True)
        for y in range(2021, 2027):
            nets = [lab.train(s, y, seed, FULL) for seed in range(2)]
            told = []
            for towns in (False, True):
                e = lab.exam(nets, y, towns)
                parts = " | ".join("{:.0f}, {:.1f} h, {:.0f} false".format(*e["lines"][int(np.argmin(abs(LINES - w["line"])))] / (1, max(e["floods"], 1), 1)) for w in r["within"])
                told.append(f"{e['floods']} floods in {e['rivers']} {'towns never looked at' if towns else 'rivers'}: {parts}, error {e['error']:.3f}")
            print(f"   {y}: " + "\n         ".join(told), flush=True)
            for code in (*TOWNS, *UNSEEN):
                g = lab.codes.index(code)
                out[f"past|{y}|{code}"] = lab.say(nets, y, g) * lab.d["size"][g] + lab.d["middle"][g]
            np.savez(f"data/net-{name}.npz", **out)
            for seed, n in enumerate(nets):
                torch.save({"settings": s, "size": n[3]["size"], "middle": n[3]["middle"], "weights": n[0].state_dict()}, f"data/net-{name}-{y}-{seed}.pt")


if __name__ == "__main__":
    main()
