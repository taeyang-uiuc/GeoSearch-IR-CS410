"""Generate a PDF report from profile evaluation results.

Usage:
    python -m evaluation.report
    python -m evaluation.report --input evaluation/results/profiles/all_profiles.json
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.backends.backend_pdf import PdfPages

ROOT = Path(__file__).resolve().parents[1]

PROFILE_LABELS = {"lazy": "Lazy", "moderate": "Moderate", "foodie": "Foodie"}
COLORS = {"lazy": "#e07b54", "moderate": "#5b8db8", "foodie": "#6abf69"}


def bar_group(ax, profiles, metric_key, title, ylabel, data):
    names = list(profiles)
    values = [data[p]["summary"][metric_key] for p in names]
    bars = ax.bar(
        [PROFILE_LABELS[p] for p in names],
        values,
        color=[COLORS[p] for p in names],
        width=0.5,
        edgecolor="white",
    )
    for bar, val in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.005,
                f"{val:.4f}", ha="center", va="bottom", fontsize=9)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(ylabel, fontsize=9)
    ax.set_ylim(0, min(1.05, max(values) * 1.25 + 0.05))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def per_topic_lines(ax, profiles, metric_key, title, data, topics):
    for p in profiles:
        vals = [data[p]["per_topic"][qid][metric_key] for qid in topics]
        ax.plot(range(len(topics)), vals, marker="o", markersize=4,
                label=PROFILE_LABELS[p], color=COLORS[p], linewidth=1.5)
    ax.set_xticks(range(len(topics)))
    ax.set_xticklabels(topics, rotation=90, fontsize=6)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(metric_key.upper().replace("_", "@"), fontsize=9)
    ax.set_ylim(-0.05, 1.1)
    ax.legend(fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def latency_table(ax, profiles, data):
    ax.axis("off")
    headers = ["Profile", "Radius (mi)", "BM25 wt", "Spatial wt", "Median ms", "p95 ms"]
    rows = []
    for p in profiles:
        s = data[p]["summary"]
        rows.append([
            PROFILE_LABELS[p],
            str(s["radius_miles"]),
            str(s["bm25_weight"]),
            str(s["spatial_weight"]),
            f"{s['median_ms']:.2f}",
            f"{s['p95_ms']:.2f}",
        ])
    table = ax.table(cellText=rows, colLabels=headers, loc="center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.6)
    for (r, c), cell in table.get_celld().items():
        if r == 0:
            cell.set_facecolor("#333333")
            cell.set_text_props(color="white", fontweight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#f0f0f0")
        cell.set_edgecolor("white")
    ax.set_title("Latency & Profile Parameters", fontsize=11, fontweight="bold", pad=20)


def summary_table(ax, profiles, data):
    ax.axis("off")
    headers = ["Profile", "MAP@10", "NDCG@10"]
    rows = []
    for p in profiles:
        s = data[p]["summary"]
        rows.append([PROFILE_LABELS[p], f"{s['map_at_10']:.4f}", f"{s['ndcg_at_10']:.4f}"])
    table = ax.table(cellText=rows, colLabels=headers, loc="center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1, 2)
    for (r, c), cell in table.get_celld().items():
        if r == 0:
            cell.set_facecolor("#333333")
            cell.set_text_props(color="white", fontweight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#f0f0f0")
        cell.set_edgecolor("white")
    ax.set_title("Aggregate Metrics", fontsize=11, fontweight="bold", pad=20)


def make_report(data, output_path):
    profiles = list(data.keys())
    topics = list(next(iter(data.values()))["per_topic"].keys())

    with PdfPages(output_path) as pdf:
        # ── Page 1: title + overview ──────────────────────────────────────────
        fig = plt.figure(figsize=(11, 8.5))
        fig.patch.set_facecolor("#1a1a2e")
        ax_title = fig.add_axes([0, 0.6, 1, 0.4])
        ax_title.axis("off")
        ax_title.text(0.5, 0.7, "GeoSearch-IR", ha="center", va="center",
                      fontsize=32, fontweight="bold", color="white",
                      transform=ax_title.transAxes)
        ax_title.text(0.5, 0.45, "User Profile Evaluation Report",
                      ha="center", va="center", fontsize=18, color="#aaaacc",
                      transform=ax_title.transAxes)
        ax_title.text(0.5, 0.2,
                      "Comparing Lazy · Moderate · Foodie retrieval profiles\n"
                      "across 25 geo-keyword topics spanning 5 cities",
                      ha="center", va="center", fontsize=12, color="#888899",
                      transform=ax_title.transAxes)

        profile_info = [
            ("Lazy",     "10 mi radius", "BM25 0.25 · Spatial 0.75", COLORS["lazy"]),
            ("Moderate", "20 mi radius", "BM25 0.50 · Spatial 0.50", COLORS["moderate"]),
            ("Foodie",   "25 mi radius", "BM25 0.75 · Spatial 0.25", COLORS["foodie"]),
        ]
        for i, (label, radius, weights, color) in enumerate(profile_info):
            x = 0.18 + i * 0.32
            box = fig.add_axes([x - 0.12, 0.08, 0.24, 0.42])
            box.set_facecolor(color)
            box.axis("off")
            box.text(0.5, 0.75, label, ha="center", va="center",
                     fontsize=16, fontweight="bold", color="white",
                     transform=box.transAxes)
            box.text(0.5, 0.5, radius, ha="center", va="center",
                     fontsize=11, color="white", transform=box.transAxes)
            box.text(0.5, 0.28, weights, ha="center", va="center",
                     fontsize=9, color="white", alpha=0.9, transform=box.transAxes)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # ── Page 2: aggregate bar charts + summary table ──────────────────────
        fig = plt.figure(figsize=(11, 8.5))
        fig.suptitle("Aggregate Retrieval Metrics by Profile", fontsize=14,
                     fontweight="bold", y=0.97)
        gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.45, wspace=0.35)

        bar_group(fig.add_subplot(gs[0, 0]), profiles, "map_at_10",
                  "MAP@10", "MAP@10", data)
        bar_group(fig.add_subplot(gs[0, 1]), profiles, "ndcg_at_10",
                  "NDCG@10", "NDCG@10", data)
        summary_table(fig.add_subplot(gs[1, 0]), profiles, data)
        latency_table(fig.add_subplot(gs[1, 1]), profiles, data)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # ── Page 3: per-topic MAP@10 line chart ───────────────────────────────
        fig, ax = plt.subplots(figsize=(11, 5.5))
        fig.suptitle("Per-Topic AP@10 by Profile", fontsize=13, fontweight="bold")
        per_topic_lines(ax, profiles, "ap_at_10", "", data, topics)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # ── Page 4: per-topic NDCG@10 line chart ─────────────────────────────
        fig, ax = plt.subplots(figsize=(11, 5.5))
        fig.suptitle("Per-Topic NDCG@10 by Profile", fontsize=13, fontweight="bold")
        per_topic_lines(ax, profiles, "ndcg_at_10", "", data, topics)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # ── Page 5: per-topic numeric table ──────────────────────────────────
        fig = plt.figure(figsize=(11, 8.5))
        fig.suptitle("Per-Topic Scores (AP@10 / NDCG@10)", fontsize=13,
                     fontweight="bold", y=0.97)
        ax = fig.add_axes([0.02, 0.02, 0.96, 0.92])
        ax.axis("off")
        headers = ["Topic"] + [
            f"{PROFILE_LABELS[p]}\nMAP@10" for p in profiles
        ] + [
            f"{PROFILE_LABELS[p]}\nNDCG@10" for p in profiles
        ]
        rows = []
        for qid in topics:
            row = [qid]
            for p in profiles:
                row.append(f"{data[p]['per_topic'][qid]['ap_at_10']:.3f}")
            for p in profiles:
                row.append(f"{data[p]['per_topic'][qid]['ndcg_at_10']:.3f}")
            rows.append(row)
        table = ax.table(cellText=rows, colLabels=headers, loc="center", cellLoc="center")
        table.auto_set_font_size(False)
        table.set_fontsize(7.5)
        table.scale(1, 1.35)
        for (r, c), cell in table.get_celld().items():
            if r == 0:
                cell.set_facecolor("#333333")
                cell.set_text_props(color="white", fontweight="bold")
            elif r % 2 == 0:
                cell.set_facecolor("#f5f5f5")
            cell.set_edgecolor("white")
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

    print(f"Report saved to {output_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=ROOT / "evaluation/results/profiles/all_profiles.json")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "output/pdf/GeoSearch-IR_Profile_Report.pdf")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.input.read_text())
    make_report(data, args.output)


if __name__ == "__main__":
    main()
