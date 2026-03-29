"""
cogs/general.py -- Nebula by Server Builders
/nebula -- bot info and stats
"""

from __future__ import annotations

import discord
from discord.ext import commands

from core import (
    Colour, SUPPORT_INVITE, ALLOWED_USER_IDS,
    base_embed, brand_footer,
)


class General(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    @discord.slash_command(name="nebula", description="Stats and info about Nebula")
    async def nebula_info(self, ctx: discord.ApplicationContext) -> None:
        latency     = round(self.bot.latency * 1000)
        guild_count = len(self.bot.guilds)
        user_count  = sum(g.member_count for g in self.bot.guilds if g.member_count)

        embed = base_embed(
            "🌌  Nebula  ·  by Server Builders",
            "Nebula helps Discord communities grow smarter — through server listing, "
            "bump rankings, growth tracking, cross-server collabs, and milestone "
            "celebrations. All in one bot.",
            Colour.BLUE,
        )
        embed.add_field(name="🏓 Ping",         value=f"`{latency}ms`",                      inline=True)
        embed.add_field(name="🖥️ Servers",       value=f"`{guild_count:,}`",                  inline=True)
        embed.add_field(name="👥 Users Reached", value=f"`{user_count:,}`",                   inline=True)
        embed.add_field(name="👑 Owner",         value=f"<@{ALLOWED_USER_IDS[0]}>",           inline=True)
        embed.add_field(name="🔗 Support",       value=f"[Join here]({SUPPORT_INVITE})",      inline=True)
        embed.add_field(name="🌐 Listing Site",  value="[serverbuilders.gg](https://serverbuilders.gg/listing)", inline=True)
        embed.add_field(
            name="✨  What Nebula Does",
            value=(
                "🚀 **Bump system** — stay at the top of the listing\n"
                "📊 **Growth tracking** — 30-day join/leave charts & averages\n"
                "🔍 **Discovery** — browse servers by niche\n"
                "🤝 **Collabs** — partner with other communities\n"
                "🎉 **Milestones** — celebrate member count achievements\n"
                "📬 **Weekly insights** — digest DMs for server owners"
            ),
            inline=False,
        )
        embed.set_footer(text=brand_footer())
        if self.bot.user and self.bot.user.avatar:
            embed.set_thumbnail(url=self.bot.user.avatar.url)
        await ctx.respond(embed=embed)


def setup(bot: discord.Bot) -> None:
    bot.add_cog(General(bot))