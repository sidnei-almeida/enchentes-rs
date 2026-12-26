"""Neural networks that learn floods from every river of the Guaíba basin at once.

Reads data/network.npz and writes data/net-<kind>.npz with the forecast for the five towns.
Needs PyTorch with a graphics card; the rest of the project does not.
Run: python research/network.py <lstm|transformer>[-physical][-steep] [other|past:year ...]
With "-physical" the network also receives what the physical model says, pays more for
saying too little, and is then trained a little more on each town alone ("tuned").
With "-steep" that last training is on the rivers that rise fastest, not on one town, and the
network is held back from memorising: gauges go silent at random and readings carry noise.
"""
import copy
import sys
import time

import numpy as np
import torch
from torch import nn

TOWNS = ("86510000", "86720000", "86879300", "87170000", "87270000")
# Official flood level too, but no choice was made looking at them.
UNSEEN = ("86472600", "86780000", "86881000", "86895000", "86950000", "87160000", "87230000")
HOURS = (6, 12)
STEPS, BATCH, LENGTH, SEEDS = 2500, 1024, 96, 2
TUNING = 250  # steps on one town alone
SHORT = 2.0  # how much worse it is to say too little than too much
device = "xpu" if torch.xpu.is_available() else "cuda" if torch.cuda.is_available() else "cpu"


class Memory(nn.Module):
    """LSTM: carries a state through the hours, as soil and river do."""

    def __init__(self, channels: int, width: int = 128) -> None:
        super().__init__()
        self.enter = nn.Linear(channels, width)
        self.body = nn.LSTM(width, width, batch_first=True)
        self.leave = nn.Sequential(nn.Dropout(0.2), nn.Linear(width + channels, 64), nn.GELU(), nn.Linear(64, 4))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        state, _ = self.body(torch.tanh(self.enter(x)))
        return self.leave(torch.cat([state[:, -1], x[:, -1]], 1)).view(-1, 2, 2)


class Attention(nn.Module):
    """Transformer: compares the present hour with each of the hours before it."""

    def __init__(self, channels: int, width: int = 96) -> None:
        super().__init__()
        self.enter = nn.Linear(channels, width)
        self.place = nn.Parameter(torch.randn(LENGTH, width) * 0.02)
        layer = nn.TransformerEncoderLayer(width, 4, 256, 0.1, "gelu", batch_first=True, norm_first=True)
        self.body = nn.TransformerEncoder(layer, 3, enable_nested_tensor=False)
        self.leave = nn.Sequential(nn.LayerNorm(width + channels), nn.Linear(width + channels, 64), nn.GELU(), nn.Linear(64, 4))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        state = self.body(self.enter(x) + self.place)
        return self.leave(torch.cat([state[:, -1], x[:, -1]], 1)).view(-1, 2, 2)


def measured(d: dict[str, np.ndarray], past: np.ndarray, enough: int = 4000) -> dict[str, np.ndarray]:
    """The same data with each river measured only by the hours that may be known; a river without them stays out."""
    middle, size = np.full(len(d["codes"]), np.nan, np.float32), np.ones(len(d["codes"]), np.float32)
    for r in range(len(middle)):
        seen = d["truth"][past, r]
        seen = seen[np.isfinite(seen)]
        if len(seen) >= enough:
            middle[r] = np.median(seen)
            size[r] = max(np.quantile(seen, 0.99) - middle[r], 40 / d["size"][r])
    return d | {"level": (d["level"] - middle) / size, "truth": (d["truth"] - middle) / size,
                "size": np.where(np.isfinite(middle), d["size"] * size, np.float32(np.exp(6))), "middle": d["middle"] + np.nan_to_num(middle) * d["size"]}


def channels(d: dict[str, np.ndarray]) -> np.ndarray:
    """What each river shows at each hour (hours, gauges, channels)."""
    level, rain, coming = d["level"], d["rain"], d["coming"]
    count, gauges = level.shape

    def back(x: np.ndarray, n: int) -> np.ndarray:
        return np.vstack([np.full((n, x.shape[1]), np.nan, np.float32), x[:-n]])

    seen = np.isfinite(level)
    parts = [np.nan_to_num(level), seen, np.nan_to_num(level - back(level, 1)), np.nan_to_num(level - back(level, 3))]
    for k in range(3):
        which = d["up"][:, k]
        above = np.where(which >= 0, level[:, which], np.nan)
        parts += [np.nan_to_num(above), np.isfinite(above), np.nan_to_num(above - back(above, 3))]
    for band in range(4):
        parts.append(np.nan_to_num(rain[:, :, band]) / 10)
    share = d["area"] / d["area"].sum(1, keepdims=True)
    whole = np.nansum(np.nan_to_num(rain) * share, 2)
    parts.append(np.isfinite(rain).any(2))
    wet = np.zeros_like(whole)
    for hour in range(1, count):
        wet[hour] = wet[hour - 1] * 0.95 ** (1 / 24) + whole[hour]
    total = np.vstack([np.zeros((1, gauges)), np.cumsum(whole, 0)])
    parts.append(wet / 150)
    for n in (12, 24, 48):
        parts.append((total[1:] - total[np.maximum(np.arange(1, count + 1) - n, 0)]) / 60)
    # A total of zero means little when the gauges were silent.
    told = np.vstack([np.zeros((1, gauges)), np.cumsum(np.isfinite(rain).any(2), 0)])
    parts.append((told[1:] - told[np.maximum(np.arange(1, count + 1) - 24, 0)]) / 24)
    fall = np.vstack([np.zeros((1, gauges)), np.cumsum(coming, 0)])
    for n in (6, 12, 24):
        parts.append((fall[np.minimum(np.arange(1, count + 1) + n, count)] - fall[1:]) / 40)
    day = (d["at"] - d["at"].astype("datetime64[Y]")).astype(float) / 24 * 2 * np.pi / 365.25
    parts += [np.repeat(f(day)[:, None], gauges, 1) for f in (np.sin, np.cos)]
    parts += [np.repeat(s[None], count, 0) for s in (*share.T, np.log(d["area"].sum(1)) / 5 - 1.5, np.log(d["size"]) - 6)]
    return np.stack([p.astype(np.float32) for p in parts], 2)


def learn(net: nn.Module, x: torch.Tensor, y: torch.Tensor, windows: torch.Tensor, hours: torch.Tensor, rivers: torch.Tensor,
          steps: int, speed: float, uneven: bool, brakes: bool = False) -> None:
    """Trains on hours already drawn, in the order they come."""
    best = torch.optim.AdamW(net.parameters(), speed / 2, weight_decay=0.1 if brakes else 0.02)
    plan = torch.optim.lr_scheduler.OneCycleLR(best, speed, steps)
    net.train()
    for step in range(steps):
        h, r = hours[step * BATCH:(step + 1) * BATCH], rivers[step * BATCH:(step + 1) * BATCH]
        seen, true = x[h[:, None] + windows, r[:, None]], y[h, r]
        if brakes:
            seen = seen + 0.02 * torch.randn_like(seen)
            for k in range(3):  # each gauge upstream goes silent in one case of six
                seen[:, :, 4 + 3 * k:7 + 3 * k] *= (torch.rand(len(h), 1, 1, device=device) > 1 / 6)
            seen[:, :, 13:23] *= (torch.rand(len(h), 1, 1, device=device) > 0.05)  # and the rain gauges in one of twenty
        said = net(seen)
        weight = 1 + 4 * true.clamp(0, 1.5)
        if uneven:
            weight = weight * torch.where(true > said[:, :, 0].detach(), SHORT, 1.0)
        miss = true - said[:, :, 1]
        loss = (weight * nn.functional.smooth_l1_loss(said[:, :, 0], true, beta=0.05, reduction="none")).mean() + torch.maximum(0.8 * miss, -0.2 * miss).mean()
        best.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        best.step()
        plan.step()


@torch.no_grad()
def ask(net: nn.Module, x: torch.Tensor, windows: torch.Tensor, d: dict[str, np.ndarray], year: np.ndarray, test_year: int, r: int) -> np.ndarray:
    """What the network says for one river at every hour of a year."""
    net.eval()
    when = torch.from_numpy(np.flatnonzero((year == test_year) & np.isfinite(d["level"][:, r]))).to(device)
    return torch.cat([net(x[h[:, None] + windows, r]) for h in when.split(4096)]).cpu().numpy()


def main() -> None:
    kind = sys.argv[1]
    physical, steep = "-physical" in kind, "-steep" in kind
    with np.load("data/network.npz") as saved:
        d = dict(saved)
    table = channels(d)
    if physical:
        with np.load("data/network-physical.npz") as saved:
            flow = np.sqrt(np.maximum(saved["flow"], 0))  # closer to the shape of a level
        table = np.concatenate([table, flow, flow[:, :, 1:] - flow[:, :, :1]], 2)
    x = torch.from_numpy(table).to(device)
    count, gauges, wide = x.shape
    year = d["at"].astype("datetime64[Y]").astype(int) + 1970
    rises = np.stack([np.vstack([d["truth"][h:], np.full((h, gauges), np.nan, np.float32)]) - d["level"] for h in HOURS], 2)
    known = np.isfinite(rises).all(2) & np.isfinite(d["level"])
    known[:LENGTH] = False
    y = torch.from_numpy(np.nan_to_num(rises)).to(device)
    windows = torch.arange(-LENGTH + 1, 1, device=device)
    codes = [str(c) for c in d["codes"]]
    towns = TOWNS + tuple(c for c in UNSEEN if c in codes) if steep else TOWNS
    out = {}
    print(f"{device}, {gauges} rivers, {wide} channels, {known.sum()} hours to learn from", flush=True)
    for fold in sys.argv[2:] or [f"past:{y}" for y in range(2021, 2027)]:
        mode, test_year = fold.split(":")
        test_year = int(test_year)
        start = time.time()
        use = known & ((year < test_year) if mode == "past" else (year != test_year))[:, None]
        at, river = np.nonzero(use)
        # Most hours are quiet; rises are drawn far more often.
        chance = 0.08 + np.clip(rises[at, river].max(1), 0, 1) + 0.2 * (np.abs(rises[at, river, 0]) > 0.05)
        chance /= chance.sum()
        totals, tuned = {code: 0 for code in towns}, {code: 0 for code in towns}
        for seed in range(SEEDS):
            torch.manual_seed(seed)
            drawn = np.random.default_rng(seed).choice(len(at), STEPS * BATCH, p=chance)
            hours, rivers = (torch.from_numpy(v[drawn]).to(device) for v in (at, river))
            net = {"lstm": Memory, "transformer": Attention}[kind.split("-")[0]](wide).to(device)
            learn(net, x, y, windows, hours, rivers, STEPS, 2e-3 if "lstm" in kind else 8e-4, physical or steep, steep)
            for code in towns:
                totals[code] = totals[code] + ask(net, x, windows, d, year, test_year, codes.index(code)) / SEEDS
            if steep:
                # How far each river rises in six hours in its fastest moments, against its own size.
                fast = np.array([np.quantile(rises[at[river == g], g, 0], 0.999) if (river == g).sum() > 8000 else 0 for g in range(gauges)])
                group = np.union1d(np.argsort(-fast)[:gauges // 3], codes.index(TOWNS[0]))  # Muçum is the one this is for
                mine = np.flatnonzero(np.isin(river, group))
                drawn = np.random.default_rng(seed).choice(mine, 2 * TUNING * BATCH, p=chance[mine] / chance[mine].sum())
                own = copy.deepcopy(net)
                learn(own, x, y, windows, *(torch.from_numpy(v[drawn]).to(device) for v in (at, river)), 2 * TUNING, 3e-4, True, True)
                for code in towns:
                    tuned[code] = tuned[code] + ask(own, x, windows, d, year, test_year, codes.index(code)) / SEEDS
                if seed == 0:
                    print("fast rivers:", *[codes[g] for g in group], flush=True)
                    big = np.isfinite(rises[:, :, 1]) & (rises[:, :, 1] > 0.3) & known
                    for name, one in (("all rivers", net), ("fast rivers", own)):
                        errors = []
                        for years in (year < test_year, year == test_year):
                            hh, rr = np.nonzero(big & years[:, None])
                            pick = np.random.default_rng(1).permutation(len(hh))[:6000]
                            hh, rr = torch.from_numpy(hh[pick]).to(device), torch.from_numpy(rr[pick]).to(device)
                            with torch.no_grad():
                                one.eval()
                                errors.append((one(x[hh[:, None] + windows, rr[:, None]])[:, 1, 0] - y[hh, rr, 1]).abs().mean().item())
                        print(f"   {name}: error on rises, years learned {errors[0]:.3f}, year ahead {errors[1]:.3f}", flush=True)
            elif physical:
                for code in towns:
                    r = codes.index(code)
                    mine = np.flatnonzero(river == r)
                    if len(mine) < 8000:  # a new gauge has little to add to what the others taught
                        tuned[code] = tuned[code] + ask(net, x, windows, d, year, test_year, r) / SEEDS
                        continue
                    drawn = np.random.default_rng(seed).choice(mine, TUNING * BATCH, p=chance[mine] / chance[mine].sum())
                    own = copy.deepcopy(net)
                    learn(own, x, y, windows, *(torch.from_numpy(v[drawn]).to(device) for v in (at, river)), TUNING, 2e-4, physical)
                    tuned[code] = tuned[code] + ask(own, x, windows, d, year, test_year, r) / SEEDS
        for end, said in (("", totals), ("|tuned", tuned)) if physical or steep else (("", totals),):
            for code in towns:
                r = codes.index(code)
                full = np.full((count, 2, 2), np.nan, np.float32)
                full[(year == test_year) & np.isfinite(d["level"][:, r])] = said[code]
                now = d["level"][:, r, None, None]
                out[f"{mode}|{test_year}|{code}{end}"] = ((full + now) * d["size"][r] + d["middle"][r])[year == test_year]
        print(f"{fold} {time.time() - start:.0f} s", flush=True)
        np.savez(f"data/net-{kind}.npz", **out)


if __name__ == "__main__":
    main()
