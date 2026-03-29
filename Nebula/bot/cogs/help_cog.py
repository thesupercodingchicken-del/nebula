"""
cogs/help_cog.py -- Nebula by Server Builders
/help -- categorised feature overview with dashboard & support links.
"""

from __future__ import annotations

import discord
from discord.ext import commands
from discord.ui import View, Select
from discord import SelectOption

from core import Colour, base_embed, brand_footer, SUPPORT_INVITE

DASHBOARD_URL = "https://serverbuilders.gg/dashboard"
LISTING_URL   = "https://serverbuilders.gg/listing"

# ── Categories ─────────────────────────────────────────────────────────────────

CATEGORIES = {
    "bump": {
        "label": "Bump System",
        "emoji": "🚀",
        "value": (
            "`/bump` — Bump your server to the top of the network\n"
            "`/bump_check` — Check your cooldown status\n"
            "`/bump_leaderboard` — Top 10 most bumped servers\n\n"
            "**Cooldown:** 2h free · 1h Premium · 30m Network\n"
            "Set a bump channel and reminder role on the **Dashboard**."
        ),
    },
    "discovery": {
        "label": "Discovery",
        "emoji": "🔍",
        "value": (
            "`/discover` — Browse listed servers by niche\n\n"
            "Servers also appear on the public listing site.\n"
            "Enable **Community Discovery** on the Dashboard to DM new members "
            "with server recommendations."
        ),
    },
    "growth": {
        "label": "Growth Stats",
        "emoji": "📊",
        "value": (
            "`/growth stats` — 30-day join/leave bar chart with daily averages, "
            "period totals, and stay rate\n\n"
            "Full analytics, engagement scores, and churn alerts are on the **Dashboard**."
        ),
    },
    "logging": {
        "label": "Server Logging",
        "emoji": "📋",
        "value": (
            "Nebula logs events silently to a channel you choose:\n\n"
            "📥 Joins · 📤 Leaves · 🔨 Bans · 🗑️ Deleted messages\n"
            "✏️ Edited messages · 🎭 Role changes · 📢 Channel changes\n\n"
            "Configure the log channel and toggle each type on the **Dashboard**."
        ),
    },
    "collabs": {
        "label": "Collabs",
        "emoji": "🤝",
        "value": (
            "Send and receive collaboration requests with other Nebula servers.\n\n"
            "Collab types: Events, Content, Partnerships, Giveaways, and more.\n"
            "Manage all requests from the **Dashboard**.\n\n"
            "Requires **Premium**."
        ),
    },
    "builder": {
        "label": "Server Builder",
        "emoji": "🏗️",
        "value": (
            "Design your server layout — categories, channels, and roles — "
            "using the visual builder on the **Dashboard**.\n\n"
            "Nebula applies your layout directly to your server in seconds."
        ),
    },
    "milestones": {
        "label": "Milestones",
        "emoji": "🎉",
        "value": (
            "Automatically celebrate member count milestones in your server.\n\n"
            "Set a milestone channel on the **Dashboard** and Nebula will post "
            "a celebration message at 100, 500, 1k, 5k, 10k members and more.\n\n"
            "Requires **Premium**."
        ),
    },
    "automod": {
        "label": "Automod",
        "emoji": "🛡️",
        "value": (
            "Nebula scans bump descriptions, collab messages, and listings "
            "against a global banned word and domain list.\n\n"
            "Content that triggers automod is blocked before it reaches the network.\n"
            "Manage the word and domain lists from the **Staff Dashboard**."
        ),
    },
}


# ── Embed builder ──────────────────────────────────────────────────────────────

def _build_embed(cat_key: str) -> discord.Embed:
    cat   = CATEGORIES[cat_key]
    embed = base_embed(
        f"{cat['emoji']}  {cat['label']}",
        cat["value"],
        Colour.BLUE,
    )
    embed.add_field(
        name="🔗  Links",
        value=(
            f"[Dashboard]({DASHBOARD_URL})  ·  "
            f"[Listing]({LISTING_URL})  ·  "
            f"[Support]({SUPPORT_INVITE})"
        ),
        inline=False,
    )
    embed.set_footer(text=brand_footer("Help  ·  Use the menu to switch category"))
    return embed


# ── View ───────────────────────────────────────────────────────────────────────

class HelpView(View):
    def __init__(self, author_id: int, current: str):
        super().__init__(timeout=180)
        self.author_id = author_id

        options = [
            SelectOption(
                label=cat["label"],
                value=key,
                emoji=cat["emoji"],
                default=(key == current),
            )
            for key, cat in CATEGORIES.items()
        ]
        sel          = Select(placeholder="Choose a feature...", options=options)
        sel.callback = self._on_select
        self.add_item(sel)

        self.add_item(discord.ui.Button(
            label="Dashboard", style=discord.ButtonStyle.link,
            url=DASHBOARD_URL, emoji="⚙️", row=1,
        ))
        self.add_item(discord.ui.Button(
            label="Support", style=discord.ButtonStyle.link,
            url=SUPPORT_INVITE, emoji="💬", row=1,
        ))

    async def _on_select(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("This isn't your session.", ephemeral=True)
            return
        selected = interaction.data["values"][0]
        for item in self.children:
            if isinstance(item, Select):
                for opt in item.options:
                    opt.default = (opt.value == selected)
        await interaction.response.edit_message(embed=_build_embed(selected), view=self)


# ── Cog ───────────────────────────────────────────────────────────────────────

class HelpCog(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    @discord.slash_command(name="help", description="Learn what Nebula can do")
    async def help_cmd(self, ctx: discord.ApplicationContext) -> None:
        first = next(iter(CATEGORIES))
        await ctx.respond(
            embed=_build_embed(first),
            view=HelpView(ctx.author.id, first),
            ephemeral=True,
        )


def setup(bot: discord.Bot) -> None:
    bot.add_cog(HelpCog(bot))