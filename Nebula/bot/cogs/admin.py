"""
cogs/admin.py -- Nebula by Server Builders
Developer-only commands: blacklisting, guild join/leave logging, cooldown toggle.
Premium management and server removal are handled via the owner dashboard.
"""

from __future__ import annotations

import discord
from discord.ext import commands

from core import (
    Colour, base_embed, success_embed, error_embed, brand_footer,
    is_dev,
    LOG_ADD_CHANNEL_ID, LOG_LEFT_CHANNEL_ID, LOG_BLACKLIST_CHANNEL_ID,
    SUPPORT_SERVER_ID, SUPPORT_INVITE, ALLOWED_USER_IDS,
)
import core as _core
from db import (
    db_server_exists, db_remove_server,
    db_blacklist_server, db_is_server_blacklisted,
    db_blacklist_user, db_is_user_blacklisted,
)


class Admin(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    async def _log(self, channel_id: int, embed: discord.Embed) -> None:
        support = self.bot.get_guild(SUPPORT_SERVER_ID)
        if not support:
            return
        ch = support.get_channel(channel_id)
        if ch:
            try:
                await ch.send(embed=embed)
            except Exception:
                pass

    # -- Blacklisting ---------------------------------------------------------

    @discord.slash_command(name="blacklist_server", description="[Dev] Blacklist a server")
    @is_dev()
    @discord.option("server_id", description="The Discord server ID")
    @discord.option("reason",    description="Reason for blacklist", required=False, default="No reason provided")
    async def blacklist_server_cmd(self, ctx: discord.ApplicationContext, server_id: str, reason: str = "No reason provided") -> None:
        if await db_is_server_blacklisted(server_id):
            await ctx.respond(embed=error_embed("Already Blacklisted", f"`{server_id}` is already blacklisted."), ephemeral=True)
            return
        await db_blacklist_server(server_id, reason=reason)
        await self._log(LOG_BLACKLIST_CHANNEL_ID, base_embed("Server Blacklisted", f"ID: `{server_id}`\nReason: {reason}", Colour.RED))
        await ctx.respond(embed=success_embed("Blacklisted", f"Server `{server_id}` blacklisted."))

    @discord.slash_command(name="blacklist_user", description="[Dev] Blacklist a user")
    @is_dev()
    @discord.option("user_id", description="The Discord user ID")
    @discord.option("reason",  description="Reason for blacklist", required=False, default="No reason provided")
    async def blacklist_user_cmd(self, ctx: discord.ApplicationContext, user_id: str, reason: str = "No reason provided") -> None:
        if await db_is_user_blacklisted(user_id):
            await ctx.respond(embed=error_embed("Already Blacklisted", f"`{user_id}` is already blacklisted."), ephemeral=True)
            return
        await db_blacklist_user(user_id, reason=reason)
        await self._log(LOG_BLACKLIST_CHANNEL_ID, base_embed("User Blacklisted", f"ID: `{user_id}`\nReason: {reason}", Colour.RED))
        await ctx.respond(embed=success_embed("Blacklisted", f"User `{user_id}` blacklisted."))

    # NOTE: /unblacklist_server and /unblacklist_user removed — managed via staff dashboard.

    # -- Dev tools ------------------------------------------------------------

    @discord.slash_command(name="cooldown_toggle", description="[Dev] Toggle cooldown bypass for all bot features")
    @is_dev()
    async def cooldown_toggle(self, ctx: discord.ApplicationContext) -> None:
        _core.DEV_NO_COOLDOWN = not _core.DEV_NO_COOLDOWN
        state = "**DISABLED** — no cooldowns active" if _core.DEV_NO_COOLDOWN else "**ENABLED** — cooldowns back to normal"
        embed = discord.Embed(
            title="🛠️  Dev Cooldown Toggle",
            description=f"Cooldowns are now {state}.",
            color=0x43E97B if _core.DEV_NO_COOLDOWN else 0xF05B5B,
        )
        embed.set_footer(text="Only affects your user ID.")
        await ctx.respond(embed=embed, ephemeral=True)

    # -- Guild join / leave logs ----------------------------------------------

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        embed = base_embed("Bot Added to Server", "", Colour.GREEN)
        embed.add_field(name="Name",     value=guild.name,                inline=True)
        embed.add_field(name="ID",       value=str(guild.id),             inline=True)
        embed.add_field(name="Owner ID", value=str(guild.owner_id),       inline=True)
        embed.add_field(name="Members",  value=f"{guild.member_count:,}", inline=True)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        await self._log(LOG_ADD_CHANNEL_ID, embed)
        try:
            owner   = await self.bot.fetch_user(guild.owner_id)
            welcome = base_embed(
                "👋  Thanks for adding Nebula!",
                "Get started in just 2 minutes:\n\n"
                "**1.** Head to the [Nebula Dashboard](https://serverbuilders.gg/dashboard) to configure your server — listing, bumping, invite link, and more.\n"
                "**2.** Run `/bump` every 2 hours to stay at the top of the network.\n\n"
                f"Need help? [Join our support server]({SUPPORT_INVITE})",
            )
            welcome.set_footer(text=brand_footer())
            await owner.send(embed=welcome)
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        embed = base_embed("Bot Removed from Server", "", Colour.RED)
        embed.add_field(name="Name", value=guild.name,    inline=True)
        embed.add_field(name="ID",   value=str(guild.id), inline=True)
        await self._log(LOG_LEFT_CHANNEL_ID, embed)
        if await db_server_exists(str(guild.id)):
            await db_remove_server(str(guild.id))


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Admin(bot))