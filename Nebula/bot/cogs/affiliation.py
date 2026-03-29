"""
cogs/affiliation.py -- Nebula by Server Builders
Community Discovery system (formerly DM Affiliation):
- Every 24hrs, selects 5 random listed+opted-in servers as "promoted"
- When a new member joins a server with affiliation_enabled, DMs them a consent embed
- Consent → edits message with 5 promoted server invite links + niche preference buttons
- Decline → edits message with a polite dismissal
- Tracks niche clicks to improve future recommendations
"""

from __future__ import annotations

import random
import datetime

import discord
from discord.ext import commands, tasks
from discord.ui import View, button
from discord import ButtonStyle

from core import Colour, base_embed, brand_footer, BOT_NAME
from db import get_pool


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _get_affiliation_enabled_servers() -> list[dict]:
    """Servers that have opted into DM affiliation AND are publicly listed."""
    pool = await get_pool()
    async with pool.acquire() as db:
        rows = await db.fetch("""
            SELECT s.server_id, s.name, s.invite_link, s.niche
            FROM servers s
            JOIN server_setup ss ON ss.server_id = s.server_id
            WHERE ss.affiliation_enabled = TRUE
              AND ss.listed = TRUE
              AND s.invite_link IS NOT NULL
        """)
    return [dict(r) for r in rows]


async def _get_promoted_servers() -> list[dict]:
    """Get current promoted servers from cache table."""
    pool = await get_pool()
    async with pool.acquire() as db:
        rows = await db.fetch("""
            SELECT s.server_id, s.name, s.invite_link, s.niche
            FROM affiliation_promoted ap
            JOIN servers s ON s.server_id = ap.server_id
        """)
    return [dict(r) for r in rows]


async def _refresh_promoted_servers(eligible: list[dict]) -> list[dict]:
    """Pick 5 random servers and store them as this cycle's promoted set."""
    pool  = await get_pool()
    picks = random.sample(eligible, min(5, len(eligible)))
    async with pool.acquire() as db:
        await db.execute("DELETE FROM affiliation_promoted")
        for p in picks:
            await db.execute(
                "INSERT INTO affiliation_promoted (server_id) VALUES ($1)", p["server_id"]
            )
    return picks


async def _ensure_affiliation_tables() -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS affiliation_promoted (
                server_id   TEXT PRIMARY KEY,
                set_at      TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS niche_preferences (
                user_id     TEXT NOT NULL,
                niche       TEXT NOT NULL,
                clicks      INTEGER NOT NULL DEFAULT 1,
                last_click  TIMESTAMPTZ DEFAULT NOW(),
                PRIMARY KEY (user_id, niche)
            )
        """)


async def _record_niche_click(user_id: str, niche: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            INSERT INTO niche_preferences (user_id, niche, clicks, last_click)
            VALUES ($1, $2, 1, NOW())
            ON CONFLICT (user_id, niche) DO UPDATE
                SET clicks = niche_preferences.clicks + 1, last_click = NOW()
        """, user_id, niche)


async def _is_affiliation_enabled(server_id: str) -> bool:
    pool = await get_pool()
    async with pool.acquire() as db:
        row = await db.fetchrow(
            "SELECT affiliation_enabled FROM server_setup WHERE server_id = $1", server_id
        )
    return bool(row and row["affiliation_enabled"])


# ── Consent UI ────────────────────────────────────────────────────────────────

class ConsentView(View):
    def __init__(self, member: discord.Member, promoted: list[dict]):
        super().__init__(timeout=86400)  # 24hr timeout
        self.member   = member
        self.promoted = promoted

    @button(label="Yes, show me communities!", style=ButtonStyle.success, emoji="✅")
    async def consent(self, _btn, interaction: discord.Interaction):
        if interaction.user.id != self.member.id:
            return
        self.stop()

        lines = "\n".join(
            f"**{p['name']}** — {p['niche'].title() if p.get('niche') else 'Community'}\n{p['invite_link']}"
            for p in self.promoted
        )

        embed = base_embed(
            "🌌  Community Discovery",
            f"Here are some active communities you might enjoy:\n\n{lines}\n\n"
            "If you have any questions about any of these servers, feel free to reach out to their communities. Enjoy! 🚀",
            Colour.BLUE,
        )
        embed.set_footer(text=brand_footer("Community Discovery · Consent given"))

        # Niche preference buttons
        niche_view = View(timeout=300)
        niches_present = list({p["niche"] for p in self.promoted if p.get("niche")})
        for niche in niches_present[:5]:
            niche_view.add_item(NicheButton(niche, str(interaction.user.id)))
        niche_view.add_item(ReportButton(self.promoted[0]["server_id"], self.promoted[0]["name"]))

        # Ask about niche interest below the servers
        embed.add_field(name="📊 What interests you?", value="Click any niche below to help us improve your future recommendations.", inline=False)

        report_view = View(timeout=None)
        for p in self.promoted:
            report_view.add_item(ReportButton(p["server_id"], p["name"]))

        await interaction.response.edit_message(embed=embed, view=niche_view)

    @button(label="No thanks", style=ButtonStyle.secondary, emoji="❌")
    async def decline(self, _btn, interaction: discord.Interaction):
        if interaction.user.id != self.member.id:
            return
        self.stop()
        embed = base_embed(
            "No worries!",
            "You won't receive any community recommendations from Nebula.\n\n"
            "You can always explore servers yourself at [serverbuilders.gg/listing](https://serverbuilders.gg/listing).",
            Colour.DARK,
        )
        embed.set_footer(text=brand_footer("Community Discovery"))
        await interaction.response.edit_message(embed=embed, view=None)

    async def on_timeout(self):
        pass


class NicheButton(discord.ui.Button):
    def __init__(self, niche: str, user_id: str):
        emoji_map = {"gaming":"🎮","music":"🎵","art":"🎨","anime":"⛩️","tech":"💻","crypto":"🪙","sports":"⚽","education":"📚","community":"👥","other":"🌐"}
        super().__init__(label=niche.capitalize(), style=discord.ButtonStyle.secondary, emoji=emoji_map.get(niche,"🌐"))
        self.niche   = niche
        self.user_id = user_id

    async def callback(self, interaction: discord.Interaction):
        await _record_niche_click(self.user_id, self.niche)
        await interaction.response.send_message(f"✅ Got it! We'll show you more **{self.niche}** communities in future.", ephemeral=True)


class ReportButton(discord.ui.Button):
    def __init__(self, server_id: str, server_name: str):
        super().__init__(label=f"Report {server_name[:20]}", style=discord.ButtonStyle.danger, emoji="🚩")
        self.server_id   = server_id
        self.server_name = server_name

    async def callback(self, interaction: discord.Interaction):
        from cogs.bump import _send_report
        await _send_report(interaction, self.server_id, self.server_name, "dm_affiliation")


# ── Cog ───────────────────────────────────────────────────────────────────────

class Affiliation(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot      = bot
        self.promoted: list[dict] = []

    def cog_unload(self):
        self._refresh_loop.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        await _ensure_affiliation_tables()
        # Load existing promoted servers on startup
        self.promoted = await _get_promoted_servers()
        if not self._refresh_loop.is_running():
            self._refresh_loop.start()

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return

        sid = str(member.guild.id)
        if not await _is_affiliation_enabled(sid):
            return

        if not self.promoted:
            return

        # Don't recommend servers from the same guild
        eligible = [p for p in self.promoted if p["server_id"] != sid]
        if not eligible:
            return

        consent_embed = base_embed(
            f"🌌  Welcome to {member.guild.name}!",
            "Want to discover other active Discord communities?\n\n"
            "Nebula's **Community Discovery** can show you servers you might love — "
            "selected from our growing network. Completely optional, one-time only.",
            Colour.BLUE,
        )
        consent_embed.set_footer(text=brand_footer("Community Discovery · Powered by Nebula"))

        try:
            await member.send(embed=consent_embed, view=ConsentView(member, eligible[:5]))
        except discord.Forbidden:
            pass  # Member has DMs closed — silently skip
        except Exception as e:
            print(f"[{BOT_NAME}] Affiliation DM failed for {member.id}: {e}")

    # ── 24hr refresh loop ────────────────────────────────────────────────────

    @tasks.loop(hours=24)
    async def _refresh_loop(self) -> None:
        eligible = await _get_affiliation_enabled_servers()
        if not eligible:
            self.promoted = []
            return
        self.promoted = await _refresh_promoted_servers(eligible)
        names = ", ".join(p["name"] for p in self.promoted)
        print(f"[{BOT_NAME}] Affiliation: refreshed promoted servers → {names}")

    @_refresh_loop.before_loop
    async def before_refresh(self):
        await self.bot.wait_until_ready()
        # Also do an immediate refresh if promoted list is empty
        if not self.promoted:
            eligible = await _get_affiliation_enabled_servers()
            if eligible:
                self.promoted = await _refresh_promoted_servers(eligible)


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Affiliation(bot))