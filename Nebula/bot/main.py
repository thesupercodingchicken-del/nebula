"""
main.py -- Nebula by Server Builders
Entry point: bot setup, background tasks, member events.
Auto-restarts on crash with exponential backoff.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback

# Fix Windows ProactorEventLoop SSL teardown noise
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import discord
from colorama import Fore, init
from discord.ext import tasks
from dotenv import load_dotenv

from core import BOT_NAME, TAGLINE, Colour
from db import init_db, db_server_exists, db_update_stats, db_sync_guild, get_pool, reset_pool

# -- Init ---------------------------------------------------------------------
init()        # colorama
load_dotenv()

COGS = [
    "cogs.general",
    "cogs.discovery",
    "cogs.health",
    "cogs.engage",
    "cogs.collab",
    "cogs.admin",
    "cogs.bump",
    "cogs.setup",
    "cogs.affiliation",
    "cogs.automod",
    "cogs.logging_cog",
    "cogs.builder",
    "cogs.growth",
    "cogs.help_cog",
    "cogs.credits",
    "cogs.ads",
    "cogs.creator",
    "cogs.analytics",
]

MAX_RETRIES   = 10    # max restart attempts before giving up
BASE_DELAY    = 5     # seconds before first retry
MAX_DELAY     = 300   # cap backoff at 5 minutes


# -- Bot factory --------------------------------------------------------------

def create_bot() -> discord.Bot:
    intents = discord.Intents.default()
    intents.guilds          = True
    intents.members         = True
    intents.message_content = True
    return discord.Bot(intents=intents)


# -- Background: status rotation ----------------------------------------------

def setup_tasks(bot: discord.Bot) -> None:

    @tasks.loop(seconds=20)
    async def rotate_status() -> None:
        total_servers = len(bot.guilds)
        total_users   = round(sum(g.member_count for g in bot.guilds if g.member_count), -1)
        statuses = [
            discord.CustomActivity(name=f"Active in {total_servers} servers 🚀"),
            discord.CustomActivity(name=f"Connecting {total_users:,}+ members"),
            discord.CustomActivity(name=f"{BOT_NAME}  ·  {TAGLINE}"),
            discord.CustomActivity(name="Powered by Server Builders ⚡"),
        ]
        idx = rotate_status.current_loop % len(statuses)
        try:
            await bot.change_presence(activity=statuses[idx])
        except Exception:
            pass

    @rotate_status.before_loop
    async def before_rotate():
        await bot.wait_until_ready()

    # -- Invite request poller ------------------------------------------------

    @tasks.loop(seconds=30)
    async def invite_request_poller() -> None:
        pool = await get_pool()
        async with pool.acquire() as db:
            rows = await db.fetch("SELECT server_id, channel_id FROM invite_requests")
        for row in rows:
            sid        = row["server_id"]
            channel_id = int(row["channel_id"])
            try:
                # Try cache first
                channel = bot.get_channel(channel_id)
                # Try fetching via guild if not in cache
                if not channel:
                    guild = bot.get_guild(int(sid))
                    if guild:
                        channel = guild.get_channel(channel_id)
                    if not channel:
                        channel = await bot.fetch_channel(channel_id)
                if not channel:
                    raise ValueError(f"Channel {channel_id} not found in guild {sid}")
                invite = await channel.create_invite(max_age=0, max_uses=0, unique=False, reason="Nebula dashboard setup")
                async with pool.acquire() as db:
                    await db.execute(
                        "UPDATE servers SET invite_link = $1 WHERE server_id = $2",
                        invite.url, sid,
                    )
                    await db.execute("DELETE FROM invite_requests WHERE server_id = $1", sid)
                print(Fore.GREEN + f"[{BOT_NAME}] Created invite for {sid}: {invite.url}")
            except Exception as e:
                print(Fore.RED + f"[{BOT_NAME}] Failed invite request for {sid}: {e}")
                async with pool.acquire() as db:
                    await db.execute("DELETE FROM invite_requests WHERE server_id = $1", sid)

    @invite_request_poller.before_loop
    async def before_invite_poller():
        await bot.wait_until_ready()

    # -- Channel fetch poller -------------------------------------------------

    @tasks.loop(seconds=15)
    async def channel_fetch_poller() -> None:
        pool = await get_pool()
        async with pool.acquire() as db:
            rows = await db.fetch("SELECT server_id FROM channel_fetch_requests")
        for row in rows:
            sid = row["server_id"]
            try:
                guild = bot.get_guild(int(sid))
                if not guild:
                    guild = await bot.fetch_guild(int(sid))
                if not guild:
                    raise ValueError(f"Guild {sid} not found")
                channels = [
                    {"id": str(ch.id), "name": ch.name}
                    for ch in guild.text_channels
                    if ch.permissions_for(guild.me).create_instant_invite
                ]
                import json
                async with pool.acquire() as db2:
                    await db2.execute("""
                        INSERT INTO server_channels (server_id, channels, fetched_at)
                        VALUES ($1, $2, NOW())
                        ON CONFLICT (server_id) DO UPDATE
                            SET channels = EXCLUDED.channels, fetched_at = NOW()
                    """, sid, json.dumps(channels))
                    await db2.execute("DELETE FROM channel_fetch_requests WHERE server_id = $1", sid)
                print(Fore.GREEN + f"[{BOT_NAME}] Fetched {len(channels)} channels for {sid}")
            except Exception as e:
                print(Fore.RED + f"[{BOT_NAME}] Channel fetch failed for {sid}: {e}")
                async with pool.acquire() as db:
                    await db.execute("DELETE FROM channel_fetch_requests WHERE server_id = $1", sid)

    @channel_fetch_poller.before_loop
    async def before_channel_poller():
        await bot.wait_until_ready()

    # -- Permission check poller ----------------------------------------------

    @tasks.loop(seconds=10)
    async def permission_check_poller() -> None:
        pool = await get_pool()
        async with pool.acquire() as db:
            rows = await db.fetch("SELECT server_id, channel_id, check_type FROM permission_checks")
        for row in rows:
            sid        = row["server_id"]
            channel_id = int(row["channel_id"])
            check_type = row["check_type"]
            try:
                guild   = bot.get_guild(int(sid)) or await bot.fetch_guild(int(sid))
                channel = guild.get_channel(channel_id) or await bot.fetch_channel(channel_id)
                perms   = channel.permissions_for(guild.me)
                missing = []
                if check_type == 'invite':
                    if not perms.create_instant_invite: missing.append('Create Invite')
                elif check_type == 'bump':
                    if not perms.view_channel:    missing.append('View Channel')
                    if not perms.send_messages:   missing.append('Send Messages')
                    if not perms.read_message_history: missing.append('Read Message History')
                result = 'ok' if not missing else 'missing'
                async with pool.acquire() as db2:
                    await db2.execute("""
                        UPDATE permission_checks SET result = $1, missing = $2 WHERE server_id = $3
                    """, result, ', '.join(missing) if missing else None, sid)
                print(Fore.GREEN + f"[{BOT_NAME}] Perm check for {sid} ({check_type}): {result} {missing or ''}")
            except Exception as e:
                print(Fore.RED + f"[{BOT_NAME}] Perm check failed for {sid}: {e}")
                async with pool.acquire() as db:
                    await db.execute("DELETE FROM permission_checks WHERE server_id = $1", sid)

    @permission_check_poller.before_loop
    async def before_perm_poller():
        await bot.wait_until_ready()

    # -- Member events --------------------------------------------------------

    @bot.event
    async def on_member_join(member: discord.Member) -> None:
        sid = str(member.guild.id)
        if await db_server_exists(sid):
            await db_update_stats(sid, joins=1)

    @bot.event
    async def on_member_remove(member: discord.Member) -> None:
        sid = str(member.guild.id)
        if await db_server_exists(sid):
            await db_update_stats(sid, leaves=1)

    # -- Ready ----------------------------------------------------------------

    @bot.event
    async def on_ready() -> None:
        await init_db()
        await bot.sync_commands(force=True)
        print(Fore.GREEN + f"[{BOT_NAME}] Logged in as {bot.user}  ·  {TAGLINE}")
        # Sync live guild data (icon, member count) for all guilds
        for guild in bot.guilds:
            try:
                await db_sync_guild(guild)
            except Exception:
                pass
        rotate_status.start()
        invite_request_poller.start()
        channel_fetch_poller.start()
        permission_check_poller.start()
        print(Fore.CYAN + f"[{BOT_NAME}] Ready -- serving {len(bot.guilds)} servers.")

    # -- Error handler --------------------------------------------------------

    @bot.event
    async def on_application_command_error(ctx: discord.ApplicationContext, error: Exception) -> None:
        # Unwrap ApplicationCommandInvokeError
        if isinstance(error, discord.errors.ApplicationCommandInvokeError):
            error = error.original
        print(Fore.RED + f"[{BOT_NAME}] Command error in /{ctx.command}: {error}")
        traceback.print_exc()
        try:
            await ctx.respond(
                embed=discord.Embed(
                    title="Something went wrong",
                    description="An unexpected error occurred. Please try again or contact support.",
                    color=0xF05B5B,
                ),
                ephemeral=True,
            )
        except Exception:
            pass


# -- Entry --------------------------------------------------------------------

async def _run_bot(token: str) -> bool:
    """Run the bot once. Returns True if should retry, False if should exit."""
    bot = create_bot()

    # Load cogs
    all_loaded = True
    for cog in COGS:
        try:
            bot.load_extension(cog)
            print(Fore.YELLOW + f"[{BOT_NAME}] Loaded cog: {cog}")
        except Exception as e:
            print(Fore.RED + f"[{BOT_NAME}] Failed to load cog {cog}: {e}")
            traceback.print_exc()
            all_loaded = False

    if not all_loaded:
        print(Fore.RED + f"[{BOT_NAME}] One or more cogs failed to load. Fix the errors above and restart.")
        return False

    setup_tasks(bot)

    try:
        print(Fore.CYAN + f"[{BOT_NAME}] Logging in...")
        await bot.login(token)
        print(Fore.CYAN + f"[{BOT_NAME}] Logged in. Connecting...")
        await bot.connect(reconnect=True)
        print(Fore.YELLOW + f"[{BOT_NAME}] Connection closed. Restarting...")
        return True

    except discord.LoginFailure:
        print(Fore.RED + f"[{BOT_NAME}] Invalid token — check your .env file. Not retrying.")
        return False

    except discord.HTTPException as e:
        print(Fore.RED + f"[{BOT_NAME}] Discord HTTP error: {e}")
        traceback.print_exc()
        return False

    except KeyboardInterrupt:
        print(Fore.YELLOW + f"[{BOT_NAME}] KeyboardInterrupt caught in _run_bot.")
        return False

    except SystemExit as e:
        print(Fore.RED + f"[{BOT_NAME}] SystemExit({e.code}) caught in _run_bot.")
        traceback.print_exc()
        return False

    except BaseException as e:
        print(Fore.RED + f"[{BOT_NAME}] BaseException caught: {type(e).__name__}: {e}")
        traceback.print_exc()
        return True

    finally:
        try:
            if not bot.is_closed():
                await bot.close()
        except Exception:
            pass


def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError(
            "DISCORD_TOKEN not found. "
            "Create a .env file with: DISCORD_TOKEN=your_token_here"
        )

    attempt = 0
    delay   = BASE_DELAY

    while attempt < MAX_RETRIES:
        attempt += 1
        print(Fore.CYAN + f"[{BOT_NAME}] Starting bot (attempt {attempt}/{MAX_RETRIES})...")

        # Fresh event loop every attempt — required on Windows after a crash
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        # Suppress KeyboardInterrupt at the loop level on Windows
        if sys.platform == "win32":
            loop.add_signal_handler = lambda *a, **kw: None  # no-op signal handler

        try:
            should_retry = loop.run_until_complete(_run_bot(token))
        except KeyboardInterrupt:
            print(Fore.YELLOW + f"[{BOT_NAME}] KeyboardInterrupt at outer loop — treating as crash, retrying...")
            should_retry = True
        except SystemExit as e:
            print(Fore.RED + f"[{BOT_NAME}] SystemExit({e.code}) at outer loop.")
            traceback.print_exc()
            break
        except BaseException as e:
            print(Fore.RED + f"[{BOT_NAME}] Outer loop BaseException: {type(e).__name__}: {e}")
            traceback.print_exc()
            should_retry = True
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()

        if not should_retry:
            break

        if attempt >= MAX_RETRIES:
            print(Fore.RED + f"[{BOT_NAME}] Max retries reached. Giving up.")
            break

        print(Fore.YELLOW + f"[{BOT_NAME}] Restarting in {delay}s...")
        time.sleep(delay)
        delay = min(delay * 2, MAX_DELAY)

    print(Fore.RED + f"[{BOT_NAME}] Exited.")


if __name__ == "__main__":
    main()