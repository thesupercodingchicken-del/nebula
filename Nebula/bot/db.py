"""
db.py — Nebula by Server Builders
Supabase / PostgreSQL async database layer using asyncpg.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import os

import asyncpg
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────
# Database Pool
# ─────────────────────────────────────────────

_pool: asyncpg.Pool | None = None


async def reset_pool() -> None:
    """Close and reset the pool — call this before each bot.run() attempt."""
    global _pool
    if _pool is not None:
        try:
            await _pool.close()
        except Exception:
            pass
        _pool = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            os.getenv("DATABASE_URL"),
            min_size=1,
            max_size=5,
        )
    return _pool


# ─────────────────────────────────────────────
# Schema
# ─────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS servers (
    server_id          TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    niche              TEXT NOT NULL DEFAULT 'other',
    size_tier          TEXT NOT NULL DEFAULT 'small',
    short_description  TEXT NOT NULL DEFAULT '',
    description        TEXT NOT NULL DEFAULT '',
    language           TEXT NOT NULL DEFAULT 'English',
    invite_link        TEXT NOT NULL DEFAULT '',
    icon_url           TEXT NOT NULL DEFAULT '',
    member_count       INTEGER NOT NULL DEFAULT 0,
    twitter_url        TEXT NOT NULL DEFAULT '',
    instagram_url      TEXT NOT NULL DEFAULT '',
    youtube_url        TEXT NOT NULL DEFAULT '',
    website_url        TEXT NOT NULL DEFAULT '',
    listing_popup_ad                        JSONB,
    listing_popup_impressions_goal          INTEGER NOT NULL DEFAULT 0,
    listing_popup_impressions_delivered       INTEGER NOT NULL DEFAULT 0,
    listing_popup_active                    BOOLEAN NOT NULL DEFAULT FALSE,
    listing_platform                        TEXT NOT NULL DEFAULT 'discord',
    appears_on_listing                      BOOLEAN NOT NULL DEFAULT FALSE,
    owner_discord_id                        TEXT
);

CREATE TABLE IF NOT EXISTS stats (
    server_id   TEXT    NOT NULL,
    day_offset  INTEGER NOT NULL DEFAULT 0,
    joins       INTEGER NOT NULL DEFAULT 0,
    leaves      INTEGER NOT NULL DEFAULT 0,
    retention   REAL    NOT NULL DEFAULT 0.0,
    stat_date   TEXT    NOT NULL,
    PRIMARY KEY (server_id, stat_date)
);

CREATE TABLE IF NOT EXISTS premium (
    server_id TEXT PRIMARY KEY,
    granted   TEXT NOT NULL,
    expiry    TEXT
);

CREATE TABLE IF NOT EXISTS premium_users (
    user_id TEXT PRIMARY KEY,
    granted TEXT NOT NULL,
    expiry  TEXT
);

CREATE TABLE IF NOT EXISTS collabs (
    collab_id        TEXT PRIMARY KEY,
    from_id          TEXT NOT NULL,
    from_name        TEXT NOT NULL,
    from_user_id     TEXT NOT NULL,
    to_id            TEXT NOT NULL,
    to_name          TEXT NOT NULL,
    collab_type      TEXT NOT NULL,
    message          TEXT NOT NULL DEFAULT '',
    sent             TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'pending',
    resolved         TEXT,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS collab_messages (
    id          SERIAL PRIMARY KEY,
    collab_id   TEXT NOT NULL REFERENCES collabs(collab_id) ON DELETE CASCADE,
    sender_id   TEXT NOT NULL,
    sender_name TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL,
    sent_at     TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS milestones (
    server_id        TEXT    PRIMARY KEY,
    channel_id       BIGINT,
    rewarded_1k      BOOLEAN NOT NULL DEFAULT FALSE,
    rewarded_5k      BOOLEAN NOT NULL DEFAULT FALSE,
    rewarded_10k     BOOLEAN NOT NULL DEFAULT FALSE,
    rewarded_25k     BOOLEAN NOT NULL DEFAULT FALSE,
    rewarded_50k     BOOLEAN NOT NULL DEFAULT FALSE,
    rewarded_100k    BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS blacklist_servers (
    server_id TEXT PRIMARY KEY,
    reason    TEXT NOT NULL DEFAULT '',
    added     TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS blacklist_users (
    user_id TEXT PRIMARY KEY,
    reason  TEXT NOT NULL DEFAULT '',
    added   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS automod_global (
    id           INTEGER PRIMARY KEY DEFAULT 1,
    banned_words TEXT[]   NOT NULL DEFAULT '{}',
    updated_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS builder_jobs (
    id         SERIAL PRIMARY KEY,
    guild_id   TEXT NOT NULL,
    payload    JSONB NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',
    error      TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ────────────────────────────────────────────
-- Creator Features: Credits & Rewards
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS users_credits (
    discord_id  TEXT PRIMARY KEY,
    username    TEXT NOT NULL,
    credits     INTEGER NOT NULL DEFAULT 0,
    total_earned INTEGER NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reward_tiers (
    id              SERIAL PRIMARY KEY,
    reward_type     TEXT NOT NULL,
    reward_name     TEXT NOT NULL,
    cost_credits    INTEGER NOT NULL,
    duration_days   INTEGER,
    description     TEXT,
    icon            TEXT,
    position        INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS user_quest_progress (
    discord_id      TEXT NOT NULL,
    quest_type      TEXT NOT NULL,
    completed_count INTEGER NOT NULL DEFAULT 0,
    last_completed  TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (discord_id, quest_type)
);

CREATE TABLE IF NOT EXISTS user_rewards_redeemed (
    id              SERIAL PRIMARY KEY,
    discord_id      TEXT NOT NULL,
    reward_type     TEXT NOT NULL,
    reward_name     TEXT NOT NULL,
    cost_credits    INTEGER NOT NULL,
    redeemed_at     TIMESTAMPTZ DEFAULT NOW(),
    expires_at      TIMESTAMPTZ
);

-- ────────────────────────────────────────────
-- Creator Features: Server Showcase & YouTube
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS creator_features (
    server_id       TEXT PRIMARY KEY REFERENCES servers(server_id) ON DELETE CASCADE,
    creator_user_id TEXT NOT NULL,
    youtube_channel_id TEXT,
    youtube_feed_url TEXT,
    content_drop_channel INTEGER,
    last_rss_check  TIMESTAMPTZ,
    subscriber_role_id INTEGER,
    member_only_channel INTEGER,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS server_showcase (
    server_id       TEXT PRIMARY KEY REFERENCES servers(server_id) ON DELETE CASCADE,
    slug            TEXT UNIQUE NOT NULL,
    seo_title       TEXT,
    seo_description TEXT,
    og_image_url    TEXT,
    featured        BOOLEAN DEFAULT FALSE,
    featured_until  TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ads (
    ad_id        SERIAL PRIMARY KEY,
    server_id    TEXT NOT NULL REFERENCES servers(server_id) ON DELETE CASCADE,
    creator_id   TEXT NOT NULL,
    plan         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    cost_credits INTEGER NOT NULL DEFAULT 0,
    started_at   TIMESTAMPTZ DEFAULT NOW(),
    expires_at   TIMESTAMPTZ,
    created_at   TIMESTAMPTZ DEFAULT NOW(),
    updated_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ads_expires_at ON ads (expires_at);

CREATE TABLE IF NOT EXISTS analytics_events (
    id              SERIAL PRIMARY KEY,
    server_id       TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    event_data      JSONB,
    recorded_at     TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_analytics_server_time
    ON analytics_events(server_id, recorded_at DESC);

CREATE INDEX IF NOT EXISTS idx_users_credits_updated
    ON users_credits(updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_creator_features_channel
    ON creator_features(youtube_channel_id);
"""


async def init_db() -> None:
    """Create all tables. Safe to call every startup — uses IF NOT EXISTS."""
    pool = await get_pool()
    async with pool.acquire() as db:
        await db.execute(SCHEMA)


# ─────────────────────────────────────────────
# Servers
# ─────────────────────────────────────────────

async def db_add_server(
    server_id: str,
    name: str,
    niche: str,
    size_tier: str,
    description: str = "",
    language: str = "English",
    short_description: str = "",
    icon_url: str = "",
    member_count: int = 0,
) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO servers
                (server_id, name, niche, size_tier, short_description, description, language, icon_url, member_count)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            ON CONFLICT (server_id) DO NOTHING
            """,
            server_id, name, niche, size_tier, short_description, description, language, icon_url, member_count,
        )


async def db_sync_guild(guild) -> None:
    """Update live guild data (icon, member count, name) in DB."""
    icon_url = str(guild.icon.url) if guild.icon else ""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            UPDATE servers
               SET name = $1, icon_url = $2, member_count = $3
             WHERE server_id = $4
            """,
            guild.name, icon_url, guild.member_count or 0, str(guild.id),
        )


async def db_remove_server(server_id: str) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            "DELETE FROM servers WHERE server_id = $1",
            server_id,
        )


async def db_update_server(server_id: str, field: str, value: str) -> None:
    allowed = {"name", "niche", "size_tier", "description", "language", "invite_link"}
    if field not in allowed:
        raise ValueError(f"Invalid field: {field!r}")
    async with (await get_pool()).acquire() as db:
        await db.execute(
            f"UPDATE servers SET {field} = $1 WHERE server_id = $2",
            value, server_id,
        )


async def db_get_server(server_id: str) -> dict | None:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM servers WHERE server_id = $1",
            server_id,
        )
        return dict(row) if row else None


async def db_get_all_servers() -> list[dict]:
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch("SELECT * FROM servers")
        return [dict(r) for r in rows]


async def db_server_exists(server_id: str) -> bool:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT 1 FROM servers WHERE server_id = $1",
            server_id,
        )
        return row is not None


# ─────────────────────────────────────────────
# Stats
# ─────────────────────────────────────────────

async def db_update_stats(
    server_id: str,
    *,
    joins: int = 0,
    leaves: int = 0,
) -> None:
    today = datetime.date.today().isoformat()

    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT joins, leaves FROM stats WHERE server_id = $1 AND stat_date = $2",
            server_id, today,
        )

        if row:
            joins  += row["joins"]
            leaves += row["leaves"]

        # Keep a rolling 7-day window
        cutoff = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
        await db.execute(
            "DELETE FROM stats WHERE server_id = $1 AND stat_date < $2",
            server_id, cutoff,
        )

        retention = max(0.0, 100.0 - (leaves / joins * 100.0)) if joins > 0 else 0.0

        await db.execute(
            """
            INSERT INTO stats
                (server_id, day_offset, joins, leaves, retention, stat_date)
            VALUES ($1, 0, $2, $3, $4, $5)
            ON CONFLICT (server_id, stat_date)
            DO UPDATE SET
                joins     = EXCLUDED.joins,
                leaves    = EXCLUDED.leaves,
                retention = EXCLUDED.retention
            """,
            server_id, joins, leaves, retention, today,
        )


async def db_get_weekly_stats(server_id: str) -> list[dict]:
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT * FROM stats
            WHERE server_id = $1
            ORDER BY stat_date ASC
            LIMIT 7
            """,
            server_id,
        )
        return [dict(r) for r in rows]


async def db_get_30d_stats(server_id: str) -> list[dict]:
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT
                stat_date  AS date,
                joins,
                leaves
            FROM stats
            WHERE server_id = $1
              AND stat_date >= CURRENT_DATE - INTERVAL '29 days'
            ORDER BY stat_date ASC
            """,
            server_id,
        )
        return [dict(r) for r in rows]


# ─────────────────────────────────────────────
# Premium
# ─────────────────────────────────────────────

async def db_is_premium(server_id: str) -> bool:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT expiry FROM premium WHERE server_id = $1",
            server_id,
        )
    if not row:
        return False
    expiry = row["expiry"]
    if expiry is None:
        return True  # lifetime
    return datetime.date.today().isoformat() <= expiry


async def db_set_premium(server_id: str, days: int | None = None) -> None:
    granted = datetime.date.today().isoformat()
    expiry  = None
    if days:
        expiry = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()

    async with (await get_pool()).acquire() as db:
        # Ensure server row exists (prevents FK violation)
        await db.execute(
            """
            INSERT INTO servers (server_id, name, description, invite_link, niche, size_tier)
            VALUES ($1, 'Unknown Server', '', '', 'general', 'small')
            ON CONFLICT (server_id) DO NOTHING
            """,
            server_id,
        )
        await db.execute(
            """
            INSERT INTO premium (server_id, granted, expiry)
            VALUES ($1, $2, $3)
            ON CONFLICT (server_id)
            DO UPDATE SET granted = EXCLUDED.granted, expiry = EXCLUDED.expiry
            """,
            server_id, granted, expiry,
        )


async def db_revoke_premium(server_id: str) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            "DELETE FROM premium WHERE server_id = $1",
            server_id,
        )


async def db_get_premium_entry(server_id: str) -> dict | None:
    """Returns the raw premium row (server_id, granted, expiry) or None."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM premium WHERE server_id = $1",
            server_id,
        )
        return dict(row) if row else None


async def db_is_user_premium(user_id: str) -> bool:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT expiry FROM premium_users WHERE user_id = $1",
            user_id,
        )
    if not row:
        return False
    expiry = row["expiry"]
    if expiry is None:
        return True
    return datetime.date.today().isoformat() <= expiry


async def db_set_user_premium(user_id: str, days: int | None = None) -> None:
    granted = datetime.date.today().isoformat()
    expiry  = None
    if days:
        expiry = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()

    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO premium_users (user_id, granted, expiry)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id)
            DO UPDATE SET granted = EXCLUDED.granted, expiry = EXCLUDED.expiry
            """,
            user_id, granted, expiry,
        )


async def db_revoke_user_premium(user_id: str) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            "DELETE FROM premium_users WHERE user_id = $1",
            user_id,
        )


async def db_get_user_premium_entry(user_id: str) -> dict | None:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM premium_users WHERE user_id = $1",
            user_id,
        )
        return dict(row) if row else None


# ─────────────────────────────────────────────
# Collabs
# ─────────────────────────────────────────────

async def db_add_collab(collab: dict) -> None:
    """
    Expected collab dict keys:
        collab_id, from_id, from_name, from_user_id,
        to_id, to_name, collab_type, message, sent, status
    """
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO collabs
                (collab_id, from_id, from_name, from_user_id,
                 to_id, to_name, collab_type, message, sent, status)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            ON CONFLICT (collab_id) DO NOTHING
            """,
            collab["collab_id"],
            collab["from_id"],
            collab["from_name"],
            str(collab["from_user_id"]),
            collab["to_id"],
            collab["to_name"],
            collab["collab_type"],
            collab.get("message", ""),
            collab["sent"],
            collab.get("status", "pending"),
        )


async def db_get_collab(collab_id: str) -> dict | None:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM collabs WHERE collab_id = $1",
            collab_id,
        )
        return dict(row) if row else None


async def db_resolve_collab(collab_id: str, status: str) -> None:
    """Mark a collab request as 'accepted' or 'declined'."""
    resolved = datetime.date.today().isoformat()
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            UPDATE collabs
            SET status = $1, resolved = $2
            WHERE collab_id = $3
            """,
            status, resolved, collab_id,
        )


async def db_get_pending_collabs(server_id: str) -> dict[str, list[dict]]:
    """Returns {"sent": [...], "received": [...]} of all pending collabs for a server."""
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT * FROM collabs
            WHERE (from_id = $1 OR to_id = $1)
              AND status = 'pending'
            ORDER BY sent DESC
            """,
            server_id,
        )
    all_rows = [dict(r) for r in rows]
    return {
        "sent":     [r for r in all_rows if r["from_id"] == server_id],
        "received": [r for r in all_rows if r["to_id"]   == server_id],
    }


# ─────────────────────────────────────────────
# Milestones
# ─────────────────────────────────────────────

MILESTONE_COLS = {1000: "rewarded_1k", 5000: "rewarded_5k", 10000: "rewarded_10k",
                 25000: "rewarded_25k", 50000: "rewarded_50k", 100000: "rewarded_100k"}


async def db_get_milestone(server_id: str) -> dict | None:
    """Returns milestone config row or None."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow("SELECT * FROM milestones WHERE server_id = $1", server_id)
    return dict(row) if row else None


async def db_set_milestone_channel(server_id: str, channel_id: int) -> None:
    """Set (or update) the celebration channel."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO milestones (server_id, channel_id)
            VALUES ($1, $2)
            ON CONFLICT (server_id) DO UPDATE SET channel_id = EXCLUDED.channel_id
            """,
            server_id, channel_id,
        )


async def db_has_milestone_reward(server_id: str, threshold: int) -> bool:
    """Check if server has already received a reward for this threshold."""
    col = MILESTONE_COLS.get(threshold)
    if not col:
        return False
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(f"SELECT {col} FROM milestones WHERE server_id = $1", server_id)
    return bool(row and row[col])


async def db_set_milestone_reward(server_id: str, threshold: int) -> None:
    """Mark that a milestone reward has been given (idempotent)."""
    col = MILESTONE_COLS.get(threshold)
    if not col:
        return
    async with (await get_pool()).acquire() as db:
        await db.execute(
            f"UPDATE milestones SET {col} = TRUE WHERE server_id = $1",
            server_id,
        )


async def db_remove_milestone(server_id: str) -> None:
    """Disable milestone celebrations for a server."""
    async with (await get_pool()).acquire() as db:
        await db.execute("DELETE FROM milestones WHERE server_id = $1", server_id)


async def db_get_all_milestones() -> list[dict]:
    """All milestone config rows — used by background loop."""
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch("SELECT * FROM milestones")
    return [dict(r) for r in rows]


# ─────────────────────────────────────────────
# Blacklists
# ─────────────────────────────────────────────

async def db_blacklist_server(server_id: str, reason: str = "") -> None:
    today = datetime.date.today().isoformat()
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO blacklist_servers (server_id, reason, added)
            VALUES ($1, $2, $3)
            ON CONFLICT (server_id) DO UPDATE SET reason = EXCLUDED.reason, added = EXCLUDED.added
            """,
            server_id, reason or '', today,
        )


async def db_unblacklist_server(server_id: str) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            "DELETE FROM blacklist_servers WHERE server_id = $1",
            server_id,
        )


async def db_is_server_blacklisted(server_id: str) -> bool:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT 1 FROM blacklist_servers WHERE server_id = $1",
            server_id,
        )
        return row is not None


async def db_blacklist_user(user_id: str, reason: str = "") -> None:
    today = datetime.date.today().isoformat()
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO blacklist_users (user_id, reason, added)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id) DO UPDATE SET reason = EXCLUDED.reason, added = EXCLUDED.added
            """,
            user_id, reason, today,
        )


async def db_unblacklist_user(user_id: str) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            "DELETE FROM blacklist_users WHERE user_id = $1",
            user_id,
        )


async def db_is_user_blacklisted(user_id: str) -> bool:
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT 1 FROM blacklist_users WHERE user_id = $1",
            user_id,
        )
        return row is not None


# ─────────────────────────────────────────────
# Discovery
# ─────────────────────────────────────────────

async def db_get_servers_by_niche(niche: str, exclude_id: str) -> list[dict]:
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT * FROM servers
            WHERE LOWER(niche) = LOWER($1)
              AND server_id   != $2
              AND invite_link != ''
            """,
            niche, exclude_id,
        )
        return [dict(r) for r in rows]


# ─────────────────────────────────────────────
# Entry point — run once to initialise tables
# ─────────────────────────────────────────────

if __name__ == "__main__":
    asyncio.run(init_db())
    print("Database tables created / verified.")


# ─────────────────────────────────────────────
# Global Automod (banned word list)
# ─────────────────────────────────────────────

_banned_cache: list[str] = []
_banned_cache_ts: float  = 0.0

async def db_get_banned_words() -> list[str]:
    """Return the global banned word list. Cached for 60s."""
    import time
    global _banned_cache, _banned_cache_ts
    if time.time() - _banned_cache_ts < 60 and _banned_cache is not None:
        return _banned_cache
    try:
        async with (await get_pool()).acquire() as db:
            row = await db.fetchrow("SELECT banned_words FROM automod_global WHERE id = 1")
            _banned_cache    = list(row["banned_words"]) if row else []
            _banned_cache_ts = time.time()
    except Exception:
        pass
    return _banned_cache


def contains_banned_word(text: str, banned: list[str]) -> str | None:
    """Return the matched banned word/phrase if found in text, else None."""
    lower = text.lower()
    for word in banned:
        if word and word in lower:
            return word
    return None


# ─────────────────────────────────────────────
# Credits System
# ─────────────────────────────────────────────

async def db_get_user_credits(discord_id: str) -> dict | None:
    """Get user's credit balance and stats."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM users_credits WHERE discord_id = $1",
            discord_id,
        )
        return dict(row) if row else None


async def db_init_user_credits(discord_id: str, username: str) -> None:
    """Create user credits record (idempotent)."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO users_credits (discord_id, username, credits, total_earned)
            VALUES ($1, $2, 0, 0)
            ON CONFLICT (discord_id) DO NOTHING
            """,
            discord_id, username,
        )


async def db_add_credits(discord_id: str, amount: int, source: str = "manual") -> int:
    """Add credits and return new balance."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            """
            UPDATE users_credits
            SET credits = credits + $2,
                total_earned = total_earned + $2,
                updated_at = NOW()
            WHERE discord_id = $1
            RETURNING credits
            """,
            discord_id, amount,
        )
        return row["credits"] if row else 0


async def db_subtract_credits(discord_id: str, amount: int) -> tuple[bool, int]:
    """Subtract credits. Returns (success, new_balance)."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            """
            SELECT credits FROM users_credits WHERE discord_id = $1
            """,
            discord_id,
        )
        if not row or row["credits"] < amount:
            return False, row["credits"] if row else 0
        
        result = await db.fetchrow(
            """
            UPDATE users_credits
            SET credits = credits - $2,
                updated_at = NOW()
            WHERE discord_id = $1
            RETURNING credits
            """,
            discord_id, amount,
        )
        return True, result["credits"] if result else 0


async def db_set_credits(discord_id: str, amount: int) -> None:
    """Set credits to exact amount."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            UPDATE users_credits
            SET credits = $2, updated_at = NOW()
            WHERE discord_id = $1
            """,
            discord_id, amount,
        )


# ─────────────────────────────────────────────
# Ads/Paid Promotion
# ─────────────────────────────────────────────

async def db_create_ad(server_id: str, creator_id: str, plan: str, cost_credits: int, duration_days: int) -> dict | None:
    """Create a paid promotion ad record."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            """
            INSERT INTO ads (server_id, creator_id, plan, cost_credits, status, started_at, expires_at)
            VALUES ($1, $2, $3, $4, 'active', NOW(),
                    CASE WHEN $5 > 0 THEN NOW() + ($5 || ' days')::interval ELSE NULL END)
            RETURNING *
            """,
            server_id, creator_id, plan, cost_credits, duration_days,
        )
        return dict(row) if row else None


async def db_get_active_ads() -> list[dict]:
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT a.*, s.name AS server_name, s.niche, s.invite_link
            FROM ads a
            JOIN servers s ON s.server_id = a.server_id
            WHERE a.status = 'active' AND (a.expires_at IS NULL OR a.expires_at > NOW())
            ORDER BY a.expires_at NULLS LAST, a.created_at DESC
            """
        )
        return [dict(r) for r in rows]


async def db_mark_ad_expired(ad_id: int) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            UPDATE ads
            SET status = 'expired', updated_at = NOW()
            WHERE ad_id = $1
            """,
            ad_id,
        )

        return dict(row) if row else None

async def db_get_active_ads() -> list[dict]:
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT a.*, s.name AS server_name, s.niche, s.invite_link
            FROM ads a
            JOIN servers s ON s.server_id = a.server_id
            WHERE a.status = 'active' AND (a.expires_at IS NULL OR a.expires_at > NOW())
            ORDER BY a.expires_at NULLS LAST, a.created_at DESC
            """
        )
        return [dict(r) for r in rows]

async def db_mark_ad_expired(ad_id: int) -> None:
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            UPDATE ads
            SET status = 'expired', updated_at = NOW()
            WHERE ad_id = $1
            """,
            ad_id,
        )


# ─────────────────────────────────────────────
# Reward Tiers
# ─────────────────────────────────────────────

async def db_get_reward_tiers() -> list[dict]:
    """Get all available reward tiers."""
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            "SELECT * FROM reward_tiers ORDER BY position ASC"
        )
        return [dict(r) for r in rows]


async def db_init_default_rewards() -> None:
    """Initialize default reward tiers (idempotent)."""
    defaults = [
        ("premium", "1 Week Premium", 300, 7, "Active for 7 days", "🚀", 1),
        ("premium", "1 Month Premium", 1000, 30, "Active for 30 days", "⭐", 2),
        ("featured", "Featured (24h)", 150, 1, "Feature server on homepage", "🎯", 3),
        ("boost_bump", "Boosted Bump", 75, 1, "Next bump goes to top", "💫", 4),
        ("custom_color", "Custom Embed Color", 200, None, "Customize embed color", "🎨", 5),
    ]
    async with (await get_pool()).acquire() as db:
        for reward_type, reward_name, cost, days, desc, icon, pos in defaults:
            await db.execute(
                """
                INSERT INTO reward_tiers (reward_type, reward_name, cost_credits, duration_days, description, icon, position)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT DO NOTHING
                """,
                reward_type, reward_name, cost, days, desc, icon, pos,
            )


async def db_redeem_reward(discord_id: str, reward_id: int) -> tuple[bool, str]:
    """Redeem a reward. Returns (success, message)."""
    async with (await get_pool()).acquire() as db:
        reward = await db.fetchrow(
            "SELECT * FROM reward_tiers WHERE id = $1",
            reward_id,
        )
        if not reward:
            return False, "Reward not found"
        
        user = await db.fetchrow(
            "SELECT credits FROM users_credits WHERE discord_id = $1",
            discord_id,
        )
        if not user or user["credits"] < reward["cost_credits"]:
            return False, f"Insufficient credits. Need {reward['cost_credits']}, have {user['credits'] if user else 0}"
        
        # Deduct credits and record redemption
        await db.execute(
            "UPDATE users_credits SET credits = credits - $2 WHERE discord_id = $1",
            discord_id, reward["cost_credits"],
        )
        await db.execute(
            """
            INSERT INTO user_rewards_redeemed (discord_id, reward_type, reward_name, cost_credits, expires_at)
            VALUES ($1, $2, $3, $4, CASE WHEN $5 > 0 THEN NOW() + INTERVAL '1 day' * $5 ELSE NULL END)
            """,
            discord_id, reward["reward_type"], reward["reward_name"], reward["cost_credits"], reward["duration_days"] or 0,
        )
        return True, f"Redeemed {reward['reward_name']}!"


# ─────────────────────────────────────────────
# Quest Progress
# ─────────────────────────────────────────────

async def db_increment_quest(discord_id: str, quest_type: str) -> int:
    """Increment quest completion. Returns new count."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            """
            INSERT INTO user_quest_progress (discord_id, quest_type, completed_count, last_completed)
            VALUES ($1, $2, 1, NOW())
            ON CONFLICT (discord_id, quest_type)
            DO UPDATE SET completed_count = completed_count + 1, last_completed = NOW()
            RETURNING completed_count
            """,
            discord_id, quest_type,
        )
        return row["completed_count"] if row else 1


async def db_get_quest_progress(discord_id: str, quest_type: str) -> dict | None:
    """Get quest completion progress."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM user_quest_progress WHERE discord_id = $1 AND quest_type = $2",
            discord_id, quest_type,
        )
        return dict(row) if row else None


# ─────────────────────────────────────────────
# Creator Features (YouTube/RSS)
# ─────────────────────────────────────────────

async def db_setup_creator_features(
    server_id: str,
    creator_user_id: str,
    youtube_channel_id: str = None,
    youtube_feed_url: str = None,
) -> None:
    """Initialize YouTube/RSS for a server."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO creator_features (server_id, creator_user_id, youtube_channel_id, youtube_feed_url, last_rss_check)
            VALUES ($1, $2, $3, $4, NOW())
            ON CONFLICT (server_id)
            DO UPDATE SET youtube_channel_id = COALESCE($3, youtube_channel_id),
                         youtube_feed_url = COALESCE($4, youtube_feed_url)
            """,
            server_id, creator_user_id, youtube_channel_id, youtube_feed_url,
        )


async def db_set_content_drop_channel(server_id: str, channel_id: int) -> None:
    """Set the channel for YouTube content drop alerts."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO creator_features (server_id, creator_user_id, content_drop_channel)
            VALUES ($1, '', $2)
            ON CONFLICT (server_id)
            DO UPDATE SET content_drop_channel = $2
            """,
            server_id, channel_id,
        )


async def db_get_creator_features(server_id: str) -> dict | None:
    """Get YouTube/RSS config for a server."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM creator_features WHERE server_id = $1",
            server_id,
        )
        return dict(row) if row else None


async def db_get_all_youtube_feeds() -> list[dict]:
    """Get all servers with YouTube RSS feeds (for background polling)."""
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            "SELECT * FROM creator_features WHERE youtube_feed_url IS NOT NULL"
        )
        return [dict(r) for r in rows]


async def db_update_rss_check_time(server_id: str) -> None:
    """Update last RSS check timestamp."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            "UPDATE creator_features SET last_rss_check = NOW() WHERE server_id = $1",
            server_id,
        )


# ─────────────────────────────────────────────
# Server Showcase (SEO & Individual Pages)
# ─────────────────────────────────────────────

async def db_create_server_showcase(
    server_id: str,
    slug: str,
    seo_title: str = None,
    seo_description: str = None,
) -> None:
    """Create individual server showcase page (SEO-friendly)."""
    server = await db_get_server(server_id)
    if not server:
        return
    
    seo_title = seo_title or f"{server['name']} — Nebula Network"
    seo_description = seo_description or server.get("short_description", "Join us on the Nebula Discord network!")
    og_image = server.get("icon_url", "")
    
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO server_showcase (server_id, slug, seo_title, seo_description, og_image_url)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (server_id)
            DO UPDATE SET slug = $2, seo_title = $3, seo_description = $4, og_image_url = $5, updated_at = NOW()
            """,
            server_id, slug, seo_title, seo_description, og_image,
        )


async def db_get_server_showcase(slug: str) -> dict | None:
    """Get server showcase by slug."""
    async with (await get_pool()).acquire() as db:
        row = await db.fetchrow(
            "SELECT * FROM server_showcase WHERE slug = $1",
            slug,
        )
        return dict(row) if row else None


async def db_get_featured_servers(limit: int = 10) -> list[dict]:
    """Get featured servers for homepage."""
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(
            """
            SELECT s.*, ss.slug, ss.seo_title
            FROM server_showcase ss
            JOIN servers s ON ss.server_id = s.server_id
            WHERE ss.featured = TRUE AND (ss.featured_until IS NULL OR ss.featured_until > NOW())
            ORDER BY ss.featured_until DESC NULLS LAST
            LIMIT $1
            """,
            limit,
        )
        return [dict(r) for r in rows]


async def db_set_featured_server(server_id: str, days: int = 1) -> None:
    """Feature a server on homepage."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            UPDATE server_showcase
            SET featured = TRUE, featured_until = NOW() + INTERVAL '1 day' * $2
            WHERE server_id = $1
            """,
            server_id, days,
        )


# ─────────────────────────────────────────────
# Analytics Events
# ─────────────────────────────────────────────

async def db_record_analytics_event(
    server_id: str,
    event_type: str,
    event_data: dict = None,
) -> None:
    """Record an analytics event (joins, content drop correlation, etc)."""
    async with (await get_pool()).acquire() as db:
        await db.execute(
            """
            INSERT INTO analytics_events (server_id, event_type, event_data)
            VALUES ($1, $2, $3)
            """,
            server_id, event_type, json.dumps(event_data or {}),
        )


async def db_get_analytics_events(server_id: str, event_type: str = None, days: int = 7) -> list[dict]:
    """Get analytics events for a server (last N days)."""
    query = """
        SELECT * FROM analytics_events
        WHERE server_id = $1
          AND recorded_at >= NOW() - INTERVAL '1 day' * $2
    """
    params = [server_id, days]
    
    if event_type:
        query += " AND event_type = $3"
        params.append(event_type)
    
    query += " ORDER BY recorded_at DESC"
    
    async with (await get_pool()).acquire() as db:
        rows = await db.fetch(query, *params)
        return [dict(r) for r in rows]


async def db_get_join_correlation_window(server_id: str, hours: int = 24) -> tuple[int, list[str]]:
    """Get joins in last N hours and any content drop events."""
    async with (await get_pool()).acquire() as db:
        joins = await db.fetchval(
            """
            SELECT COALESCE(SUM(joins), 0) FROM stats
            WHERE server_id = $1 AND stat_date >= CURRENT_DATE - INTERVAL '1 hour' * $2
            """,
            server_id, hours,
        )
        events = await db.fetch(
            """
            SELECT event_data FROM analytics_events
            WHERE server_id = $1 AND event_type = 'content_drop'
              AND recorded_at >= NOW() - INTERVAL '1 hour' * $2
            """,
            server_id, hours,
        )
        return joins or 0, [dict(e.get("event_data", {})) for e in events]