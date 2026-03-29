"""
cogs/growth.py -- Nebula by Server Builders
/growth stats -- 30-day join/leave bar chart with averages and period totals.
Available to all servers in the Nebula network (no premium gate).
"""

from __future__ import annotations

import io
import datetime

import discord
import matplotlib

try:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as ticker
    import matplotlib.dates as mdates
    _matplotlib_available = True
except Exception as e:
    _matplotlib_available = False
    print(f"[Nebula] matplotlib initialization failed in growth cog: {e}")

from discord.ext import commands

from core import (
    Colour, base_embed, error_embed, brand_footer,
    is_admin, not_blacklisted,
)
from db import db_server_exists, db_get_30d_stats


# ── Chart builder ──────────────────────────────────────────────────────────────

async def _build_chart(guild_name: str, data: list[dict]) -> io.BytesIO:
    """
    data: list of dicts with keys 'date' (date), 'joins' (int), 'leaves' (int)
    sorted oldest → newest, exactly 30 entries (zeros for missing days).
    """
    dates  = [d["date"]   for d in data]
    joins  = [d["joins"]  for d in data]
    leaves = [d["leaves"] for d in data]

    BG     = "#13141F"
    MID    = "#1E1F2E"
    GRID   = "#2A2B3D"
    GREEN  = "#43E97B"
    RED    = "#F05B5B"
    WHITE  = "#EAEAF0"
    BLUE   = "#5B6CF0"

    fig, ax = plt.subplots(figsize=(11, 4.8))
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(MID)

    x = range(len(dates))
    bar_w = 0.38

    bars_j = ax.bar([i - bar_w / 2 for i in x], joins,  width=bar_w, color=GREEN,
                    alpha=0.85, label="Joins",  zorder=3)
    bars_l = ax.bar([i + bar_w / 2 for i in x], leaves, width=bar_w, color=RED,
                    alpha=0.85, label="Leaves", zorder=3)

    # Average lines
    avg_j = sum(joins)  / len(joins)  if joins  else 0
    avg_l = sum(leaves) / len(leaves) if leaves else 0
    ax.axhline(avg_j, color=GREEN, linewidth=1.2, linestyle="--", alpha=0.6, zorder=4)
    ax.axhline(avg_l, color=RED,   linewidth=1.2, linestyle="--", alpha=0.6, zorder=4)

    # Axis styling
    ax.set_xlim(-0.8, len(dates) - 0.2)
    ax.set_xticks(list(x))
    label_dates = [
        dates[i].strftime("%-d %b") if i % 3 == 0 else ""
        for i in range(len(dates))
    ]
    ax.set_xticklabels(label_dates, color=WHITE, fontsize=7.5, rotation=0)
    ax.tick_params(axis="y", colors=WHITE, labelsize=8)
    ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    for spine in ax.spines.values():
        spine.set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
    ax.set_facecolor(MID)

    # Title & legend
    ax.set_title(
        f"{guild_name}  ·  30-Day Member Growth",
        color=WHITE, fontsize=12, fontweight="bold", pad=12,
    )
    legend = ax.legend(
        facecolor=MID, labelcolor=WHITE, fontsize=9,
        loc="upper left", framealpha=0.8,
    )
    legend.get_frame().set_edgecolor(GRID)

    # Avg annotations (right edge)
    ax.annotate(
        f"avg {avg_j:.1f}/d", xy=(len(dates) - 0.5, avg_j),
        color=GREEN, fontsize=7.5, va="bottom", ha="right",
    )
    ax.annotate(
        f"avg {avg_l:.1f}/d", xy=(len(dates) - 0.5, avg_l),
        color=RED, fontsize=7.5, va="top", ha="right",
    )

    plt.tight_layout(pad=1.2)
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=140, bbox_inches="tight", facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return buf


# ── DB helper (30-day) ────────────────────────────────────────────────────────

def _pad_30d(raw: list[dict]) -> list[dict]:
    """
    Ensure exactly 30 days of data, oldest first, with zeros for missing days.
    raw items: {'date': date, 'joins': int, 'leaves': int}
    """
    today  = datetime.date.today()
    start  = today - datetime.timedelta(days=29)
    by_day = {r["date"]: r for r in raw}
    result = []
    for i in range(30):
        d = start + datetime.timedelta(days=i)
        result.append(by_day.get(d, {"date": d, "joins": 0, "leaves": 0}))
    return result


# ── Cog ───────────────────────────────────────────────────────────────────────

class Growth(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    growth_group = discord.SlashCommandGroup("growth", "Server growth stats")

    @growth_group.command(name="stats", description="30-day join/leave chart with averages and period totals")
    @is_admin()
    @not_blacklisted()
    async def growth_stats(self, ctx: discord.ApplicationContext) -> None:
        if ctx.guild is None:
            await ctx.respond("This command must be used inside a server.", ephemeral=True)
            return

        sid = str(ctx.guild.id)

        if not await db_server_exists(sid):
            await ctx.respond(
                embed=error_embed(
                    "Not in Network",
                    "Your server isn't in the Nebula network yet. Run `/setup` to get started.",
                ),
                ephemeral=True,
            )
            return

        await ctx.defer(ephemeral=True)

        raw  = await db_get_30d_stats(sid)
        data = _pad_30d(raw)

        joins_all  = [d["joins"]  for d in data]
        leaves_all = [d["leaves"] for d in data]

        # ── Period totals ─────────────────────────────────────────────────────
        total_j_30  = sum(joins_all)
        total_l_30  = sum(leaves_all)
        total_j_7   = sum(joins_all[-7:])
        total_l_7   = sum(leaves_all[-7:])
        total_j_1   = joins_all[-1]
        total_l_1   = leaves_all[-1]

        # ── Averages ──────────────────────────────────────────────────────────
        avg_j_30 = total_j_30 / 30
        avg_l_30 = total_l_30 / 30

        # Net stay rate: of everyone who joined in 30d, how many stayed?
        net_stay  = max(0, total_j_30 - total_l_30)
        stay_rate = (net_stay / total_j_30 * 100) if total_j_30 > 0 else 0.0

        # ── Chart ─────────────────────────────────────────────────────────────
        if total_j_30 == 0 and total_l_30 == 0:
            embed = error_embed(
                "No Data Yet",
                "No join or leave events have been recorded yet.\n"
                "Stats will appear once members start joining and leaving.",
            )
            await ctx.respond(embed=embed, ephemeral=True)
            return

        buf  = await _build_chart(ctx.guild.name, data)
        file = discord.File(fp=buf, filename="growth.png")

        # ── Embed ─────────────────────────────────────────────────────────────
        net_30  = total_j_30 - total_l_30
        net_sym = "📈" if net_30 >= 0 else "📉"
        net_str = f"+{net_30:,}" if net_30 >= 0 else f"{net_30:,}"

        embed = base_embed(
            f"📊  {ctx.guild.name}  ·  Growth Stats",
            f"**30-day net change: {net_sym} `{net_str}` members**\n"
            f"Average stay rate: `{stay_rate:.1f}%` of joins stayed",
            Colour.BLUE,
        )

        # Period totals table
        embed.add_field(
            name="📅  Today",
            value=f"Joins `{total_j_1:,}`\nLeaves `{total_l_1:,}`",
            inline=True,
        )
        embed.add_field(
            name="📅  Last 7 Days",
            value=f"Joins `{total_j_7:,}`\nLeaves `{total_l_7:,}`",
            inline=True,
        )
        embed.add_field(
            name="📅  Last 30 Days",
            value=f"Joins `{total_j_30:,}`\nLeaves `{total_l_30:,}`",
            inline=True,
        )

        # Averages
        embed.add_field(
            name="📊  Daily Averages (30d)",
            value=(
                f"Joins/day `{avg_j_30:.1f}`\n"
                f"Leaves/day `{avg_l_30:.1f}`\n"
                f"Net/day `{(net_30 / 30):+.1f}`"
            ),
            inline=True,
        )

        # Members now
        embed.add_field(
            name="👥  Current Members",
            value=f"`{ctx.guild.member_count:,}`",
            inline=True,
        )

        embed.set_image(url="attachment://growth.png")
        embed.set_footer(text=brand_footer("Growth Stats"))
        await ctx.respond(embed=embed, file=file, ephemeral=True)


def setup(bot: discord.Bot) -> None:
    if _matplotlib_available:
        bot.add_cog(Growth(bot))
    else:
        print("[Nebula] Skipping growth cog: matplotlib unavailable")