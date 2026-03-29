"""
core.py -- Nebula by Server Builders
Brand constants, command checks, embed factories.
All data access is handled by db.py -- no JSON here.
"""

from __future__ import annotations

import discord
from discord.ext import commands

# =============================================
# Brand & Colours
# =============================================

class Colour:
    BLUE  = 0x5B6CF0
    DARK  = 0x1E1F2E
    GREEN = 0x43E97B
    RED   = 0xF05B5B
    GOLD  = 0xFFD166
    WHITE = 0xFFFFFF

TAGLINE   = "Build. Connect. Grow."
BOT_NAME  = "Nebula"
BRAND_URL = "https://serverbuilders.gg"

def brand_footer(extra: str = "") -> str:
    base = f"Nebula by Server Builders  ·  {TAGLINE}"
    return f"{base}  ·  {extra}" if extra else base

# =============================================
# Developer / config constants
# =============================================

ALLOWED_USER_IDS: list[int] = [1239115987467505665]

# Set to True via /cooldown_toggle — disables all cooldowns for dev user only
DEV_NO_COOLDOWN: bool = False

SUPPORT_SERVER_ID  : int = 1479575923215958187
SUPPORT_CATEGORY_ID: int = 1479967154928353301
SUPPORT_INVITE     : str = "https://discord.gg/mgSGZJM6yA"

LOG_ADD_CHANNEL_ID      : int = 1479967189430697995
LOG_LEFT_CHANNEL_ID     : int = 1479967210356211976
LOG_BLACKLIST_CHANNEL_ID: int = 1479967343697334384
LOG_REPORT_CHANNEL_ID   : int = 1479967372818387175
LOG_AUTOMOD_CHANNEL_ID  : int = 1480548341447397497  # TODO: replace with real automod log channel ID

MILESTONE_THRESHOLDS: list[int] = [
    100, 250, 500, 1_000, 5_000, 10_000, 25_000, 50_000, 100_000
]

NICHES = [
    "gaming", "music", "art", "anime", "tech", "crypto",
    "sports", "education", "business", "lifestyle",
    "entertainment", "community", "coding", "other",
]

COLLAB_TYPES = ["Event", "Shoutout", "Giveaway", "Partnership", "Other"]

# =============================================
# Stats / scoring helpers  (all async -- call with await)
# =============================================

async def compute_score(server_id: str) -> float:
    """Weighted growth score used for discovery ranking."""
    from db import db_get_weekly_stats
    weekly = await db_get_weekly_stats(server_id)
    if not weekly:
        return 0.0
    days      = len(weekly)
    avg_joins = sum(d.get("joins", 0)       for d in weekly) / days
    avg_leave = sum(d.get("leaves", 0)      for d in weekly) / days
    avg_ret   = sum(d.get("retention", 0.0) for d in weekly) / days / 100.0
    return (avg_joins - avg_leave) + (avg_ret * 10.0)


async def compute_engagement_score(server_id: str) -> int:
    """0-100 engagement score for premium dashboard."""
    from db import db_get_weekly_stats
    weekly = await db_get_weekly_stats(server_id)
    if not weekly:
        return 0
    days       = len(weekly)
    avg_joins  = sum(d.get("joins", 0)       for d in weekly) / days
    avg_leaves = sum(d.get("leaves", 0)      for d in weekly) / days
    avg_ret    = sum(d.get("retention", 0.0) for d in weekly) / days

    net_growth  = min(40, int(avg_joins * 2))
    retention_s = int(avg_ret * 0.4)
    stability   = max(0, 20 - int(avg_leaves))
    return min(100, net_growth + retention_s + stability)


async def churn_risk(server_id: str) -> bool:
    """Flag if retention has been below 40% for 3+ consecutive days."""
    from db import db_get_weekly_stats
    weekly = await db_get_weekly_stats(server_id)
    if len(weekly) < 3:
        return False
    return all(d.get("retention", 100.0) < 40.0 for d in weekly[-3:])


# =============================================
# Command checks
# =============================================

def is_dev():
    async def predicate(ctx: discord.ApplicationContext) -> bool:
        if ctx.author.id in ALLOWED_USER_IDS:
            return True
        await ctx.respond(
            embed=error_embed("Dev Only", "This command is restricted to Nebula developers."),
            ephemeral=True,
        )
        return False
    return commands.check(predicate)


def is_admin():
    async def predicate(ctx: discord.ApplicationContext) -> bool:
        if ctx.author.id in ALLOWED_USER_IDS:
            return True
        if ctx.guild and ctx.author.guild_permissions.administrator:
            return True
        await ctx.respond(
            embed=error_embed("No Permission", "You need Administrator permissions to use this command."),
            ephemeral=True,
        )
        return False
    return commands.check(predicate)


def requires_premium():
    async def predicate(ctx: discord.ApplicationContext) -> bool:
        from db import db_is_premium
        if ctx.guild and await db_is_premium(str(ctx.guild.id)):
            return True
        await ctx.respond(embed=premium_prompt_embed(), ephemeral=True)
        return False
    return commands.check(predicate)


def not_blacklisted():
    async def predicate(ctx: discord.ApplicationContext) -> bool:
        from db import db_is_server_blacklisted, db_is_user_blacklisted
        if ctx.guild and await db_is_server_blacklisted(str(ctx.guild.id)):
            await ctx.respond(
                embed=error_embed("Blacklisted", "This server is blacklisted from using Nebula."),
                ephemeral=True,
            )
            return False
        if await db_is_user_blacklisted(str(ctx.author.id)):
            await ctx.respond(
                embed=error_embed("Blacklisted", "Your account is blacklisted from using Nebula."),
                ephemeral=True,
            )
            return False
        return True
    return commands.check(predicate)


# =============================================
# Embed factories
# =============================================

def base_embed(title: str, description: str = "", color: int = Colour.BLUE) -> discord.Embed:
    e = discord.Embed(title=title, description=description, color=color)
    e.set_footer(text=brand_footer())
    return e


def success_embed(title: str, description: str = "") -> discord.Embed:
    return base_embed(f"✅  {title}", description, Colour.GREEN)


def error_embed(title: str, description: str = "") -> discord.Embed:
    return base_embed(f"❌  {title}", description, Colour.RED)


def premium_prompt_embed() -> discord.Embed:
    e = base_embed(
        "⭐  Nebula Premium",
        (
            "This feature is available to **Nebula Premium** servers.\n\n"
            "Premium unlocks:\n"
            "— Full 7-day health dashboard with charts\n"
            "— Engagement score & churn risk alerts\n"
            "— Cross-server collab requests\n"
            "— Member milestone celebrations\n"
            "— Weekly insight digests\n\n"
            f"Interested? Join our support server: {SUPPORT_INVITE}"
        ),
        Colour.GOLD,
    )
    e.set_footer(text=brand_footer("Nebula Premium"))
    return e