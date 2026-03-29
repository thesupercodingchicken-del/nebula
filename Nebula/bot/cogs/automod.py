"""
cogs/automod.py -- Nebula by Server Builders
Passive automod — no slash commands.
Checks bump messages, server descriptions, and collab messages against
a global banned word list and a global banned domain list stored in Supabase.
Logs every trigger to LOG_AUTOMOD_CHANNEL_ID in the support server.
"""

from __future__ import annotations

import re
from typing import Optional

import discord
from discord.ext import commands

from core import BOT_NAME, LOG_AUTOMOD_CHANNEL_ID
from db import get_pool


# ── Regex ─────────────────────────────────────────────────────────────────────

_DOMAIN_RE = re.compile(
    r'(?:https?://|www\.)([a-zA-Z0-9\-]+(?:\.[a-zA-Z]{2,})+)',
    re.IGNORECASE,
)


# ── Data fetchers ─────────────────────────────────────────────────────────────

async def _get_banned_words() -> list[str]:
    try:
        pool = await get_pool()
        async with pool.acquire() as db:
            rows = await db.fetch("SELECT word FROM automod_global")
        return [r["word"].lower().strip() for r in rows if r["word"].strip()]
    except Exception:
        return []


async def _get_banned_domains() -> list[str]:
    try:
        pool = await get_pool()
        async with pool.acquire() as db:
            rows = await db.fetch("SELECT domain FROM automod_domains")
        return [r["domain"].lower().strip() for r in rows if r["domain"].strip()]
    except Exception:
        return []


# ── Core check ────────────────────────────────────────────────────────────────

async def check_content(text: str) -> Optional[str]:
    """
    Call from bump.py, collab.py, setup.py before accepting user content.
    Returns a block reason string, or None if the text is clean.

    Usage:
        from cogs.automod import check_content, log_automod_trigger
        reason = await check_content(some_text)
        if reason:
            await log_automod_trigger(bot, ctx.guild, "bump", some_text, reason)
            await ctx.respond("Blocked: " + reason, ephemeral=True)
            return
    """
    if not text or not text.strip():
        return None

    lower = text.lower()

    for word in await _get_banned_words():
        if word and word in lower:
            return f"banned word: `{word}`"

    found_domains = _DOMAIN_RE.findall(text)
    for domain in found_domains:
        d = domain.lower()
        for banned in await _get_banned_domains():
            if banned and (d == banned or d.endswith("." + banned)):
                return f"banned domain: `{domain}`"

    return None


async def log_automod_trigger(
    bot: discord.Bot,
    guild: Optional[discord.Guild],
    context: str,
    content: str,
    reason: str,
) -> None:
    """Send an automod log embed to the support server log channel."""
    try:
        ch = bot.get_channel(LOG_AUTOMOD_CHANNEL_ID)
        if ch is None:
            ch = await bot.fetch_channel(LOG_AUTOMOD_CHANNEL_ID)
        if ch is None:
            return

        guild_info = f"{guild.name} (`{guild.id}`)" if guild else "unknown"
        preview = content[:300] + ("…" if len(content) > 300 else "")

        embed = discord.Embed(title="🛡️ Automod Triggered", colour=0xF05B5B)
        embed.add_field(name="Server",  value=guild_info, inline=True)
        embed.add_field(name="Context", value=context,    inline=True)
        embed.add_field(name="Reason",  value=reason,     inline=False)
        embed.add_field(name="Content", value=f"```\n{preview}\n```", inline=False)
        embed.set_footer(text=f"{BOT_NAME} Automod")
        await ch.send(embed=embed)
    except Exception as ex:
        print(f"[{BOT_NAME}] Automod log failed: {ex}")


# ── Ensure tables ─────────────────────────────────────────────────────────────

async def _ensure_tables() -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS automod_global (
                id   SERIAL PRIMARY KEY,
                word TEXT NOT NULL UNIQUE
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS automod_domains (
                id     SERIAL PRIMARY KEY,
                domain TEXT NOT NULL UNIQUE
            )
        """)


# ── Cog ───────────────────────────────────────────────────────────────────────

class Automod(commands.Cog):

    def __init__(self, bot: discord.Bot):
        self.bot = bot

    async def cog_load(self):
        await _ensure_tables()
        print(f"[{BOT_NAME}] Automod ready")


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Automod(bot))