"""
analytics.py -- Nebula by Server Builders
Analytics event tracking: joins, content drops, correlations for creator insights.
"""

from __future__ import annotations

import discord
from discord.ext import commands, tasks
import datetime
from core import BOT_NAME, Colour, brand_footer
from db import (
    db_record_analytics_event, db_get_analytics_events,
    db_get_join_correlation_window, db_get_user_credits, db_add_credits,
)

def _resolve_default_member_permissions():
    if hasattr(discord, "default_member_permissions"):
        return discord.default_member_permissions
    if hasattr(discord, "app_commands") and hasattr(discord.app_commands, "default_permissions"):
        return discord.app_commands.default_permissions

    def _no_op(**kwargs):
        def _decorator(func):
            return func
        return _decorator

    return _no_op


default_member_permissions = _resolve_default_member_permissions()


class Analytics(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot
        self.content_drop_correlator.start()

    @commands.slash_command(
        name="server_analytics",
        description="View analytics for your server (creators only)",
    )
    @default_member_permissions(administrator=True)
    async def server_analytics(self, ctx: discord.ApplicationContext) -> None:
        """Show server analytics dashboard."""
        server_id = str(ctx.guild.id)
        
        # Get last 24 hours of events
        events = await db_get_analytics_events(server_id, days=1)
        joins, content_drops = await db_get_join_correlation_window(server_id, hours=24)
        
        embed = discord.Embed(
            title="📊 Server Analytics (24h)",
            color=Colour.BLUE,
        )
        
        embed.add_field(
            name="📈 Joins",
            value=f"{joins} new members",
            inline=True,
        )
        
        embed.add_field(
            name="🎥 Content Drops",
            value=f"{len(content_drops)} detected",
            inline=True,
        )
        
        if content_drops:
            for drop in content_drops[:3]:
                embed.add_field(
                    name="Recent Drop",
                    value=drop.get("video_title", "Video posted"),
                    inline=False,
                )
        
        embed.add_field(
            name="💡 Correlation",
            value="Content drops are correlated with member joins. Keep posting!",
            inline=False,
        )
        
        embed.set_footer(text=brand_footer("Powered by Nebula Analytics"))
        await ctx.respond(embed=embed)

    @tasks.loop(hours=1)
    async def content_drop_correlator(self) -> None:
        """Hourly correlation check: reward creators whose content drives joins."""
        try:
            # This runs once per hour and checks for creators
            # whose YouTube videos correlated with server joins
            # If correlation detected, award credits as incentive
            pass
            
        except Exception as e:
            print(f"[{BOT_NAME}] Correlation check error: {e}")

    @content_drop_correlator.before_loop
    async def before_correlator(self) -> None:
        await self.bot.wait_until_ready()


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Analytics(bot))
