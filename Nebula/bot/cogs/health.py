"""
cogs/health.py -- Nebula by Server Builders
/health -- free snapshot + premium 7-day matplotlib chart
"""

from __future__ import annotations

import io

import discord
import matplotlib

try:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as ticker
    _matplotlib_available = True
except Exception as e:
    _matplotlib_available = False
    print(f"[Nebula] matplotlib initialization failed in health cog: {e}")

from discord.ext import commands

from core import (
    Colour, base_embed, brand_footer,
    compute_engagement_score, churn_risk,
)
from db import db_get_server, db_get_weekly_stats


async def _make_chart(server_id: str, server_name: str) -> io.BytesIO:
    weekly = await db_get_weekly_stats(server_id)
    days   = [f"D{i+1}" for i in range(len(weekly))]
    joins  = [d.get("joins", 0)       for d in weekly]
    leaves = [d.get("leaves", 0)      for d in weekly]
    ret    = [d.get("retention", 0.0) for d in weekly]

    bg = "#1E1F2E"; grid_c = "#2D2E45"
    green = "#43E97B"; red = "#F05B5B"; gold = "#FFD166"; white = "#F0F0F0"

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    fig.patch.set_facecolor(bg)
    for ax in (ax1, ax2):
        ax.set_facecolor(bg); ax.tick_params(colors=white, labelsize=8); ax.spines[:].set_color(grid_c)
        ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))

    ax1.plot(days, joins,  color=green, marker="o", linewidth=2, markersize=5, label="Joins")
    ax1.plot(days, leaves, color=red,   marker="o", linewidth=2, markersize=5, label="Leaves")
    ax1.fill_between(days, joins, alpha=0.08, color=green)
    ax1.fill_between(days, leaves, alpha=0.08, color=red)
    ax1.set_ylabel("Members", color=white, fontsize=8)
    ax1.legend(facecolor=bg, labelcolor=white, fontsize=8, loc="upper left")
    ax1.grid(True, color=grid_c, linewidth=0.5)
    ax1.set_title(f"{server_name}  ·  7-Day Health Report", color=white, fontsize=11, fontweight="bold", pad=10)

    ax2.plot(days, ret, color=gold, marker="s", linewidth=2, markersize=5, label="Retention %")
    ax2.fill_between(days, ret, alpha=0.12, color=gold)
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("Retention %", color=white, fontsize=8)
    ax2.axhline(40, color=red, linewidth=0.8, linestyle="--", alpha=0.6)
    ax2.text(0, 41, " churn risk threshold", color=red, fontsize=7, alpha=0.8)
    ax2.legend(facecolor=bg, labelcolor=white, fontsize=8, loc="upper left")
    ax2.grid(True, color=grid_c, linewidth=0.5)

    plt.tight_layout(rect=[0, 0, 1, 1])
    plt.subplots_adjust(hspace=0.08)
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=130, bbox_inches="tight", facecolor=bg)
    plt.close(fig)
    buf.seek(0)
    return buf


class Health(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    # NOTE: /health command removed — health stats are dashboard-only.
    # _make_chart() above is still used by the weekly digest in engage.py.


def setup(bot: discord.Bot) -> None:
    if _matplotlib_available:
        bot.add_cog(Health(bot))
    else:
        print("[Nebula] Skipping health cog: matplotlib unavailable")