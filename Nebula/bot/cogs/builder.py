"""
cogs/builder.py -- Nebula by Server Builders
Server Builder: basic role creation, channel creation, cleanup system.
"""

from __future__ import annotations
import asyncio
import datetime
import discord
from discord.ext import commands, tasks
from colorama import Fore
from core import Colour, base_embed, success_embed, error_embed, brand_footer, BOT_NAME, ALLOWED_USER_IDS
from db import get_pool, db_server_exists


# ── Cleanup config ────────────────────────────────────────────────────────────

INACTIVE_DAYS        = 30   # days of bot inactivity before DM warning
COLLAB_MSG_TTL_DAYS  = 14   # days before collab messages are purged
WEB_CONVO_TTL_DAYS   = 3    # days before web conversations are purged


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _ensure_tables() -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS server_activity (
                server_id   TEXT PRIMARY KEY,
                last_active TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS cleanup_warned (
                server_id  TEXT PRIMARY KEY,
                warned_at  TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS builder_jobs (
                id         SERIAL PRIMARY KEY,
                guild_id   TEXT NOT NULL,
                payload    JSONB NOT NULL,
                status     TEXT NOT NULL DEFAULT 'pending',
                error      TEXT,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        # Grant anon role access so the Supabase JS client (dashboard) can insert/read
        try:
            await db.execute("GRANT INSERT, SELECT, UPDATE ON builder_jobs TO anon")
            await db.execute("GRANT USAGE, SELECT ON SEQUENCE builder_jobs_id_seq TO anon")
        except Exception:
            pass  # already granted


async def _touch_activity(server_id: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute("""
            INSERT INTO server_activity (server_id, last_active)
            VALUES ($1, NOW())
            ON CONFLICT (server_id) DO UPDATE SET last_active = NOW()
        """, server_id)


# ── Cog ───────────────────────────────────────────────────────────────────────

class Builder(commands.Cog):

    def __init__(self, bot: discord.Bot):
        self.bot = bot
        self._loops_started = False
        print(Fore.CYAN + f"[{BOT_NAME}] Builder cog initialised — loops will start on ready")

    def cog_unload(self):
        if self._cleanup_loop.is_running():
            self._cleanup_loop.cancel()
        if self._builder_jobs_loop.is_running():
            self._builder_jobs_loop.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._loops_started:
            self._loops_started = True
            self._cleanup_loop.start()
            self._builder_jobs_loop.start()
            print(Fore.CYAN + f"[{BOT_NAME}] Builder loops started")

    # ── Activity tracking ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_application_command(self, ctx: discord.ApplicationContext) -> None:
        if ctx.guild:
            await _touch_activity(str(ctx.guild.id))

    # NOTE: /build channel, /build category, /build role removed — all builder
    # tools are now dashboard-only via the builder_jobs queue system below.

    # ── Cleanup loop ──────────────────────────────────────────────────────────

    @tasks.loop(hours=24)
    async def _cleanup_loop(self) -> None:
        pool = await get_pool()
        cutoff     = datetime.datetime.utcnow() - datetime.timedelta(days=INACTIVE_DAYS)
        warn_cutoff = datetime.datetime.utcnow() - datetime.timedelta(days=7)  # 7d after warn, wipe

        async with pool.acquire() as db:
            # Servers inactive for 30d — DM owner
            inactive = await db.fetch("""
                SELECT sa.server_id FROM server_activity sa
                LEFT JOIN cleanup_warned cw ON cw.server_id = sa.server_id
                WHERE sa.last_active < $1 AND cw.server_id IS NULL
            """, cutoff)

            for row in inactive:
                sid = row["server_id"]
                guild = self.bot.get_guild(int(sid))
                if not guild:
                    continue
                try:
                    owner = guild.owner or await self.bot.fetch_user(guild.owner_id)
                    e = discord.Embed(
                        title="⚠️  Nebula Inactivity Warning",
                        description=(
                            f"Hi! Your server **{guild.name}** hasn't used Nebula in over **{INACTIVE_DAYS} days**.\n\n"
                            "If no activity is detected within **7 days**, your server's data will be automatically removed from Nebula to keep the network clean.\n\n"
                            "Simply run any Nebula command in your server to reset this timer."
                        ),
                        color=Colour.GOLD,
                    )
                    e.set_footer(text=brand_footer("Cleanup System"))
                    await owner.send(embed=e)
                    await db.execute("INSERT INTO cleanup_warned (server_id) VALUES ($1) ON CONFLICT DO NOTHING", sid)
                    print(Fore.YELLOW + f"[{BOT_NAME}] Inactivity DM sent to owner of {guild.name} ({sid})")
                except Exception as ex:
                    print(Fore.RED + f"[{BOT_NAME}] Cleanup DM failed for {sid}: {ex}")

            # Servers warned 7d ago and still inactive — wipe data
            to_wipe = await db.fetch("""
                SELECT cw.server_id FROM cleanup_warned cw
                JOIN server_activity sa ON sa.server_id = cw.server_id
                WHERE cw.warned_at < $1 AND sa.last_active < $2
            """, warn_cutoff, cutoff)

            for row in to_wipe:
                sid = row["server_id"]
                tables = ['server_log_config','server_activity','cleanup_warned','server_setup',
                          'bump_servers','stats','premium','collabs','milestones',
                          'affiliation_promoted','network_applications','invite_requests','servers']
                for table in tables:
                    try:
                        await db.execute(f"DELETE FROM {table} WHERE server_id = $1", sid)
                    except Exception:
                        pass
                print(Fore.RED + f"[{BOT_NAME}] Wiped inactive server data: {sid}")

            # Purge old collab messages (14d TTL)
            try:
                await db.execute("DELETE FROM collabs WHERE created_at < NOW() - INTERVAL '%s days'" % COLLAB_MSG_TTL_DAYS)
            except Exception:
                pass

    @_cleanup_loop.before_loop
    async def before_cleanup(self):
        await self.bot.wait_until_ready()

    # ── Builder jobs loop (Apply to Server from dashboard) ────────────────────

    @tasks.loop(seconds=3)
    async def _builder_jobs_loop(self) -> None:
        """Poll builder_jobs table and apply pending layouts to Discord servers."""
        import json as _json
        try:
            pool = await get_pool()
        except Exception as ex:
            print(Fore.RED + f"[{BOT_NAME}] builder_jobs: DB pool error: {ex}")
            return
        # Uncomment to debug: print(Fore.CYAN + f"[{BOT_NAME}] builder_jobs loop tick")

        # ── Step 1: fetch pending jobs (short DB connection) ──────────────────
        try:
            async with pool.acquire() as db:
                jobs = await db.fetch(
                    "SELECT * FROM builder_jobs WHERE status = 'pending' ORDER BY created_at ASC LIMIT 3"
                )
            if jobs:
                print(Fore.CYAN + f"[{BOT_NAME}] builder_jobs: found {len(jobs)} pending job(s)")
        except Exception as ex:
            print(Fore.RED + f"[{BOT_NAME}] builder_jobs: fetch error: {ex}")
            return

        for job in jobs:
            job_id   = job["id"]
            guild_id = job["guild_id"]
            print(Fore.CYAN + f"[{BOT_NAME}] builder_jobs: processing job #{job_id} for guild {guild_id}")

            # ── Step 2: mark processing (short DB connection) ─────────────────
            try:
                async with pool.acquire() as db:
                    await db.execute(
                        "UPDATE builder_jobs SET status='processing', updated_at=NOW() WHERE id=$1", job_id
                    )
            except Exception as ex:
                print(Fore.RED + f"[{BOT_NAME}] builder_jobs: status update failed: {ex}")
                continue

            # ── Step 3: do all Discord API work (NO DB connection held) ───────
            try:
                payload = _json.loads(job["payload"]) if isinstance(job["payload"], str) else dict(job["payload"])

                guild = self.bot.get_guild(int(guild_id))
                if not guild:
                    print(Fore.YELLOW + f"[{BOT_NAME}] builder_jobs: guild {guild_id} not in cache, fetching...")
                    guild = await self.bot.fetch_guild(int(guild_id))

                # Check permissions (guild.me may be None if member cache not ready)
                me = guild.me
                if me is None:
                    try:
                        me = await guild.fetch_member(self.bot.user.id)
                    except Exception:
                        me = None
                if me is not None:
                    perms = me.guild_permissions
                    if not perms.administrator:
                        if not perms.manage_channels:
                            raise Exception("Bot missing Manage Channels permission")
                        if not perms.manage_roles:
                            raise Exception("Bot missing Manage Roles permission")
                else:
                    print(Fore.YELLOW + f"[{BOT_NAME}] builder_jobs: could not fetch bot member for perms check — proceeding anyway")

                print(Fore.CYAN + f"[{BOT_NAME}] builder_jobs: applying to '{guild.name}' — "
                      f"{len(payload.get('categories',[]))} cats, {len(payload.get('roles',[]))} roles")

                # Create roles (reversed = lowest first so positions stack correctly)
                for role_data in reversed(payload.get("roles", [])):
                    try:
                        name  = (role_data.get("name") or "New Role")[:100]
                        hex_c = (role_data.get("color") or "#99AAB5").lstrip("#")
                        color = discord.Color(int(hex_c, 16)) if len(hex_c) == 6 else discord.Color.default()
                        await guild.create_role(name=name, color=color, reason="Nebula Server Builder")
                        await asyncio.sleep(0.5)
                    except discord.Forbidden:
                        print(Fore.YELLOW + f"[{BOT_NAME}] Role create forbidden — skipping")
                    except Exception as ex:
                        print(Fore.YELLOW + f"[{BOT_NAME}] Role create error: {ex}")

                def _build_overwrites(perm_list: list) -> dict:
                    """Convert dashboard perm list → discord PermissionOverwrite dict."""
                    overwrites = {}
                    PERM_MAP = {
                        "view":         "view_channel",
                        "send":         "send_messages",
                        "read_history": "read_message_history",
                        "manage":       "manage_channels",
                        "connect":      "connect",
                        "speak":        "speak",
                        "embed":        "embed_links",
                        "attach":       "attach_files",
                        "mention_all":  "mention_everyone",
                        "reactions":    "add_reactions",
                    }
                    for p in (perm_list or []):
                        role_name = (p.get("role_name") or "").strip()
                        if not role_name:
                            continue
                        role = discord.utils.find(
                            lambda r, n=role_name.lower(): r.name.lower() == n,
                            guild.roles
                        )
                        if not role:
                            print(Fore.YELLOW + f"[{BOT_NAME}] Perms: role '{role_name}' not found — skipping")
                            continue
                        ow = discord.PermissionOverwrite()
                        for key, attr in PERM_MAP.items():
                            if key in (p.get("allow") or []):
                                setattr(ow, attr, True)
                            elif key in (p.get("deny") or []):
                                setattr(ow, attr, False)
                        overwrites[role] = ow
                    return overwrites  # always a dict, may be empty

                # Create categories + channels
                for cat_data in payload.get("categories", []):
                    try:
                        cat_name  = (cat_data.get("name") or "category")[:100]
                        cat_ow    = _build_overwrites(cat_data.get("permissions"))
                        category  = await guild.create_category(
                            cat_name, reason="Nebula Server Builder",
                            **({'overwrites': cat_ow} if cat_ow else {})
                        )
                        await asyncio.sleep(0.5)

                        for ch_data in cat_data.get("channels", []):
                            try:
                                ch_name  = (ch_data.get("name") or "channel")[:100].lower().replace(" ", "-")
                                ch_type    = ch_data.get("type", "text")
                                ch_topic   = (ch_data.get("desc") or "")[:1024] or None
                                ch_slow    = int(ch_data.get("slowmode") or 0)
                                ch_slow    = max(0, min(21600, ch_slow))
                                ch_ow      = _build_overwrites(ch_data.get("permissions"))

                                if ch_type == "voice":
                                    await guild.create_voice_channel(
                                        ch_name, category=category,
                                        **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                    )
                                elif ch_type == "stage":
                                    try:
                                        await guild.create_stage_channel(
                                            ch_name, topic=ch_topic or "Stage channel", category=category,
                                            **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                        )
                                    except (AttributeError, discord.HTTPException):
                                        await guild.create_voice_channel(
                                            ch_name, category=category,
                                            **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                        )
                                elif ch_type == "announce":
                                    ch_obj = await guild.create_text_channel(
                                        ch_name, category=category, topic=ch_topic, slowmode_delay=ch_slow,
                                        **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                    )
                                    try:
                                        await ch_obj.edit(type=discord.ChannelType.news)
                                    except Exception as ex:
                                        print(Fore.YELLOW + f"[{BOT_NAME}] Announce convert failed (Community required?): {ex}")
                                elif ch_type == "forum":
                                    try:
                                        await guild.create_forum_channel(
                                            ch_name, category=category, topic=ch_topic, slowmode_delay=ch_slow,
                                            **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                        )
                                    except (AttributeError, discord.HTTPException) as ex:
                                        print(Fore.YELLOW + f"[{BOT_NAME}] Forum fallback to text: {ex}")
                                        await guild.create_text_channel(
                                            ch_name, category=category, topic=ch_topic, slowmode_delay=ch_slow,
                                            **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                        )
                                else:
                                    await guild.create_text_channel(
                                        ch_name, category=category, topic=ch_topic, slowmode_delay=ch_slow,
                                        **({'overwrites': ch_ow} if ch_ow else {}), reason="Nebula Server Builder"
                                    )
                                await asyncio.sleep(0.5)
                            except discord.Forbidden:
                                print(Fore.YELLOW + f"[{BOT_NAME}] Channel create forbidden: {ch_name}")
                            except Exception as ex:
                                print(Fore.YELLOW + f"[{BOT_NAME}] Channel create error ({ch_name}): {ex}")
                    except discord.Forbidden:
                        print(Fore.YELLOW + f"[{BOT_NAME}] Category create forbidden: {cat_name}")
                    except Exception as ex:
                        print(Fore.YELLOW + f"[{BOT_NAME}] Category create error: {ex}")

                # ── Step 4: mark done (short DB connection) ───────────────────
                async with pool.acquire() as db:
                    await db.execute(
                        "UPDATE builder_jobs SET status='done', updated_at=NOW() WHERE id=$1", job_id
                    )
                print(Fore.GREEN + f"[{BOT_NAME}] Builder job #{job_id} done on '{guild.name}'")

            except Exception as ex:
                print(Fore.RED + f"[{BOT_NAME}] Builder job #{job_id} failed: {ex}")
                try:
                    async with pool.acquire() as db:
                        await db.execute(
                            "UPDATE builder_jobs SET status='failed', error=$1, updated_at=NOW() WHERE id=$2",
                            str(ex)[:500], job_id
                        )
                except Exception:
                    pass

    @_builder_jobs_loop.before_loop
    async def before_builder_jobs(self):
        await self.bot.wait_until_ready()


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Builder(bot))