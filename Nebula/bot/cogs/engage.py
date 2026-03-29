"""
cogs/engage.py -- Nebula by Server Builders
Background tasks only: weekly digest DM and milestone checker.
The /engage and /insights commands have moved to the dashboard.
/milestones config is dashboard-only.
"""

from __future__ import annotations

import asyncio
import datetime

import discord
from discord.ext import commands, tasks

from core import (
    Colour, base_embed, brand_footer,
    compute_engagement_score, churn_risk,
    MILESTONE_THRESHOLDS,
)
from db import (
    db_is_premium, db_get_weekly_stats, db_get_all_servers,
    db_has_milestone_reward, db_set_milestone_reward, db_get_all_milestones,
)


def _engagement_tips(score: int, at_risk: bool) -> list[str]:
    tips = []
    if at_risk:
        tips.append("🚨 **Churn risk detected** — retention has been under 40% for 3+ days. Run a re-engagement event.")
    if score < 30:
        tips += [
            "📣 Post more regularly — consistency builds habit.",
            "👋 Add a welcome message and onboarding role.",
            "🎉 Run a small giveaway to spike activity.",
        ]
    elif score < 60:
        tips += [
            "📌 Pin valuable content so new members have a reason to stay.",
            "🤝 Try a cross-server collab — use `/collab_request`.",
            "🗓️ Schedule regular events (game nights, Q&As, etc.).",
        ]
    else:
        tips += [
            "🔥 You're doing great — keep the momentum.",
            "📈 Consider partnering with a larger server via `/collab_request`.",
            "⭐ Milestone celebrations are a great way to reward loyalty.",
        ]
    return tips


class Engage(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot
        self._loops_started = False

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if not self._loops_started:
            self._loops_started = True
            self._weekly_digest.start()
            self._milestone_check.start()

    def cog_unload(self):
        self._weekly_digest.cancel()
        self._milestone_check.cancel()

    # -- Background: weekly digest --------------------------------------------

    @tasks.loop(hours=168)
    async def _weekly_digest(self) -> None:
        servers = await db_get_all_servers()
        for s in servers:
            sid = s["server_id"]
            if not await db_is_premium(sid):
                continue
            guild = self.bot.get_guild(int(sid))
            if guild is None:
                continue
            try:
                owner = await self.bot.fetch_user(guild.owner_id)
                await self._send_digest(guild, owner)
            except Exception:
                pass
            await asyncio.sleep(1)

    @_weekly_digest.before_loop
    async def before_weekly(self):
        await self.bot.wait_until_ready()

    async def _send_digest(self, guild: discord.Guild, recipient) -> None:
        sid    = str(guild.id)
        weekly = await db_get_weekly_stats(sid)
        if not weekly:
            return

        total_joins  = sum(d.get("joins", 0)       for d in weekly)
        total_leaves = sum(d.get("leaves", 0)      for d in weekly)
        avg_ret      = sum(d.get("retention", 0.0) for d in weekly) / len(weekly)
        eng_score    = await compute_engagement_score(sid)
        risk         = await churn_risk(sid)
        tips         = _engagement_tips(eng_score, risk)

        embed = base_embed(f"📬  Weekly Digest  ·  {guild.name}", "Here's how your server performed this week.\n", Colour.GOLD)
        embed.add_field(name="Joins",         value=f"`{total_joins:,}`",        inline=True)
        embed.add_field(name="Leaves",        value=f"`{total_leaves:,}`",       inline=True)
        embed.add_field(name="Avg Retention", value=f"`{avg_ret:.1f}%`",         inline=True)
        embed.add_field(name="Members Now",   value=f"`{guild.member_count:,}`", inline=True)
        embed.add_field(name="Engagement",    value=f"`{eng_score}/100`",        inline=True)
        embed.add_field(name="Churn Risk",    value="⚠️ At Risk" if risk else "✅ Healthy", inline=True)
        embed.add_field(name="💡  Top Tips for Next Week", value="\n".join(tips[:3]) if tips else "Keep up the great work!", inline=False)
        embed.set_footer(text=brand_footer("Weekly Digest  ·  Nebula Premium"))
        try:
            await recipient.send(embed=embed)
        except discord.Forbidden:
            pass

    # -- Background: milestone checker ----------------------------------------

    @tasks.loop(minutes=30)
    async def _milestone_check(self) -> None:
        all_milestones = await db_get_all_milestones()
        for config in all_milestones:
            sid        = config["server_id"]
            channel_id = config.get("channel_id")
            if not channel_id or not await db_is_premium(sid):
                continue
            guild = self.bot.get_guild(int(sid))
            if guild is None:
                continue
            channel = guild.get_channel(channel_id)
            if not channel:
                continue
            count = guild.member_count
            for threshold in MILESTONE_THRESHOLDS:
                if threshold <= count and not await db_has_milestone_reward(sid, threshold):
                    await db_set_milestone_reward(sid, threshold)
                    await self._post_milestone(channel, guild, threshold)
                    await asyncio.sleep(0.5)

    @_milestone_check.before_loop
    async def before_milestone(self):
        await self.bot.wait_until_ready()

    async def _post_milestone(self, channel: discord.TextChannel, guild: discord.Guild, count: int) -> None:
        embed = discord.Embed(
            title=f"🎉  {count:,} Members!",
            description=(
                f"**{guild.name}** just hit **{count:,} members**!\n\n"
                "Thank you to every single person who joined and made this community what it is. Here's to the next milestone! 🚀"
            ),
            color=Colour.GOLD,
        )
        embed.set_footer(text=brand_footer("Milestone Celebration"))
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        try:
            await channel.send(embed=embed)
        except Exception:
            pass


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Engage(bot))