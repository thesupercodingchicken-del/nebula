"""
cogs/setup.py -- Nebula by Server Builders
/setup -- complete 10-step wizard:
  1. Niche
  2. Description
  3. Size tier
  4. Language
  5. Invite link (auto-generate or manual)
  6. Notification channel
  7. Bump reminder role
  8. DM affiliation
  9. Public listing
  10. Confirm & save
"""

from __future__ import annotations

import discord
from discord.ext import commands
from discord.ui import View, button, Select, Modal, InputText
from discord import ButtonStyle, SelectOption

from core import (
    Colour, base_embed, success_embed, error_embed, brand_footer,
    is_admin, not_blacklisted, NICHES, SUPPORT_INVITE,
)
from db import (
    db_server_exists, db_add_server, db_update_server,
    db_is_premium, get_pool, db_create_server_showcase,
)
from cogs.automod import check_content, log_automod_trigger

TOTAL_STEPS = 10


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _ensure_setup_table() -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS server_setup (
                server_id            TEXT PRIMARY KEY,
                notification_channel BIGINT,
                bump_role            BIGINT,
                affiliation_enabled  BOOLEAN NOT NULL DEFAULT FALSE,
                setup_complete       BOOLEAN NOT NULL DEFAULT FALSE,
                listed               BOOLEAN NOT NULL DEFAULT FALSE
            )
        """)


async def _get_setup(server_id: str) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as db:
        row = await db.fetchrow("SELECT * FROM server_setup WHERE server_id = $1", server_id)
        return dict(row) if row else None


async def _save_setup(server_id: str, data: dict) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        existing = await db.fetchrow("SELECT server_id FROM server_setup WHERE server_id = $1", server_id)
        if existing:
            sets   = ", ".join(f"{k} = ${i+2}" for i, k in enumerate(data.keys()))
            await db.execute(f"UPDATE server_setup SET {sets} WHERE server_id = $1", server_id, *data.values())
        else:
            cols   = ", ".join(["server_id"] + list(data.keys()))
            params = ", ".join(f"${i+1}" for i in range(len(data) + 1))
            await db.execute(f"INSERT INTO server_setup ({cols}) VALUES ({params})", server_id, *data.values())


# ── Wizard state ──────────────────────────────────────────────────────────────

class SetupState:
    def __init__(self, guild: discord.Guild, bot: discord.Bot):
        self.guild               = guild
        self.bot                 = bot
        self.server_id           = str(guild.id)
        self.niche: str          = "other"
        self.size_tier: str      = "small"
        self.description: str    = ""
        self.language: str       = "English"
        self.invite_link: str    = ""
        self.notif_channel: discord.TextChannel | None = None
        self.bump_role: discord.Role | None            = None
        self.affiliation: bool   = False
        self.listed: bool        = True


# ── Shared helpers ────────────────────────────────────────────────────────────

def _step_embed(step: int, title: str, description: str) -> discord.Embed:
    filled = "█" * step + "░" * (TOTAL_STEPS - step)
    embed  = base_embed(
        f"⚙️  Setup  ·  Step {step}/{TOTAL_STEPS}  ·  {title}",
        f"`{filled}`\n\n{description}",
        Colour.BLUE,
    )
    embed.set_footer(text=brand_footer("Setup Wizard"))
    return embed


def _check(interaction: discord.Interaction, author_id: int) -> bool:
    if interaction.user.id != author_id:
        return False
    return True


# ── Step 1 — Niche ───────────────────────────────────────────────────────────

class Step1NicheView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id
        options = [SelectOption(label=n.title(), value=n, emoji="🏷️") for n in NICHES]
        sel = Select(placeholder="Choose your server's niche...", options=options)
        sel.callback = self._on_niche
        self.add_item(sel)

    async def _on_niche(self, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        self.state.niche = interaction.data["values"][0]
        modal = DescriptionModal(self.state, self.author_id)
        await interaction.response.send_modal(modal)


# ── Step 2 — Description (modal) ─────────────────────────────────────────────

class DescriptionModal(Modal):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(title="Server Description")
        self.state     = state
        self.author_id = author_id
        self.add_item(InputText(
            label="Short description (max 150 chars)",
            placeholder="e.g. A chill gaming community for FPS lovers.",
            max_length=150,
            required=True,
        ))

    async def callback(self, interaction: discord.Interaction):
        self.state.description = self.children[0].value.strip()
        embed = _step_embed(3, "Server Size", "How large is your server right now?")
        await interaction.response.edit_message(embed=embed, view=Step3SizeView(self.state, self.author_id))


# ── Step 3 — Size ────────────────────────────────────────────────────────────

class Step3SizeView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id
        options = [
            SelectOption(label="Small  (under 500)",      value="small",  emoji="🌱"),
            SelectOption(label="Medium (500 – 5,000)",    value="medium", emoji="🌿"),
            SelectOption(label="Large  (5,000 – 25,000)", value="large",  emoji="🌳"),
            SelectOption(label="Mega   (25,000+)",        value="mega",   emoji="🏔️"),
        ]
        sel = Select(placeholder="Pick your server size...", options=options)
        sel.callback = self._on_size
        self.add_item(sel)

    async def _on_size(self, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        self.state.size_tier = interaction.data["values"][0]
        modal = LanguageModal(self.state, self.author_id)
        await interaction.response.send_modal(modal)


# ── Step 4 — Language (modal) ────────────────────────────────────────────────

class LanguageModal(Modal):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(title="Server Language")
        self.state     = state
        self.author_id = author_id
        self.add_item(InputText(
            label="Primary language",
            placeholder="e.g. English, Spanish, French",
            max_length=40,
            required=True,
            value="English",
        ))

    async def callback(self, interaction: discord.Interaction):
        self.state.language = self.children[0].value.strip()
        embed = _step_embed(5, "Invite Link", "How would you like to set your server's invite link?")
        await interaction.response.edit_message(embed=embed, view=Step5InviteView(self.state, self.author_id))


# ── Step 5 — Invite ──────────────────────────────────────────────────────────

class Step5InviteView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id

    @button(label="Auto-generate from a channel", style=ButtonStyle.primary, emoji="⚡")
    async def auto_invite(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        embed = _step_embed(5, "Invite Link", "Pick the channel to generate a permanent invite from:")
        await interaction.response.edit_message(embed=embed, view=Step5ChannelPickView(self.state, self.author_id))

    @button(label="Enter invite manually", style=ButtonStyle.secondary, emoji="✏️")
    async def manual_invite(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        await interaction.response.send_modal(InviteModal(self.state, self.author_id))

    @button(label="Skip for now", style=ButtonStyle.secondary, emoji="⏭️")
    async def skip_invite(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        embed = _step_embed(6, "Notification Channel", "Which channel should Nebula post bump reminders and milestone alerts in?")
        await interaction.response.edit_message(embed=embed, view=Step6ChannelView(self.state, self.author_id))


class Step5ChannelPickView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id
        options = []
        for ch in state.guild.text_channels[:25]:
            perms = ch.permissions_for(state.guild.me)
            if perms.create_instant_invite and perms.view_channel:
                options.append(SelectOption(label=f"#{ch.name}", value=str(ch.id)))
        if options:
            sel = Select(placeholder="Pick a channel to invite from...", options=options[:25])
            sel.callback = self._on_channel
            self.add_item(sel)

    async def _on_channel(self, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        ch_id   = int(interaction.data["values"][0])
        channel = self.state.guild.get_channel(ch_id)
        try:
            invite = await channel.create_invite(max_age=0, max_uses=0, unique=False, reason="Nebula setup")
            self.state.invite_link = invite.url
            desc = f"✅ Invite created: `{invite.url}`\n\nNow pick your notification channel:"
        except discord.Forbidden:
            desc = "⚠️ Couldn't create invite (missing permissions). You can set it manually later.\n\nNow pick your notification channel:"
        embed = _step_embed(6, "Notification Channel", desc)
        await interaction.response.edit_message(embed=embed, view=Step6ChannelView(self.state, self.author_id))


class InviteModal(Modal):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(title="Enter Invite Link")
        self.state     = state
        self.author_id = author_id
        self.add_item(InputText(
            label="Discord invite link",
            placeholder="https://discord.gg/xxxxxx",
            max_length=100,
            required=True,
        ))

    async def callback(self, interaction: discord.Interaction):
        self.state.invite_link = self.children[0].value.strip()
        embed = _step_embed(6, "Notification Channel", "Which channel should Nebula post bump reminders and milestone alerts in?")
        await interaction.response.edit_message(embed=embed, view=Step6ChannelView(self.state, self.author_id))


# ── Step 6 — Notification channel ────────────────────────────────────────────

class Step6ChannelView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id
        options = [SelectOption(label="Skip this step", value="skip", emoji="⏭️")]
        for ch in state.guild.text_channels[:24]:
            perms = ch.permissions_for(state.guild.me)
            if perms.send_messages and perms.view_channel:
                options.append(SelectOption(label=f"#{ch.name}", value=str(ch.id)))
        sel = Select(placeholder="Pick a notification channel...", options=options[:25])
        sel.callback = self._on_channel
        self.add_item(sel)

    async def _on_channel(self, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        val = interaction.data["values"][0]
        if val != "skip":
            self.state.notif_channel = self.state.guild.get_channel(int(val))
        embed = _step_embed(7, "Bump Reminder Role", "Which role should be pinged when your bump cooldown expires?")
        await interaction.response.edit_message(embed=embed, view=Step7BumpRoleView(self.state, self.author_id))


# ── Step 7 — Bump reminder role ───────────────────────────────────────────────

class Step7BumpRoleView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id
        options = [SelectOption(label="Skip this step", value="skip", emoji="⏭️")]
        for role in reversed(state.guild.roles[:24]):
            if not role.is_default() and not role.managed:
                options.append(SelectOption(label=f"@{role.name}", value=str(role.id)))
        sel = Select(placeholder="Pick a role or skip...", options=options[:25])
        sel.callback = self._on_role
        self.add_item(sel)

    async def _on_role(self, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        val = interaction.data["values"][0]
        if val != "skip":
            self.state.bump_role = self.state.guild.get_role(int(val))
        embed = _step_embed(8, "DM Affiliation", 
            "When a new member joins, should Nebula ask them if they'd like to receive "
            "server recommendations via DM?\n\n"
            "✅ Members must consent — no unsolicited DMs.\n"
            "✅ Fully Discord ToS compliant.")
        await interaction.response.edit_message(embed=embed, view=Step8AffiliationView(self.state, self.author_id))


# ── Step 8 — DM Affiliation ───────────────────────────────────────────────────

class Step8AffiliationView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id

    @button(label="Yes — enable DM affiliation", style=ButtonStyle.success, emoji="✅")
    async def enable(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        self.state.affiliation = True
        await self._next(interaction)

    @button(label="No — skip for now", style=ButtonStyle.secondary, emoji="⏭️")
    async def skip(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        self.state.affiliation = False
        await self._next(interaction)

    async def _next(self, interaction: discord.Interaction):
        embed = _step_embed(9, "Public Listing", 
            "List your server on the Nebula website so anyone can find and join it?\n\n"
            f"🌐 [View listing site](https://serverbuilders.gg/listing)")
        await interaction.response.edit_message(embed=embed, view=Step9ListingView(self.state, self.author_id))


# ── Step 9 — Public listing ───────────────────────────────────────────────────

class Step9ListingView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id

    @button(label="Yes — list my server publicly", style=ButtonStyle.success, emoji="🌐")
    async def enable(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        self.state.listed = True
        await self._next(interaction)

    @button(label="No — keep private", style=ButtonStyle.secondary, emoji="🔒")
    async def skip(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        self.state.listed = False
        await self._next(interaction)

    async def _next(self, interaction: discord.Interaction):
        # Build summary for step 10 confirmation
        lines = [
            f"**Niche:** {self.state.niche.title()}",
            f"**Size:** {self.state.size_tier.title()}",
            f"**Language:** {self.state.language}",
            f"**Description:** {self.state.description or '*(none)*'}",
            f"**Invite:** {self.state.invite_link or '*(not set)*'}",
            f"**Notif channel:** {self.state.notif_channel.mention if self.state.notif_channel else '*(not set)*'}",
            f"**Bump role:** {self.state.bump_role.mention if self.state.bump_role else '*(not set)*'}",
            f"**DM Affiliation:** {'✅ Enabled' if self.state.affiliation else '❌ Disabled'}",
            f"**Listed publicly:** {'✅ Yes' if self.state.listed else '🔒 No'}",
        ]
        embed = _step_embed(10, "Confirm", 
            "Here's your configuration. Ready to save?\n\n" + "\n".join(lines))
        await interaction.response.edit_message(embed=embed, view=Step10ConfirmView(self.state, self.author_id))


# ── Step 10 — Confirm ─────────────────────────────────────────────────────────

class Step10ConfirmView(View):
    def __init__(self, state: SetupState, author_id: int):
        super().__init__(timeout=300)
        self.state     = state
        self.author_id = author_id

    @button(label="✅  Save & Finish", style=ButtonStyle.success)
    async def confirm(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        await interaction.response.edit_message(
            embed=base_embed("⚙️  Saving...", "Applying your configuration, one moment...", Colour.DARK),
            view=None,
        )
        await _apply_setup(interaction, self.state)

    @button(label="↩  Start Over", style=ButtonStyle.secondary)
    async def restart(self, _btn, interaction: discord.Interaction):
        if not _check(interaction, self.author_id):
            await interaction.response.send_message("This isn't your setup.", ephemeral=True); return
        state = SetupState(self.state.guild, self.state.bot)
        embed = _step_embed(1, "Niche", "What niche best describes your server?")
        await interaction.response.edit_message(embed=embed, view=Step1NicheView(state, self.author_id))


# ── Apply & save ──────────────────────────────────────────────────────────────

async def _apply_setup(interaction: discord.Interaction, state: SetupState) -> None:
    sid = state.server_id
    await _ensure_setup_table()

    # ── Automod: check description + invite link ──────────────────────────
    _check_text = " ".join(filter(None, [state.description or "", state.invite_link or ""]))
    _am_reason = await check_content(_check_text)
    if _am_reason:
        await log_automod_trigger(state.bot, state.guild, "setup description/invite", _check_text, _am_reason)
        await interaction.response.send_message(
            embed=discord.Embed(
                title="❌ Blocked by Automod",
                description=f"Your server description or invite link was blocked: **{_am_reason}**\n\nPlease edit and try again.",
                colour=0xF05B5B,
            ),
            ephemeral=True,
        )
        return

    # Network entry
    if not await db_server_exists(sid):
        await db_add_server(sid, state.guild.name, state.niche, state.size_tier, state.description, state.language)
        # Create server showcase page for new servers
        slug = state.guild.name.lower().replace(" ", "-")[:50]
        await db_create_server_showcase(
            sid,
            slug,
            f"{state.guild.name} — Nebula Network",
            state.description or f"Join {state.guild.name} on the Nebula Discord network!"
        )
    else:
        for field, val in [
            ("niche", state.niche), ("size_tier", state.size_tier),
            ("description", state.description), ("language", state.language),
        ]:
            await db_update_server(sid, field, val)

    # Invite
    if state.invite_link:
        await db_update_server(sid, "invite_link", state.invite_link)

    # Setup config
    await _save_setup(sid, {
        "notification_channel": state.notif_channel.id if state.notif_channel else None,
        "bump_role":            state.bump_role.id      if state.bump_role      else None,
        "affiliation_enabled":  state.affiliation,
        "setup_complete":       True,
        "listed":               state.listed,
    })

    # Bump table reminder role
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            INSERT INTO bump_servers (server_id, server_name, reminder_role)
            VALUES ($1, $2, $3)
            ON CONFLICT (server_id) DO UPDATE SET
                server_name   = EXCLUDED.server_name,
                reminder_role = EXCLUDED.reminder_role
        """, sid, state.guild.name, state.bump_role.id if state.bump_role else None)

    # Summary embed
    lines = [
        f"**Niche:** {state.niche.title()}",
        f"**Size:** {state.size_tier.title()}",
        f"**Language:** {state.language}",
        f"**Invite:** {state.invite_link or '*(not set — use /create_invite)*'}",
        f"**Notif channel:** {state.notif_channel.mention if state.notif_channel else '*(not set)*'}",
        f"**Bump role:** {state.bump_role.mention if state.bump_role else '*(not set)*'}",
        f"**DM Affiliation:** {'✅ Enabled' if state.affiliation else '❌ Disabled'}",
        f"**Listed publicly:** {'✅ Yes — visible on nebula listing' if state.listed else '🔒 Private'}",
    ]
    embed = success_embed(
        "✅  Setup Complete!",
        "**Nebula is fully configured and ready to go.**\n\n" +
        "\n".join(lines) +
        "\n\n🚀 Run `/bump` to get your server to the top of the network!\n"
        "⚙️ Run `/setup` again any time to update these settings."
    )
    embed.set_footer(text=brand_footer("Setup Wizard"))

    try:
        await interaction.edit_original_response(embed=embed, view=None)
    except Exception:
        pass

    # Post to notif channel
    if state.notif_channel:
        try:
            notif = base_embed(
                "🚀  Nebula is Live!",
                f"This server is now configured with Nebula.\n"
                f"Run `/bump` every 2 hours to stay at the top of the network!\n\n"
                f"[🌐 View on Nebula Listing](https://serverbuilders.gg/listing)",
                Colour.BLUE,
            )
            notif.set_footer(text=brand_footer())
            await state.notif_channel.send(embed=notif)
        except Exception:
            pass


# ── Cog ───────────────────────────────────────────────────────────────────────

class Setup(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    async def cog_load(self):
        await _ensure_setup_table()

    # NOTE: /setup and /setup_status removed — server configuration is
    # handled entirely via the Nebula dashboard. All DB helpers, setup tables,
    # and the SetupState/Step views above are retained for dashboard compatibility.


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Setup(bot))