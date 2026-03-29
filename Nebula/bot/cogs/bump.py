"""
cogs/bump.py -- Nebula by Server Builders
Bump system: /bump, /bump_setup, /bump_check, /bump_leaderboard
"""

from __future__ import annotations

import asyncio
import datetime

import discord
from discord.ext import commands, tasks
from colorama import Fore

from core import (
    Colour, base_embed, success_embed, error_embed, brand_footer,
    is_admin, not_blacklisted, MILESTONE_THRESHOLDS,
    LOG_REPORT_CHANNEL_ID,
)
from db import db_is_premium, db_server_exists, db_sync_guild, get_pool
from cogs.automod import check_content, log_automod_trigger


# ── Report helper (shared across cogs that need it) ──────────────────────────

async def _send_report(interaction: discord.Interaction, server_id: str, server_name: str, source: str) -> None:
    """Send a report to the dev report channel and acknowledge the reporter."""
    try:
        bot = interaction.client
        ch  = bot.get_channel(LOG_REPORT_CHANNEL_ID) or await bot.fetch_channel(LOG_REPORT_CHANNEL_ID)
        embed = discord.Embed(
            title="🚩 Server Report",
            color=0xF05B5B,
        )
        embed.add_field(name="Server",    value=f"{server_name} (`{server_id}`)", inline=False)
        embed.add_field(name="Source",    value=source,                            inline=True)
        embed.add_field(name="Reporter",  value=f"{interaction.user} (`{interaction.user.id}`)", inline=True)
        embed.add_field(name="Guild",     value=f"{interaction.guild.name if interaction.guild else 'DM'}", inline=True)
        embed.timestamp = discord.utils.utcnow()
        await ch.send(embed=embed)
    except Exception as e:
        print(f"[Nebula] Failed to send report: {e}")
    await interaction.response.send_message(
        "✅ Report submitted — our team will review this server.",
        ephemeral=True,
    )


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _ensure_bump_tables() -> None:
    """Create bump tables if they don't exist yet."""
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bump_servers (
                server_id       TEXT PRIMARY KEY,
                server_name     TEXT NOT NULL DEFAULT '',
                bump_count      INTEGER NOT NULL DEFAULT 0,
                last_bump       TIMESTAMPTZ,
                reminder_role   BIGINT,
                reminded        BOOLEAN NOT NULL DEFAULT FALSE
            )
        """)


async def _get_bump(server_id: str) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as db:
        row = await db.fetchrow("SELECT * FROM bump_servers WHERE server_id = $1", server_id)
        return dict(row) if row else None


async def _ensure_bump(server_id: str, server_name: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            INSERT INTO bump_servers (server_id, server_name)
            VALUES ($1, $2)
            ON CONFLICT (server_id) DO UPDATE SET server_name = EXCLUDED.server_name
        """, server_id, server_name)


async def _do_bump(server_id: str, server_name: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            INSERT INTO bump_servers (server_id, server_name, bump_count, last_bump, reminded)
            VALUES ($1, $2, 1, NOW(), FALSE)
            ON CONFLICT (server_id) DO UPDATE SET
                server_name = EXCLUDED.server_name,
                bump_count  = bump_servers.bump_count + 1,
                last_bump   = NOW(),
                reminded    = FALSE
        """, server_id, server_name)


async def _set_reminder_role(server_id: str, role_id: int) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            INSERT INTO bump_servers (server_id, reminder_role)
            VALUES ($1, $2)
            ON CONFLICT (server_id) DO UPDATE SET reminder_role = EXCLUDED.reminder_role
        """, server_id, role_id)


async def _get_leaderboard(limit: int = 10) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as db:
        rows = await db.fetch("""
            SELECT server_id, server_name, bump_count, last_bump
            FROM bump_servers
            WHERE bump_count > 0
            ORDER BY bump_count DESC
            LIMIT $1
        """, limit)
        return [dict(r) for r in rows]


async def _get_pending_reminders(free_seconds: int, premium_seconds: int) -> list[dict]:
    """Return servers whose cooldown has expired and haven't been reminded yet."""
    pool = await get_pool()
    async with pool.acquire() as db:
        rows = await db.fetch("""
            SELECT b.server_id, b.reminder_role, b.last_bump
            FROM bump_servers b
            WHERE b.reminded = FALSE
              AND b.last_bump IS NOT NULL
              AND b.reminder_role IS NOT NULL
        """)
        return [dict(r) for r in rows]


async def _mark_reminded(server_id: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute(
            "UPDATE bump_servers SET reminded = TRUE WHERE server_id = $1",
            server_id
        )


# ── Cooldown helpers ──────────────────────────────────────────────────────────

FREE_COOLDOWN      = datetime.timedelta(hours=2)
PREMIUM_COOLDOWN   = datetime.timedelta(hours=1)
BROADCAST_COOLDOWN = datetime.timedelta(minutes=30)  # max 1 broadcast per channel per 30min

# In-memory: {channel_id: last_sent_datetime}
_broadcast_sent: dict[int, datetime.datetime] = {}


def _broadcast_ready(channel_id: int) -> bool:
    last = _broadcast_sent.get(channel_id)
    if last is None:
        return True
    return (datetime.datetime.utcnow() - last) >= BROADCAST_COOLDOWN


def _mark_broadcast(channel_id: int) -> None:
    _broadcast_sent[channel_id] = datetime.datetime.utcnow()


def _cooldown_remaining(last_bump: datetime.datetime, is_prem: bool) -> datetime.timedelta | None:
    """Return remaining cooldown timedelta, or None if ready."""
    if last_bump is None:
        return None
    cooldown = PREMIUM_COOLDOWN if is_prem else FREE_COOLDOWN
    now       = datetime.datetime.now(datetime.timezone.utc)
    if last_bump.tzinfo is None:
        last_bump = last_bump.replace(tzinfo=datetime.timezone.utc)
    elapsed   = now - last_bump
    remaining = cooldown - elapsed
    return remaining if remaining.total_seconds() > 0 else None


def _fmt_duration(td: datetime.timedelta) -> str:
    total   = int(td.total_seconds())
    minutes = total // 60
    seconds = total % 60
    if minutes >= 60:
        hours   = minutes // 60
        minutes = minutes % 60
        return f"{hours}h {minutes}m"
    return f"{minutes}m {seconds}s"


# ── Cog ───────────────────────────────────────────────────────────────────────

class Bump(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    async def cog_load(self):
        self._reminder_loop.start()

    def cog_unload(self):
        self._reminder_loop.cancel()

    # -- /bump ----------------------------------------------------------------

    @discord.slash_command(name="bump", description="Bump your server to the top of the Nebula network!")
    @not_blacklisted()
    async def bump(self, ctx: discord.ApplicationContext) -> None:
        if ctx.guild is None:
            await ctx.respond("This command must be used inside a server.", ephemeral=True)
            return

        sid = str(ctx.guild.id)

        if not await db_server_exists(sid):
            await ctx.respond(
                embed=error_embed(
                    "Not Set Up",
                    "Your server hasn't been set up with Nebula yet.\nRun `/setup` first — it only takes 2 minutes!",
                ),
                ephemeral=True,
            )
            return

        is_prem = await db_is_premium(sid)
        data    = await _get_bump(sid)

        # Check cooldown (bypassed for dev)
        last_bump = data["last_bump"] if data else None
        import core as _core
        if ctx.author.id in _core.ALLOWED_USER_IDS and _core.DEV_NO_COOLDOWN:
            remaining = None
        else:
            remaining = _cooldown_remaining(last_bump, is_prem)

        if remaining:
            cooldown_str = "1 hour" if is_prem else "2 hours"
            embed = error_embed(
                "Cooldown Active",
                f"You can bump again in **{_fmt_duration(remaining)}**.\n\n"
                f"Bump cooldown: **{cooldown_str}**"
                + (" (Premium)" if is_prem else " — upgrade to Premium for 1hr cooldown!"),
            )
            await ctx.respond(embed=embed, ephemeral=True)
            return

        # Do the bump
        await _do_bump(sid, ctx.guild.name)
        await db_sync_guild(ctx.guild)
        data      = await _get_bump(sid)
        new_count = data["bump_count"]

        # Confirmation embed in the bumped server
        cooldown_str = "1 hour" if is_prem else "2 hours"
        confirm_embed = discord.Embed(
            title="🚀  Server Bumped!",
            description=(
                f"**{ctx.guild.name}** has been bumped to the top of the Nebula network!\n\n"
                f"Your server is now being broadcast to all other Nebula servers.\n"
                f"Bumped by: {ctx.author.mention}"
            ),
            color=Colour.BLUE,
        )
        if ctx.guild.icon:
            confirm_embed.set_thumbnail(url=ctx.guild.icon.url)
        confirm_embed.add_field(name="Next Bump", value=f"Available in **{cooldown_str}**" + (" ⭐" if is_prem else ""), inline=True)
        confirm_embed.add_field(name="Total Bumps", value=f"`{new_count:,}`", inline=True)
        confirm_embed.set_footer(text=brand_footer("Bump System"))
        await ctx.respond(embed=confirm_embed)

        # Milestone check
        milestones = [10, 50, 100, 500, 1000]
        if new_count in milestones:
            await ctx.send(embed=base_embed(
                f"🎉  {new_count} Bumps!",
                f"**{ctx.guild.name}** just hit **{new_count:,} total bumps** on Nebula! Amazing dedication! 🚀",
                Colour.GOLD,
            ))

        # Broadcast to all other servers' bump channels
        pool = await get_pool()
        async with pool.acquire() as db:
            server_info = await db.fetchrow("SELECT * FROM servers WHERE server_id = $1", sid)
            bump_targets = await db.fetch(
                "SELECT ss.server_id, ss.bump_channel_id FROM server_setup ss WHERE ss.bump_channel_id IS NOT NULL AND ss.server_id != $1",
                sid
            )

        if server_info and bump_targets:
            # ── Automod: check description + invite link ──────────────────
            bump_text = " ".join(filter(None, [
                server_info.get("description") or "",
                server_info.get("short_description") or "",
                server_info.get("invite_link") or "",
            ]))
            _am_reason = await check_content(bump_text)
            if _am_reason:
                await log_automod_trigger(self.bot, ctx.guild, "bump broadcast", bump_text, _am_reason)
                await ctx.send(embed=error_embed(
                    "Bump Blocked by Automod",
                    f"Your bump was blocked: **{_am_reason}**\n\nUpdate your server description or invite link to resolve this.",
                ), delete_after=30)
                return

            size_labels = {"small": "🌱 Small", "medium": "🌿 Medium", "large": "🌳 Large", "mega": "🏔️ Mega"}
            size_label  = size_labels.get(server_info["size_tier"], server_info["size_tier"])
            niche_cap   = (server_info["niche"] or "other").capitalize()
            long_desc   = server_info.get("description") or server_info.get("short_description") or "No description provided."
            member_count = server_info.get("member_count") or ctx.guild.member_count or 0
            icon_url    = server_info.get("icon_url") or (str(ctx.guild.icon.url) if ctx.guild.icon else None)

            broadcast_embed = discord.Embed(
                title=f"🚀  {server_info['name']} just got bumped!",
                description=long_desc[:1000],
                color=Colour.BLUE,
            )
            if icon_url:
                broadcast_embed.set_thumbnail(url=icon_url)
            broadcast_embed.add_field(name="Niche",    value=f"**{niche_cap}**",                  inline=True)
            broadcast_embed.add_field(name="Size",     value=f"**{size_label}**",                 inline=True)
            broadcast_embed.add_field(name="Members",  value=f"**{member_count:,}**",             inline=True)
            broadcast_embed.add_field(name="Bumps",    value=f"**{new_count:,}** total bumps",    inline=True)
            if is_prem:
                broadcast_embed.add_field(name="⭐ Premium", value="Verified Premium server", inline=True)
            broadcast_embed.set_footer(text=brand_footer("Bump Network"))

            invite_link = server_info.get("invite_link", "")

            class BumpView(discord.ui.View):
                def __init__(self, srv_id, srv_name, inv):
                    super().__init__(timeout=None)
                    if inv:
                        self.add_item(discord.ui.Button(label="Join Server", url=inv, style=discord.ButtonStyle.link, emoji="🔗"))
                    self.srv_id   = srv_id
                    self.srv_name = srv_name

                @discord.ui.button(label="Report", style=discord.ButtonStyle.danger, emoji="🚩")
                async def report_btn(self, button, interaction):
                    await _send_report(interaction, self.srv_id, self.srv_name, "bump_channel")

            view = BumpView(sid, server_info["name"], invite_link)

            sent, failed, skipped = 0, 0, 0
            for target in bump_targets:
                ch_id = int(target["bump_channel_id"])
                if not _broadcast_ready(ch_id):
                    skipped += 1
                    continue
                try:
                    ch = self.bot.get_channel(ch_id) or await self.bot.fetch_channel(ch_id)
                    await ch.send(embed=broadcast_embed, view=view)
                    _mark_broadcast(ch_id)
                    sent += 1
                    await asyncio.sleep(0.5)  # gentle rate limit between sends
                except Exception as e:
                    failed += 1
                    print(Fore.YELLOW + f"[Nebula] Bump broadcast failed for {target['server_id']}: {e}")

            print(Fore.GREEN + f"[Nebula] Bump broadcast: {sent} sent, {failed} failed, {skipped} on cooldown")

    # -- /bump_check ----------------------------------------------------------

    @discord.slash_command(name="bump_check", description="Check when you can next bump your server")
    async def bump_check(self, ctx: discord.ApplicationContext) -> None:
        if ctx.guild is None:
            await ctx.respond("This command must be used inside a server.", ephemeral=True)
            return

        sid     = str(ctx.guild.id)
        is_prem = await db_is_premium(sid)
        data    = await _get_bump(sid)

        if not data or not data.get("last_bump"):
            await ctx.respond(
                embed=base_embed(
                    "Ready to Bump!",
                    "Your server hasn't been bumped yet. Run `/bump` to get started!",
                    Colour.GREEN,
                ),
                ephemeral=True,
            )
            return

        remaining = _cooldown_remaining(data["last_bump"], is_prem)
        bump_count = data.get("bump_count", 0)

        if remaining is None:
            embed = base_embed("✅  Ready to Bump!", f"Your cooldown is up — run `/bump` now!\n\nTotal bumps: **{bump_count:,}**", Colour.GREEN)
        else:
            cooldown_label = "1 hour (Premium)" if is_prem else "2 hours"
            embed = base_embed(
                "⏳  Cooldown Active",
                f"Next bump available in **{_fmt_duration(remaining)}**\n\n"
                f"Cooldown: **{cooldown_label}**\n"
                f"Total bumps: **{bump_count:,}**",
                Colour.GOLD,
            )
            if not is_prem:
                embed.add_field(
                    name="⭐ Premium",
                    value="Upgrade to Premium to halve your cooldown to **1 hour**!",
                    inline=False,
                )

        embed.set_footer(text=brand_footer("Bump System"))
        await ctx.respond(embed=embed, ephemeral=True)

    # -- /bump_leaderboard ----------------------------------------------------

    @discord.slash_command(name="bump_leaderboard", description="Top 10 most bumped servers in the Nebula network")
    async def bump_leaderboard(self, ctx: discord.ApplicationContext) -> None:
        rows = await _get_leaderboard(10)

        if not rows:
            await ctx.respond(
                embed=error_embed("No Data", "No servers have bumped yet. Be the first with `/bump`!"),
                ephemeral=True,
            )
            return

        medals = ["🥇", "🥈", "🥉"]
        lines  = []
        for i, row in enumerate(rows):
            medal = medals[i] if i < 3 else f"`#{i+1}`"
            name  = row.get("server_name") or f"Server {row['server_id']}"
            count = row.get("bump_count", 0)
            lines.append(f"{medal}  **{name}** — {count:,} bumps")

        embed = base_embed(
            "🏆  Bump Leaderboard",
            "\n".join(lines),
            Colour.GOLD,
        )
        embed.set_footer(text=brand_footer("Top 10 Most Bumped"))
        await ctx.respond(embed=embed)

    # -- Background: reminder loop --------------------------------------------

    @tasks.loop(minutes=1)
    async def _reminder_loop(self) -> None:
        try:
            rows = await _get_pending_reminders(
                int(FREE_COOLDOWN.total_seconds()),
                int(PREMIUM_COOLDOWN.total_seconds()),
            )
        except Exception:
            return

        for row in rows:
            sid         = row["server_id"]
            role_id     = row["reminder_role"]
            last_bump   = row["last_bump"]
            is_prem     = await db_is_premium(sid)
            remaining   = _cooldown_remaining(last_bump, is_prem)

            if remaining is not None:
                continue  # Still on cooldown

            guild = self.bot.get_guild(int(sid))
            if not guild:
                continue

            role = guild.get_role(role_id)
            if not role:
                continue

            # Find a channel we can send in
            channel = None
            for ch in guild.text_channels:
                perms = ch.permissions_for(guild.me)
                if perms.send_messages and perms.view_channel:
                    channel = ch
                    break

            if not channel:
                continue

            try:
                embed = base_embed(
                    "🚀  Time to Bump!",
                    f"Your bump cooldown is up — run `/bump` to get back to the top of the Nebula network!",
                    Colour.BLUE,
                )
                embed.set_footer(text=brand_footer("Bump Reminder"))
                await channel.send(content=role.mention, embed=embed)
                await _mark_reminded(sid)
            except Exception:
                pass

            await asyncio.sleep(0.5)

    @_reminder_loop.before_loop
    async def before_reminder(self):
        await self.bot.wait_until_ready()
        await _ensure_bump_tables()


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Bump(bot))