"""
cogs/discovery.py -- Nebula by Server Builders
/discover — pulls ranking from listing site data (bump count + health score)
"""

from __future__ import annotations

import discord
from discord.ext import commands
from discord.ui import View, button, Select
from discord import ButtonStyle, SelectOption

from core import (
    Colour, base_embed, error_embed, brand_footer,
    compute_score, not_blacklisted, NICHES,
)
from db import db_is_premium, get_pool


# ── Listing data fetch ────────────────────────────────────────────────────────

async def _get_listed_servers(niche: str | None, exclude_id: str) -> list[dict]:
    """
    Fetch servers from the listing, joined with bump counts.
    Ranked by: premium > bump_count > health score.
    Only returns servers that are listed=TRUE in server_setup.
    """
    pool = await get_pool()
    async with pool.acquire() as db:
        if niche:
            rows = await db.fetch("""
                SELECT
                    s.server_id, s.name, s.description, s.invite_link,
                    s.niche, s.size_tier,
                    COALESCE(b.bump_count, 0) AS bump_count,
                    COALESCE(ss.listed, FALSE) AS listed
                FROM servers s
                LEFT JOIN bump_servers b  ON b.server_id = s.server_id
                LEFT JOIN server_setup ss ON ss.server_id = s.server_id
                WHERE s.niche = $1
                  AND s.server_id != $2
                  AND COALESCE(ss.listed, TRUE) = TRUE
                ORDER BY COALESCE(b.bump_count, 0) DESC
                LIMIT 50
            """, niche, exclude_id)
        else:
            rows = await db.fetch("""
                SELECT
                    s.server_id, s.name, s.description, s.invite_link,
                    s.niche, s.size_tier,
                    COALESCE(b.bump_count, 0) AS bump_count,
                    COALESCE(ss.listed, FALSE) AS listed
                FROM servers s
                LEFT JOIN bump_servers b  ON b.server_id = s.server_id
                LEFT JOIN server_setup ss ON ss.server_id = s.server_id
                WHERE s.server_id != $1
                  AND COALESCE(ss.listed, TRUE) = TRUE
                ORDER BY COALESCE(b.bump_count, 0) DESC
                LIMIT 50
            """, exclude_id)

    results = []
    for r in rows:
        sid     = r["server_id"]
        premium = await db_is_premium(sid)
        score   = await compute_score(sid)
        results.append({
            "id":          sid,
            "name":        r["name"] or "Unknown Server",
            "description": r["description"] or "*No description provided.*",
            "invite":      r["invite_link"] or "",
            "niche":       r["niche"] or "other",
            "size_tier":   r["size_tier"] or "--",
            "bump_count":  r["bump_count"],
            "premium":     premium,
            "score":       score,
        })

    # Sort: premium first, then bump count, then score
    results.sort(key=lambda x: (x["premium"], x["bump_count"], x["score"]), reverse=True)
    return results


# ── Embed builder ─────────────────────────────────────────────────────────────

def _build_page_embed(candidates: list[dict], page: int, niche: str | None, total_pages: int) -> discord.Embed:
    start   = page * 5
    chunk   = candidates[start : start + 5]
    title   = f"🔍  Discover  ·  {niche.title() if niche else 'All Niches'}"
    embed   = base_embed(
        title,
        f"Showing {len(chunk)} server{'s' if len(chunk) != 1 else ''} (page {page + 1}/{total_pages})\n"
        f"Ranked by bumps & engagement · [View full listing](https://serverbuilders.gg/listing)\n",
        Colour.BLUE,
    )
    for srv in chunk:
        badge      = "⭐ " if srv["premium"] else ""
        bump_str   = f"🚀 {srv['bump_count']:,} bumps  ·  " if srv["bump_count"] else ""
        invite_str = f"[Join Server]({srv['invite']})" if srv["invite"] else "*No invite set*"
        embed.add_field(
            name=f"{badge}{srv['name']}  ·  {srv['niche'].title()}",
            value=f"{srv['description']}\n{bump_str}**Tier:** {srv['size_tier'].title()}  ·  {invite_str}",
            inline=False,
        )
    embed.set_footer(text=brand_footer("Powered by Nebula Listing"))
    return embed


# ── Paginator view ────────────────────────────────────────────────────────────

class DiscoveryView(View):
    def __init__(self, candidates: list[dict], niche: str | None, author_id: int):
        super().__init__(timeout=180)
        self.candidates  = candidates
        self.niche       = niche
        self.author_id   = author_id
        self.page        = 0
        self.total_pages = max(1, -(-len(candidates) // 5))
        self.add_item(discord.ui.Button(
            label="🌐 Full Listing",
            style=ButtonStyle.link,
            url="https://serverbuilders.gg/listing",
            row=1,
        ))

    def _check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author_id

    def _current_embed(self) -> discord.Embed:
        return _build_page_embed(self.candidates, self.page, self.niche, self.total_pages)

    @button(label="◀", style=ButtonStyle.secondary)
    async def prev_page(self, _btn, interaction: discord.Interaction) -> None:
        if not self._check(interaction):
            await interaction.response.send_message("This isn't your session.", ephemeral=True)
            return
        if self.page > 0:
            self.page -= 1
        await interaction.response.edit_message(embed=self._current_embed(), view=self)

    @button(label="▶", style=ButtonStyle.secondary)
    async def next_page(self, _btn, interaction: discord.Interaction) -> None:
        if not self._check(interaction):
            await interaction.response.send_message("This isn't your session.", ephemeral=True)
            return
        if self.page < self.total_pages - 1:
            self.page += 1
        await interaction.response.edit_message(embed=self._current_embed(), view=self)



    @button(label="Close", style=ButtonStyle.danger)
    async def close(self, _btn, interaction: discord.Interaction) -> None:
        if not self._check(interaction):
            await interaction.response.send_message("This isn't your session.", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=base_embed("Discovery Closed", "Browse again any time with `/discover`.", Colour.DARK),
            view=None,
        )
        self.stop()


class NicheSelectView(View):
    def __init__(self, guild_id: str, author_id: int):
        super().__init__(timeout=120)
        self.guild_id  = guild_id
        self.author_id = author_id

        options = [SelectOption(label="All Niches", value="all", emoji="🌐")] + \
                  [SelectOption(label=n.title(), value=n) for n in NICHES]
        sel = Select(placeholder="Choose a niche to explore...", options=options)
        sel.callback = self._on_select
        self.add_item(sel)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("This isn't your session.", ephemeral=True)
            return

        val        = interaction.data["values"][0]
        niche      = None if val == "all" else val
        candidates = await _get_listed_servers(niche, self.guild_id)

        if not candidates:
            niche_label = niche.title() if niche else "any niche"
            await interaction.response.edit_message(
                embed=error_embed(
                    "No Servers Found",
                    f"No listed servers found for **{niche_label}** yet.\n"
                    f"[Browse the full listing](https://serverbuilders.gg/listing) or check back soon!",
                ),
                view=None,
            )
            return

        view  = DiscoveryView(candidates, niche, self.author_id)
        embed = _build_page_embed(candidates, 0, niche, view.total_pages)
        await interaction.response.edit_message(embed=embed, view=view)
        self.stop()


# ── Cog ───────────────────────────────────────────────────────────────────────

class Discovery(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    @discord.slash_command(name="discover", description="Browse servers listed on the Nebula network")
    @not_blacklisted()
    @discord.option("niche", description="Filter by niche (leave blank to choose)", choices=["all"] + NICHES, required=False, default=None)
    async def discover(self, ctx: discord.ApplicationContext, niche: str = None) -> None:
        if ctx.guild is None:
            await ctx.respond("This command must be used inside a server.", ephemeral=True)
            return

        guild_id   = str(ctx.guild.id)
        niche_val  = None if niche in (None, "all") else niche

        if niche:
            candidates = await _get_listed_servers(niche_val, guild_id)
            if not candidates:
                await ctx.respond(
                    embed=error_embed(
                        "No Servers Found",
                        f"No listed servers in **{niche.title()}** yet.\n"
                        f"[Browse the full listing](https://serverbuilders.gg/listing) or try another niche!",
                    ),
                    ephemeral=True,
                )
                return
            view  = DiscoveryView(candidates, niche_val, ctx.author.id)
            embed = _build_page_embed(candidates, 0, niche_val, view.total_pages)
            await ctx.respond(embed=embed, view=view, ephemeral=True)
        else:
            view = NicheSelectView(guild_id, ctx.author.id)
            await ctx.respond(
                embed=base_embed(
                    "🔍  Nebula Discovery",
                    "Pick a niche below to browse listed communities.\n"
                    "Results are ranked by bump count and engagement.\n\n"
                    f"[🌐 Browse full listing site](https://serverbuilders.gg/listing)",
                ),
                view=view,
                ephemeral=True,
            )


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Discovery(bot))