"""
cogs/logging_cog.py -- Nebula by Server Builders
Per-server logging: message edits/deletes, member joins/leaves, bans, role changes, channel changes.
"""

from __future__ import annotations
import datetime
import discord
from discord.ext import commands
from core import Colour, brand_footer, BOT_NAME
from db import get_pool


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _ensure_log_table() -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS server_log_config (
                server_id      TEXT PRIMARY KEY,
                log_channel_id BIGINT,
                log_joins      BOOLEAN NOT NULL DEFAULT TRUE,
                log_leaves     BOOLEAN NOT NULL DEFAULT TRUE,
                log_bans       BOOLEAN NOT NULL DEFAULT TRUE,
                log_deletes    BOOLEAN NOT NULL DEFAULT TRUE,
                log_edits      BOOLEAN NOT NULL DEFAULT TRUE,
                log_roles      BOOLEAN NOT NULL DEFAULT TRUE,
                log_channels   BOOLEAN NOT NULL DEFAULT FALSE
            )
        """)


async def _get_cfg(server_id: str) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as db:
        row = await db.fetchrow("SELECT * FROM server_log_config WHERE server_id = $1", server_id)
        return dict(row) if row else None


async def _ensure_cfg(server_id: str) -> dict:
    cfg = await _get_cfg(server_id)
    if cfg:
        return cfg
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("INSERT INTO server_log_config (server_id) VALUES ($1) ON CONFLICT DO NOTHING", server_id)
    return await _get_cfg(server_id)


async def _send_log(bot: discord.Bot, cfg: dict, embed: discord.Embed) -> None:
    ch_id = cfg.get("log_channel_id")
    if not ch_id:
        return
    try:
        ch = bot.get_channel(ch_id) or await bot.fetch_channel(ch_id)
        await ch.send(embed=embed)
    except Exception:
        pass


# ── Cog ───────────────────────────────────────────────────────────────────────

class Logging(commands.Cog):

    def __init__(self, bot: discord.Bot):
        self.bot = bot

    async def cog_load(self):
        await _ensure_log_table()

    def _base(self, title: str, color: int = Colour.BLUE) -> discord.Embed:
        e = discord.Embed(title=title, color=color, timestamp=discord.utils.utcnow())
        e.set_footer(text=brand_footer("Server Logs"))
        return e

    # ── Member join ──────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        cfg = await _get_cfg(str(member.guild.id))
        if not cfg or not cfg.get("log_joins") or not cfg.get("log_channel_id"):
            return
        e = self._base("📥  Member Joined", Colour.GREEN)
        e.add_field(name="User",    value=f"{member.mention} `{member}`",         inline=True)
        e.add_field(name="ID",      value=f"`{member.id}`",                        inline=True)
        e.add_field(name="Account", value=f"<t:{int(member.created_at.timestamp())}:R> old", inline=True)
        if member.avatar:
            e.set_thumbnail(url=member.display_avatar.url)
        await _send_log(self.bot, cfg, e)

    # ── Member leave ─────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        cfg = await _get_cfg(str(member.guild.id))
        if not cfg or not cfg.get("log_leaves") or not cfg.get("log_channel_id"):
            return
        roles = [r.mention for r in member.roles if r.name != "@everyone"]
        e = self._base("📤  Member Left", Colour.RED)
        e.add_field(name="User",  value=f"{member} `{member.id}`",                inline=True)
        e.add_field(name="Roles", value=", ".join(roles) if roles else "None",    inline=False)
        if member.avatar:
            e.set_thumbnail(url=member.display_avatar.url)
        await _send_log(self.bot, cfg, e)

    # ── Ban ───────────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        cfg = await _get_cfg(str(guild.id))
        if not cfg or not cfg.get("log_bans") or not cfg.get("log_channel_id"):
            return
        e = self._base("🔨  Member Banned", Colour.RED)
        e.add_field(name="User", value=f"{user} `{user.id}`", inline=True)
        await _send_log(self.bot, cfg, e)

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        cfg = await _get_cfg(str(guild.id))
        if not cfg or not cfg.get("log_bans") or not cfg.get("log_channel_id"):
            return
        e = self._base("✅  Member Unbanned", Colour.GREEN)
        e.add_field(name="User", value=f"{user} `{user.id}`", inline=True)
        await _send_log(self.bot, cfg, e)

    # ── Message delete ────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        cfg = await _get_cfg(str(message.guild.id))
        if not cfg or not cfg.get("log_deletes") or not cfg.get("log_channel_id"):
            return
        e = self._base("🗑️  Message Deleted", Colour.GOLD)
        e.add_field(name="Author",  value=f"{message.author.mention} `{message.author}`", inline=True)
        e.add_field(name="Channel", value=message.channel.mention,                         inline=True)
        if message.content:
            e.add_field(name="Content", value=message.content[:1000], inline=False)
        await _send_log(self.bot, cfg, e)

    # ── Message edit ──────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.author.bot or not before.guild:
            return
        if before.content == after.content:
            return
        cfg = await _get_cfg(str(before.guild.id))
        if not cfg or not cfg.get("log_edits") or not cfg.get("log_channel_id"):
            return
        e = self._base("✏️  Message Edited", Colour.BLUE)
        e.add_field(name="Author",  value=f"{before.author.mention} `{before.author}`", inline=True)
        e.add_field(name="Channel", value=before.channel.mention,                        inline=True)
        e.add_field(name="Before",  value=before.content[:500] or "—",                  inline=False)
        e.add_field(name="After",   value=after.content[:500]  or "—",                  inline=False)
        e.add_field(name="Jump",    value=f"[View Message]({after.jump_url})",           inline=False)
        await _send_log(self.bot, cfg, e)

    # ── Role update ───────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.roles == after.roles:
            return
        cfg = await _get_cfg(str(before.guild.id))
        if not cfg or not cfg.get("log_roles") or not cfg.get("log_channel_id"):
            return
        added   = [r for r in after.roles  if r not in before.roles]
        removed = [r for r in before.roles if r not in after.roles]
        if not added and not removed:
            return
        e = self._base("🎭  Roles Updated", Colour.BLUE)
        e.add_field(name="Member",   value=f"{after.mention} `{after}`",                       inline=True)
        if added:   e.add_field(name="Added",   value=", ".join(r.mention for r in added),   inline=False)
        if removed: e.add_field(name="Removed", value=", ".join(r.mention for r in removed), inline=False)
        await _send_log(self.bot, cfg, e)

    # ── Channel create/delete ─────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        cfg = await _get_cfg(str(channel.guild.id))
        if not cfg or not cfg.get("log_channels") or not cfg.get("log_channel_id"):
            return
        e = self._base("📢  Channel Created", Colour.GREEN)
        e.add_field(name="Channel", value=f"{channel.mention} `{channel.name}`", inline=True)
        e.add_field(name="Type",    value=str(channel.type),                      inline=True)
        await _send_log(self.bot, cfg, e)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        cfg = await _get_cfg(str(channel.guild.id))
        if not cfg or not cfg.get("log_channels") or not cfg.get("log_channel_id"):
            return
        e = self._base("🗑️  Channel Deleted", Colour.RED)
        e.add_field(name="Channel", value=f"`{channel.name}`", inline=True)
        e.add_field(name="Type",    value=str(channel.type),   inline=True)
        await _send_log(self.bot, cfg, e)

    # NOTE: /log setchannel, /log toggle, /log status removed — logging is
    # configured via the Nebula dashboard. All event listeners above remain active.


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Logging(bot))