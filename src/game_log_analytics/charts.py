"""Vẽ 4 biểu đồ chính (200 DPI) đọc trực tiếp từ metrics_summary.json."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

NAVY = "#1E3A5F"
SLATE_BLUE = "#4B7BEC"
TEAL = "#0F766E"
AMBER = "#D97706"
CRIMSON = "#B91C1C"
GRAY_MUTED = "#64748B"
GRID_COLOR = "#E2E8F0"


def _fmt_vi(val: float, decimals: int = 2) -> str:
    s = f"{val:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _setup_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "xtick.labelsize": 9.2,
            "ytick.labelsize": 9.2,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def _despine(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_retention_curve(summary: dict[str, Any], out_path: Path) -> None:
    """Hình 1: Đường cong Classic Retention (D1-D35) kèm mốc Rolling Retention."""
    _setup_style()
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.0, 4.8), gridspec_kw={"width_ratios": [1.55, 1.0], "wspace": 0.24}
    )
    fig.subplots_adjust(top=0.80)

    curve = [row for row in summary["retention"]["curve_d0_to_d35"] if row["day_n"] >= 1]
    days = [r["day_n"] for r in curve]
    vals = [r["classic_retention_pct"] for r in curve]

    ax1.plot(days, vals, color=NAVY, linewidth=2.4, marker="o", markersize=3.8, zorder=3)
    ax1.fill_between(days, 0, vals, color=NAVY, alpha=0.08, zorder=2)
    ax1.set_xlim(0.5, 35.5)
    ax1.set_ylim(0, 8.2)
    ax1.set_xticks([1, 3, 6, 7, 14, 21, 28, 35])
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{_fmt_vi(v, 0)}%"))
    ax1.set_xlabel("Số ngày sau khi đăng ký (Day N)")
    ax1.set_ylabel("Classic Retention (%)")
    ax1.set_title("Classic Retention theo từng ngày (D1 - D35)", pad=10)
    ax1.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    _despine(ax1)

    d1 = summary["retention"]["classic_milestones"]["d1"]["classic_retention_pct"]
    d6 = summary["retention"]["classic_milestones"]["d6"]["classic_retention_pct"]
    d7 = summary["retention"]["classic_milestones"]["d7"]["classic_retention_pct"]
    d30 = summary["retention"]["classic_milestones"]["d30"]["classic_retention_pct"]

    ax1.annotate(
        f"D1: {_fmt_vi(d1, 2)}%",
        xy=(1, d1),
        xytext=(3.2, 1.2),
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 1.3},
        fontsize=9,
        fontweight="bold",
        color=CRIMSON,
    )
    ax1.annotate(
        f"Đỉnh D6: {_fmt_vi(d6, 2)}%\n(D7: {_fmt_vi(d7, 2)}%)",
        xy=(6, d6),
        xytext=(10.5, 7.0),
        arrowprops={"arrowstyle": "->", "color": TEAL, "lw": 1.3},
        fontsize=9,
        fontweight="bold",
        color=TEAL,
    )
    ax1.annotate(
        f"D30: {_fmt_vi(d30, 2)}%",
        xy=(30, d30),
        xytext=(27.5, 4.3),
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 1.2},
        fontsize=9,
        fontweight="bold",
        color=NAVY,
    )

    # Panel 2: Classic vs Rolling tại các mốc chính
    milestones = ["d1", "d3", "d7", "d14", "d30"]
    labels = ["D1", "D3", "D7", "D14", "D30"]
    cls_vals = [summary["retention"]["classic_milestones"][m]["classic_retention_pct"] for m in milestones]
    rol_vals = [summary["retention"]["rolling_milestones"][m]["rolling_retention_pct"] for m in milestones]

    x = np.arange(len(labels))
    w = 0.36
    b1 = ax2.bar(x - w / 2, cls_vals, width=w, color=NAVY, label="Classic (Đúng ngày N)", zorder=3)
    b2 = ax2.bar(x + w / 2, rol_vals, width=w, color=TEAL, label="Rolling (Từ ngày N trở đi)", zorder=3)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_ylim(0, 28.5)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{_fmt_vi(v, 0)}%"))
    ax2.set_title("So sánh Classic vs Rolling Retention", pad=10)
    ax2.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    ax2.legend(loc="upper right", fontsize=8.5, frameon=True, facecolor="#F8FAFC")
    _despine(ax2)

    for b in b1:
        v = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.4, f"{_fmt_vi(v, 1)}%", ha="center", fontsize=8.2, fontweight="bold", color=NAVY)
    for b in b2:
        v = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.4, f"{_fmt_vi(v, 1)}%", ha="center", fontsize=8.2, fontweight="bold", color=TEAL)

    rd1 = summary["retention"]["rolling_milestones"]["d1"]["rolling_retention_pct"]
    fig.suptitle(
        f"Classic D1 ({_fmt_vi(d1, 2)}%) thấp hơn đỉnh D6 ({_fmt_vi(d6, 2)}%) do người chơi quay lại muộn — Rolling D1+ đạt {_fmt_vi(rd1, 2)}%",
        fontsize=12.5,
        fontweight="bold",
        y=0.96,
    )
    fig.savefig(out_path)
    plt.close(fig)


def plot_first_return_and_tiers(summary: dict[str, Any], out_path: Path) -> None:
    """Hình 2: Ngày quay lại đầu tiên (D1-D7) và Tỷ trọng người chơi vs lượt đăng nhập."""
    _setup_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.8))
    fig.subplots_adjust(wspace=0.30, top=0.80)

    # Panel 1: First Return Day D1..D7 plus D8+
    by_day = {int(r["day_n"]): r for r in summary["first_return"]["by_day"]}
    d_labels = [f"D{i}" for i in range(1, 8)] + ["D8+"]
    d_vals = [by_day.get(i, {}).get("share_of_returning_pct", 0.0) for i in range(1, 8)] + [0.0]
    d_colors = [SLATE_BLUE if i == 1 else (TEAL if i < 8 else GRAY_MUTED) for i in range(1, 9)]

    bars = ax1.bar(d_labels, d_vals, color=d_colors, width=0.58, zorder=3)
    ax1.set_ylim(0, 22)
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{_fmt_vi(v, 0)}%"))
    ax1.set_ylabel("Tỷ trọng trong nhóm quay lại (%)")
    ax1.set_xlabel("Ngày đăng nhập lại lần đầu (sau Ngày 0)")
    ax1.set_title("100% người quay lại xuất hiện trong 7 ngày đầu", pad=10)
    ax1.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    _despine(ax1)

    for b, val in zip(bars, d_vals, strict=True):
        lbl = f"{_fmt_vi(val, 1)}%" if val > 0 else "0%"
        ax1.text(b.get_x() + b.get_width() / 2, val + 0.4, lbl, ha="center", fontsize=8.8, fontweight="bold", color="#1E293B")

    ax1.text(
        6.5,
        11.5,
        "Không có người chơi nào\nquay lại lần đầu sau D7",
        ha="center",
        fontsize=8.8,
        fontweight="bold",
        color=CRIMSON,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FEF2F2", "edgecolor": "#FECACA"},
    )

    # Panel 2: Engagement Tiers (User Share vs Login Share)
    tier_order = ["1_day_only", "2_to_9_casual", "10_to_99_core", "100_plus_power"]
    tier_labels = {
        "1_day_only": "1 ngày\n(Rời bỏ D0)",
        "2_to_9_casual": "2 - 9 ngày\n(Ngắn hạn)",
        "10_to_99_core": "10 - 99 ngày\n(Trung bình)",
        "100_plus_power": "100+ ngày\n(Cốt lõi)",
    }
    tier_map = {t["engagement_tier"]: t for t in summary["engagement"]["tiers"]}
    y_labels = [tier_labels[k] for k in tier_order]
    u_shares = [tier_map[k]["user_share_pct"] for k in tier_order]
    l_shares = [tier_map[k]["login_share_pct"] for k in tier_order]

    y = np.arange(len(tier_order))
    h = 0.36
    b_u = ax2.barh(y + h / 2, u_shares, height=h, color=SLATE_BLUE, label="Tỷ trọng người chơi (%)", zorder=3)
    b_l = ax2.barh(y - h / 2, l_shares, height=h, color=CRIMSON, label="Tỷ trọng lượt đăng nhập (%)", zorder=3)
    ax2.set_yticks(y)
    ax2.set_yticklabels(y_labels)
    ax2.set_xlim(0, 92)
    ax2.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{_fmt_vi(v, 0)}%"))
    ax2.set_title("Tỷ trọng người chơi vs tổng lượt đăng nhập", pad=10)
    ax2.grid(axis="x", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    ax2.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor="#F8FAFC")
    _despine(ax2)

    for b in b_u:
        v = b.get_width()
        ax2.text(v + 1.2, b.get_y() + b.get_height() / 2, f"{_fmt_vi(v, 2)}%", va="center", fontsize=8.5, fontweight="bold", color=NAVY)
    for b in b_l:
        v = b.get_width()
        ax2.text(v + 1.2, b.get_y() + b.get_height() / 2, f"{_fmt_vi(v, 2)}%", va="center", fontsize=8.5, fontweight="bold", color=CRIMSON)

    day0_pct = summary["engagement"]["single_login_pct"]
    power_t = tier_map["100_plus_power"]
    fig.suptitle(
        f"{_fmt_vi(day0_pct, 2)}% người chơi rời bỏ sau Ngày 0; nhóm 100+ ngày ({_fmt_vi(power_t['user_share_pct'], 2)}% người chơi) tạo ra {_fmt_vi(power_t['login_share_pct'], 2)}% tổng lượt đăng nhập",
        fontsize=12.2,
        fontweight="bold",
        y=0.96,
    )
    fig.savefig(out_path)
    plt.close(fig)


def plot_monthly_growth_and_stickiness(summary: dict[str, Any], out_path: Path) -> None:
    """Hình 3: Tăng trưởng DAU/MAU & Stickiness theo tháng (tách kỳ thiếu ngày 2020-09)."""
    _setup_style()
    fig, (ax_top, ax_bot) = plt.subplots(
        2, 1, figsize=(12.6, 5.8), sharex=True, gridspec_kw={"height_ratios": [1.45, 1.0], "hspace": 0.16}
    )

    rows = summary["monthly_activity"]
    yms = [r["ym"] for r in rows]
    x = np.arange(len(yms))
    full_idx = [i for i, r in enumerate(rows) if not r["is_partial_month"]]
    part_idx = [i for i, r in enumerate(rows) if r["is_partial_month"]]

    mau_k = [r["mau"] / 1000.0 for r in rows]
    reg_k = [r["new_regs"] / 1000.0 for r in rows]
    dau_k = [r["avg_dau"] / 1000.0 for r in rows]
    stick = [r["stickiness_pct"] for r in rows]

    # Top panel: MAU, New Regs, Avg DAU (solid for complete months, muted gray for partial 2020-09)
    ax_top.plot(full_idx, [mau_k[i] for i in full_idx], color=NAVY, lw=2.5, marker="o", ms=4.5, label="MAU (Người dùng hoạt động tháng)", zorder=3)
    ax_top.plot(full_idx, [reg_k[i] for i in full_idx], color=TEAL, lw=2.2, marker="s", ms=4.0, label="Đăng ký mới trong tháng", zorder=3)
    ax_top.plot(full_idx, [dau_k[i] for i in full_idx], color=AMBER, lw=2.0, linestyle="--", marker="^", ms=4.0, label="DAU trung bình ngày", zorder=3)

    if part_idx:
        p_i = part_idx[0]
        last_full = full_idx[-1]
        for series in (mau_k, reg_k, dau_k):
            ax_top.plot([last_full, p_i], [series[last_full], series[p_i]], color=GRAY_MUTED, lw=1.6, linestyle=":", zorder=2)
            ax_top.scatter([p_i], [series[p_i]], color=GRAY_MUTED, s=36, zorder=4)
        ax_top.axvspan(p_i - 0.45, p_i + 0.45, color="#F1F5F9", zorder=1)
        ax_top.text(
            p_i - 0.55,
            66.0,
            "2020-09 chỉ có 23 ngày\n(đến 23/09), tách khỏi xu hướng",
            ha="right",
            va="center",
            fontsize=8.5,
            color=GRAY_MUTED,
            fontweight="bold",
            bbox={"boxstyle": "round,pad=0.3", "facecolor": "#F8FAFC", "edgecolor": "#E2E8F0"},
        )

    ax_top.set_ylabel("Nghìn người chơi (K)")
    ax_top.set_ylim(0, 118)
    ax_top.set_title("Quy mô người dùng & đăng ký mới theo tháng (2019-01 đến 2020-09)", pad=8)
    ax_top.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    ax_top.legend(loc="upper left", fontsize=8.8, frameon=True, facecolor="#F8FAFC")
    _despine(ax_top)

    peak_full = max(full_idx, key=lambda i: mau_k[i])
    ax_top.annotate(
        f"Đỉnh tháng đủ (2020-08):\nMAU {_fmt_vi(mau_k[peak_full], 1)}K | DAU {_fmt_vi(dau_k[peak_full], 1)}K",
        xy=(peak_full, mau_k[peak_full]),
        xytext=(peak_full - 4.8, 108),
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 1.3},
        fontsize=8.8,
        fontweight="bold",
        color=NAVY,
        ha="center",
    )

    # Bottom panel: DAU / MAU Stickiness
    ax_bot.plot(full_idx, [stick[i] for i in full_idx], color=SLATE_BLUE, lw=2.3, marker="o", ms=4.5, label="Stickiness = DAU TB / MAU", zorder=3)
    if part_idx:
        p_i = part_idx[0]
        last_full = full_idx[-1]
        ax_bot.plot([last_full, p_i], [stick[last_full], stick[p_i]], color=GRAY_MUTED, lw=1.6, linestyle=":", zorder=2)
        ax_bot.scatter([p_i], [stick[p_i]], color=GRAY_MUTED, s=36, zorder=4)
        ax_bot.axvspan(p_i - 0.45, p_i + 0.45, color="#F1F5F9", zorder=1)
        ax_bot.text(p_i, stick[p_i] - 1.4, f"{_fmt_vi(stick[p_i], 2)}%\n(thiếu tháng)", ha="center", va="top", fontsize=8.2, color=GRAY_MUTED, fontweight="bold")

    ax_bot.set_ylim(10, 19.5)
    ax_bot.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{_fmt_vi(v, 0)}%"))
    ax_bot.set_ylabel("DAU / MAU (%)")
    ax_bot.set_xticks(x[::2])
    ax_bot.set_xticklabels([yms[i] for i in x[::2]], rotation=0)
    ax_bot.set_title("Tỷ lệ gắn kết (Stickiness) ổn định quanh 14,8% - 15,6%", pad=6)
    ax_bot.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    _despine(ax_bot)

    first_full = min(full_idx)
    mult = mau_k[peak_full] / mau_k[first_full] if mau_k[first_full] > 0 else 0.0
    fig.suptitle(
        f"MAU tăng gấp {_fmt_vi(mult, 1)} lần lên {_fmt_vi(mau_k[peak_full], 1)} nghìn ({yms[peak_full]}) nhờ mở rộng đăng ký mới, Stickiness giữ quanh ~15%",
        fontsize=12.0,
        fontweight="bold",
        y=0.97,
    )
    fig.savefig(out_path)
    plt.close(fig)


def plot_cohort_stability_over_years(summary: dict[str, Any], out_path: Path) -> None:
    """Hình 4: Độ ổn định của Classic & Rolling Retention qua các năm (2013-2020)."""
    _setup_style()
    fig, ax = plt.subplots(figsize=(11.6, 4.6))
    fig.subplots_adjust(top=0.82)

    rows = summary["stability"]["yearly_2013_2020"]
    years = [int(r["reg_year"]) for r in rows]

    series_cfg = [
        ("rolling_d1_pct", "Rolling D1+ (Quay lại ít nhất 1 lần)", TEAL, "o"),
        ("rolling_d7_pct", "Rolling D7+ (Hoạt động từ D7 trở đi)", SLATE_BLUE, "s"),
        ("classic_d7_pct", "Classic D7 (Đúng ngày 7)", NAVY, "^"),
        ("classic_d30_pct", "Classic D30 (Đúng ngày 30)", AMBER, "d"),
        ("classic_d1_pct", "Classic D1 (Đúng ngày 1)", CRIMSON, "v"),
    ]
    for key, label, col, marker in series_cfg:
        vals = [r[key] for r in rows]
        ax.plot(years, vals, color=col, lw=2.2, marker=marker, ms=5.5, label=label, zorder=3)
        y_offset = 0.45 if key == "classic_d30_pct" else (-0.35 if key == "classic_d1_pct" else 0.0)
        ax.text(years[-1] + 0.12, vals[-1] + y_offset, f"{_fmt_vi(vals[-1], 2)}%", va="center", fontsize=8.8, fontweight="bold", color=col)

    ax.set_xlim(2012.7, 2020.9)
    ax.set_ylim(0, 29)
    ax.set_xticks(years)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{_fmt_vi(v, 0)}%"))
    ax.set_xlabel("Năm đăng ký cohort")
    ax.set_ylabel("Tỷ lệ giữ chân (%)")
    ax.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.7, zorder=0)
    ax.legend(loc="center left", bbox_to_anchor=(0.01, 0.56), fontsize=8.8, frameon=True, facecolor="#F8FAFC")
    _despine(ax)

    ax.set_title(
        "Retention đi ngang suốt 8 năm (2013-2020): tăng trưởng người chơi đến từ thu hút mới, chưa cải thiện giữ chân",
        fontsize=12.0,
        fontweight="bold",
        pad=14,
    )
    fig.savefig(out_path)
    plt.close(fig)


def generate_all_charts(summary: dict[str, Any], figures_dir: Path) -> list[Path]:
    """Xuất 4 biểu đồ PNG 200 DPI vào thư mục reports/figures."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    p1 = figures_dir / "fig1_retention_curve.png"
    p2 = figures_dir / "fig2_first_return_and_tiers.png"
    p3 = figures_dir / "fig3_monthly_growth_and_stickiness.png"
    p4 = figures_dir / "fig4_cohort_stability_over_years.png"

    plot_retention_curve(summary, p1)
    plot_first_return_and_tiers(summary, p2)
    plot_monthly_growth_and_stickiness(summary, p3)
    plot_cohort_stability_over_years(summary, p4)
    return [p1, p2, p3, p4]
