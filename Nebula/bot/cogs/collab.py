"""
cogs/collab.py -- Nebula by Server Builders
Cross-server collaboration requests (Premium).
"""

from __future__ import annotations

import discord
from discord.ext import commands
from discord.ui import View, button
from discord import ButtonStyle

from core import (
    Colour, base_embed, brand_footer,
    SUPPORT_INVITE, COLLAB_TYPES,
)
from db import (
    db_get_collab, db_resolve_collab,
)


class CollabResponseView(View):
    def __init__(self, collab_id: str, bot: discord.Bot):
        super().__init__(timeout=None)
        self.collab_id = collab_id
        self.bot       = bot

    @button(label="Accept", style=ButtonStyle.success, emoji="✅", custom_id="collab_accept")
    async def accept(self, _btn, interaction: discord.Interaction) -> None:
        await self._resolve(interaction, accepted=True)

    @button(label="Decline", style=ButtonStyle.danger, emoji="❌", custom_id="collab_decline")
    async def decline(self, _btn, interaction: discord.Interaction) -> None:
        await self._resolve(interaction, accepted=False)

    async def _resolve(self, interaction: discord.Interaction, *, accepted: bool) -> None:
        collab = await db_get_collab(self.collab_id)
        if not collab or collab["status"] != "pending":
            await interaction.response.edit_message(
                embed=error_embed("Already Resolved", "This collab request has already been handled."),
                view=None,
            )
            return

        status_word = "accepted" if accepted else "declined"
        await db_resolve_collab(self.collab_id, status_word)
        color = Colour.GREEN if accepted else Colour.RED

        await interaction.response.edit_message(
            embed=base_embed(
                f"Collab {status_word.title()}",
                f"You have **{status_word}** the collab request from **{collab['from_name']}**.",
                color,
            ),
            view=None,
        )

        try:
            requester = await self.bot.fetch_user(int(collab["from_user_id"]))
            await requester.send(embed=base_embed(
                f"Collab Request {status_word.title()}",
                (
                    f"**{collab['to_name']}** has **{status_word}** your "
                    f"**{collab['collab_type']}** collab request.\n\n"
                    + (
                        f"Reach out to them to get things started! {SUPPORT_INVITE}"
                        if accepted else
                        "Feel free to reach out to other servers via `/collab_request`."
                    )
                ),
                color,
            ))
        except Exception:
            pass

        self.stop()


class Collab(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    # NOTE: /collab_request and /collab_list removed — collab management is
    # handled via the Nebula dashboard. The CollabResponseView above is still
    # used for incoming DM accept/decline buttons sent to server owners.


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Collab(bot))