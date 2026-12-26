"""Draws the evaluation from the tables in reports/metrics. Run: uv run --group report python -m research.figures"""
from pathlib import Path

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

matplotlib.use("Agg")
IN, OUT = Path("reports/metrics"), Path("reports/figures")
GROUND, INK, SOFT, FAINT, RULE = "#0F1012", "#E9E9EC", "#A6A8AF", "#74767D", "#26282D"
OURS, THEIRS, FLOOD = "#F0A93B", "#5B9BE6", "#E5484D"
TOWNS = ("Muçum", "Encantado", "Estrela", "São Sebastião do Caí", "Montenegro")
SHORT = {"São Sebastião do Caí": "S. Sebastião do Caí"}
EXAM = "Each year is forecast only with what was learned before it. Independent study: it does not replace Defesa Civil."


def style() -> None:
    for file in Path.home().glob(".local/share/fonts/Inter/Inter-*.ttf"):
        font_manager.fontManager.addfont(file)
    plt.rcParams.update({
        "font.family": ["Inter", "DejaVu Sans"], "font.size": 11, "figure.facecolor": GROUND, "axes.facecolor": GROUND, "savefig.facecolor": GROUND,
        "text.color": INK, "axes.labelcolor": SOFT, "xtick.color": SOFT, "ytick.color": SOFT, "axes.edgecolor": RULE, "axes.grid": True, "grid.color": RULE,
        "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "xtick.major.size": 0, "ytick.major.size": 0, "legend.frameon": False,
    })


def page(width: float, height: float, title: str, under: str, foot: str = EXAM) -> Figure:
    figure = plt.figure(figsize=(width, height))
    figure.text(0.6 / width, 1 - 0.62 / height, title, fontsize=19, fontweight="semibold", va="center")
    figure.text(0.6 / width, 1 - 1.02 / height, under, fontsize=11.5, color=SOFT, va="center")
    figure.text(0.6 / width, 0.4 / height, foot, fontsize=9, color=FAINT, va="center", linespacing=1.5)
    return figure


def box(figure: Figure, left: float, bottom: float, right: float, top: float, **kind) -> Axes:
    """Axes placed in inches from the edges of the page."""
    width, height = figure.get_size_inches()
    return figure.add_axes((left / width, bottom / height, (width - left - right) / width, (height - bottom - top) / height), **kind)


def key(figure: Figure, marks: list, top: float = 1.42) -> None:
    width, height = figure.get_size_inches()
    figure.legend(handles=marks, loc="center left", bbox_to_anchor=(0.45 / width, 1 - top / height), ncol=len(marks), fontsize=10.5, labelcolor=INK, handletextpad=0.6, columnspacing=1.8)


def save(figure: Figure, name: str) -> None:
    figure.savefig(OUT / f"{name}.png", dpi=200)
    plt.close(figure)
    print(name)


def beside_official() -> None:
    table = pl.read_csv(IN / "official-error.csv")
    whole = table.row(0, named=True)
    figure = page(12.5, 6.9, f"Same hour, same river: {whole['ours_mean_cm']:.0f} cm of error against {whole['official_mean_cm']:.0f} cm in the official bulletins",
                  f"Mean error of {whole['forecasts']} forecasts published by the Brazilian Geological Survey (SGB) since 2022, 4 to 10 hours ahead, and of ours at the same hour",
                  "The survey forecasts live, with gauges failing; ours is an exam done afterwards on the readings as they are kept.\n" + EXAM)
    key(figure, [Patch(color=OURS, label="this project"), Patch(color=THEIRS, label="official bulletin")])
    for i, (which, title) in enumerate((("every forecast", "Every forecast"), ("river rising", "When the river was rising"))):
        axes = box(figure, 2.35 + i * 5.05, 1.1, 5.5 - i * 5.05, 2.05)
        axes.set_xlim(0, 88)
        axes.set_ylim(5.62, -0.62)
        axes.set_title(title, loc="left", fontsize=12, color=INK, fontweight="medium", pad=10)
        for row, town in enumerate(("all", *TOWNS)):
            line = table.filter((pl.col("where") == town) & (pl.col("which") == which)).row(0, named=True)
            for shift, name, color in ((-0.2, "ours", OURS), (0.2, "official", THEIRS)):
                value = line[f"{name}_mean_cm"]
                axes.barh(row + shift, value, 0.36, color=color, zorder=3)
                axes.text(value + 1.5, row + shift, f"{value:.0f}", va="center", fontsize=10, color=INK)
        axes.set_yticks(range(6), ["All five towns", *(SHORT.get(t, t) for t in TOWNS)] if not i else [""] * 6, fontsize=11, color=INK)
        axes.grid(axis="y", visible=False)
        axes.set_xticks((0, 20, 40, 60, 80), ("0", "20", "40", "60", "80 cm"))
    save(figure, "01-beside-the-official-forecast")


def first_warning() -> None:
    table = pl.read_csv(IN / "official-first-warning.csv", try_parse_dates=True).filter(pl.col("bulletins") > 0)
    limit = 24
    ours, theirs = table["alarm_hours"].median(), table["official_hours"].median()
    figure = page(14, 7.2, f"The flood is announced {ours:.0f} hours before, against {theirs:.0f} hours",
                  f"Hours between the first warning that the flood level would be passed and the flood itself, for the {len(table)} floods since 2022 with a bulletin in the archive",
                  "Bulletins count from the hour of their readings; they come out about an hour and a half later. The survey only publishes when the river is already high.\n" + EXAM)
    key(figure, [Line2D([], [], marker="o", ls="", ms=8, color=OURS, label="this project, alarm"), Line2D([], [], marker="o", ls="", ms=8, color=THEIRS, label="official bulletin"),
                 Line2D([], [], marker="o", ls="", ms=8, mfc=GROUND, mec=SOFT, label="on the zero line: no warning before the flood")])
    axes, at = box(figure, 1.0, 1.3, 0.6, 2.05), 0
    for town in TOWNS:
        part = table.filter(pl.col("town") == town).sort("flood")
        axes.text(at + (len(part) - 1) / 2, limit + 1.3, town, ha="center", fontsize=11.5, fontweight="medium")
        for row in part.iter_rows(named=True):
            mine, his = min(limit, row["alarm_hours"]), min(limit, row["official_hours"])
            axes.plot([at, at], [mine, his], color="#4A4D55", lw=2, zorder=2, solid_capstyle="round")
            for value, color in ((his, THEIRS), (mine, OURS)):
                axes.plot(at, value, "o", ms=8, color=color if value else GROUND, mec=color if not value else GROUND, mew=1.6, zorder=4 if color == OURS else 3)
            axes.text(at, -1.7, f"{row['flood']:%b %y}", ha="center", va="top", fontsize=8.5, color=FAINT, rotation=90)
            at += 1
        at += 1.2
    axes.set_xlim(-0.9, at - 1.3)
    axes.set_ylim(-0.8, limit + 0.6)
    axes.set_yticks(range(0, limit + 1, 6), ["0", "6", "12", "18", "24 h +"])
    axes.set_xticks([])
    axes.grid(axis="x", visible=False)
    axes.spines["bottom"].set_visible(False)
    save(figure, "02-first-warning")


def spread() -> None:
    pairs = pl.read_csv(IN / "official-pairs.csv", try_parse_dates=True)
    figure = page(12.5, 6.9, "The large misses are the ones that shrink", "Error of each forecast against how much the river really rose or fell until then", "Same towns, same hours of the readings, same hours ahead. " + EXAM)
    for i, (column, title, color) in enumerate((("ours", "This project", OURS), ("forecast", "Official bulletin", THEIRS))):
        axes = box(figure, 1.6 + i * 5.45, 1.35, 5.85 - i * 5.45, 1.75)
        miss, move = (pairs[column] - pairs["came"]).to_numpy(), (pairs["came"] - pairs["reading"]).to_numpy()
        axes.axhspan(-100, 100, color="#17191D", zorder=0)
        axes.plot(move, miss, "o", ms=5, color=color, alpha=0.55, mec="none", zorder=3)
        axes.axhline(0, color=SOFT, lw=1, zorder=2)
        axes.set(xlim=(-450, 900), ylim=(-360, 360))
        axes.set_yticks((-300, -200, -100, 0, 100, 200, 300), ("3 m too low", "2 m", "1 m", "0", "1 m", "2 m", "3 m too high") if not i else [""] * 7)
        axes.set_xticks((-400, -200, 0, 200, 400, 600, 800), ("−4 m", "−2 m", "0", "+2 m", "+4 m", "+6 m", "+8 m"))
        axes.set_xlabel("change of the river until the hour forecast", labelpad=8)
        axes.set_title(title, loc="left", fontsize=12, color=INK, fontweight="medium", pad=10)
        axes.text(-435, 322, f"{int((np.abs(miss) > 100).sum())} of {len(miss)} missed by more than 1 m", ha="left", fontsize=10.5, color=INK)
    save(figure, "03-size-of-the-misses")


def hydrographs() -> None:
    table, pairs = pl.read_csv(IN / "hydrographs.csv", try_parse_dates=True), pl.read_csv(IN / "official-pairs.csv", try_parse_dates=True)
    figure = page(14, 10.2, "Six floods as they were forecast 12 hours before", "What came, and what had been said twelve hours earlier. The band goes from the middle to the high side of the forecast",
                  "A gap in the white line is a gauge that stopped, often taken by the water. " + EXAM)
    key(figure, [Line2D([], [], color=INK, lw=2.4, label="the river"), Line2D([], [], color=OURS, lw=2, label="this project, 12 h before"), Patch(color=OURS, alpha=0.28, label="up to the high side"),
                 Line2D([], [], marker="o", ls="", ms=6.5, color=THEIRS, label="official bulletin, 4 to 10 h before"), Line2D([], [], color=FLOOD, lw=1.4, ls=(0, (4, 3)), label="flood level")])
    names = {"2022-05": "missed: the gauge was new", "2023-09": "", "2023-11": "", "2024-05": "", "2025-06": "", "2026-07": ""}
    for i, name in enumerate(names):
        part = table.filter(pl.col("flood") == name)
        town, line = part["town"][0], part["flood_level_cm"][0] / 100
        across, down = i % 3, i // 3
        axes = box(figure, 1.1 + across * 4.4, 1.05 + (1 - down) * 3.95, 14 - 1.1 - across * 4.4 - 3.75, 10.2 - 1.05 - (1 - down) * 3.95 - 3.1)
        when = part["at"].to_list()
        axes.fill_between(when, part["middle_12h_before_cm"] / 100, part["high_12h_before_cm"] / 100, color=OURS, alpha=0.28, lw=0, zorder=2)
        axes.plot(when, part["middle_12h_before_cm"] / 100, color=OURS, lw=2, zorder=3)
        axes.plot(when, part["came_cm"] / 100, color=INK, lw=2.4, zorder=4)
        axes.axhline(line, color=FLOOD, lw=1.4, ls=(0, (4, 3)), zorder=2)
        said = pairs.filter(pl.col("town") == town).with_columns(then=pl.col("at") + pl.duration(hours=pl.col("ahead"))).filter(pl.col("then").is_between(when[0], when[-1]))
        axes.plot(said["then"].to_list(), said["forecast"] / 100, "o", ms=6.5, color=THEIRS, mec=GROUND, mew=1.2, zorder=5)
        axes.set_title(f"{SHORT.get(town, town)}, {when[len(when) // 2]:%B %Y}", loc="left", fontsize=12, color=INK, fontweight="medium", pad=9)
        if names[name]:
            axes.text(0.985, 0.04, names[name], transform=axes.transAxes, ha="right", fontsize=10, color=SOFT)
        axes.set_xlim(when[0], when[-1])
        axes.yaxis.set_major_locator(MaxNLocator(6, integer=True, steps=(1, 2, 5, 10)))
        axes.yaxis.set_major_formatter(lambda value, _: f"{value:.0f} m")
        axes.xaxis.set_major_locator(mdates.DayLocator())
        axes.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        axes.margins(y=0.1)
    save(figure, "04-six-floods")


def levels() -> None:
    each, towns = pl.read_csv(IN / "floods.csv", try_parse_dates=True), pl.read_csv(IN / "towns.csv").filter(pl.col("town") == "all")
    figure = page(12.5, 6.3, "Three levels: the earlier the warning, the more often it is for nothing", f"Hours of warning before each of the {len(each)} floods in five towns, 2021 to 2026; each dot is a flood")
    axes, dice = box(figure, 2.0, 1.0, 4.1, 1.75), np.random.default_rng(3)
    axes.set_xlim(-1.5, 49)
    axes.set_ylim(2.55, -0.55)
    for row, (name, title, color) in enumerate((("observation", "Observation", "#8B6A33"), ("attention", "Attention", "#C48A38"), ("alarm", "Alarm", OURS))):
        lead, line = each[f"{name}_hours"].to_numpy(), towns.filter(pl.col("level") == name).row(0, named=True)
        axes.plot(lead + dice.uniform(-0.25, 0.25, len(lead)), row + dice.uniform(-0.24, 0.24, len(lead)), "o", ms=7, color=color, alpha=0.8, mec=GROUND, mew=0.8, zorder=3)
        axes.plot([line["median_hours"]] * 2, [row - 0.36, row + 0.36], color=INK, lw=2.4, zorder=4, solid_capstyle="round")
        axes.text(line["median_hours"], row - 0.4, f"half with {line['median_hours']:.0f} h or more", ha="left", va="bottom", fontsize=10, color=INK)
        for at, value in ((52.5, f"{line['warned_3h_or_more']} of {line['floods']}"), (65.5, f"{line['false_per_year']:.1f}")):
            axes.text(at, row, value, fontsize=17, fontweight="semibold", va="center", clip_on=False)
    for at, text in ((52.5, "floods warned\n3 h or more before"), (65.5, "false warnings,\nper town per year")):
        axes.text(at, -0.62, text, fontsize=10, color=SOFT, va="bottom", clip_on=False, linespacing=1.35)
    axes.set_yticks((0, 1, 2), ("Observation", "Attention", "Alarm"), fontsize=12.5, color=INK)
    axes.set_xticks(range(0, 49, 12), ("0", "12", "24", "36", "48 h before"))
    axes.grid(axis="y", visible=False)
    save(figure, "05-three-levels")


def ahead() -> None:
    table = pl.read_csv(IN / "error.csv")
    figure = page(14, 5.6, "Three quarters of the error is removed, even 12 hours ahead", "Mean error while the river rises a metre or more towards the flood level, against saying that it stays where it is")
    key(figure, [Line2D([], [], color=OURS, lw=2.4, marker="o", ms=7, label="this project"), Line2D([], [], color=FAINT, lw=2, marker="o", ms=6, label="if the river stayed where it is")])
    for i, town in enumerate(TOWNS):
        part = table.filter(pl.col("town") == town)
        axes = box(figure, 0.95 + i * 2.6, 1.05, 14 - 0.95 - i * 2.6 - 2.2, 2.15)
        for column, color, width in (("if_the_river_stayed_cm", FAINT, 2), ("mean_error_cm", OURS, 2.4)):
            axes.plot(part["ahead"], part[column], color=color, lw=width, marker="o", ms=7, mec=GROUND, mew=1.4, zorder=3)
            axes.text(12, part[column][-1] + 17, f"{part[column][-1] / 100:.1f} m", ha="center", fontsize=10.5, color=INK)
        axes.set(xlim=(3, 13.6), ylim=(0, 600))
        axes.set_xticks((4, 6, 10, 12), ("4", "6", "10", "12 h"))
        axes.set_yticks(range(0, 601, 100), [f"{v} m" if v else "0" for v in range(7)] if not i else [""] * 7)
        axes.set_title(SHORT.get(town, town), loc="left", fontsize=12, color=INK, fontweight="medium", pad=9)
    save(figure, "06-hours-ahead")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    style()
    for draw in (beside_official, first_warning, spread, hydrographs, levels, ahead):
        draw()


if __name__ == "__main__":
    main()
