"""
test_db.py -- Nebula by Server Builders
Run this to verify your Supabase database connection and all functions work.

Usage:
    python test_db.py
"""

import asyncio
import datetime
import os
import sys

# Fix Windows ProactorEventLoop SSL teardown noise
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from dotenv import load_dotenv
load_dotenv()

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

passed = 0
failed = 0


def ok(label, detail=""):
    global passed
    passed += 1
    print(f"  {GREEN}v{RESET}  {label}" + (f"  {YELLOW}({detail}){RESET}" if detail else ""))


def fail(label, err=""):
    global failed
    failed += 1
    print(f"  {RED}x{RESET}  {label}" + (f"\n       {RED}{err}{RESET}" if err else ""))


def section(title):
    print(f"\n{BOLD}{CYAN}-- {title} {'-'*(50-len(title))}{RESET}")


async def run_tests():
    section("Pre-flight checks")

    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        fail("DATABASE_URL found in .env", "Not set! Add DATABASE_URL=postgresql://... to your .env file")
        print(f"\n{RED}Cannot continue -- DATABASE_URL is missing.{RESET}\n")
        sys.exit(1)
    masked = db_url[:30] + "..." if len(db_url) > 30 else db_url
    ok("DATABASE_URL found in .env", masked)

    try:
        from db import (
            init_db, get_pool,
            db_add_server, db_get_server, db_server_exists,
            db_update_server, db_remove_server, db_get_all_servers,
            db_update_stats, db_get_weekly_stats,
            db_is_premium, db_set_premium, db_revoke_premium, db_get_premium_entry,
            db_add_collab, db_get_collab, db_resolve_collab, db_get_pending_collabs,
            db_get_milestone, db_set_milestone_channel,
            db_add_triggered_milestone, db_remove_milestone, db_get_all_milestones,
            db_blacklist_server, db_unblacklist_server, db_is_server_blacklisted,
            db_blacklist_user, db_unblacklist_user, db_is_user_blacklisted,
            db_get_servers_by_niche,
        )
        ok("db.py imported successfully")
    except ImportError as e:
        fail("db.py import failed", str(e))
        sys.exit(1)

    section("Database connection")

    try:
        await init_db()
        ok("Connected to Supabase and tables verified")
    except Exception as e:
        fail("Could not connect to Supabase", str(e))
        print(f"\n{RED}Cannot continue -- check your DATABASE_URL and Supabase project status.{RESET}\n")
        sys.exit(1)

    TEST_SERVER  = "TEST_SERVER_999999999"
    TEST_SERVER2 = "TEST_SERVER_888888888"
    TEST_USER    = "TEST_USER_777777777"
    TEST_COLLAB  = "TEST_COLLAB_aabbccdd"

    # Clean up any leftover data from a previous interrupted test run
    try:
        pool = await get_pool()
        async with pool.acquire() as db:
            await db.execute("DELETE FROM servers WHERE server_id IN ($1,$2)", TEST_SERVER, TEST_SERVER2)
            await db.execute("DELETE FROM collabs WHERE collab_id = $1", TEST_COLLAB)
            await db.execute("DELETE FROM premium WHERE server_id = $1", TEST_SERVER)
            await db.execute("DELETE FROM milestones WHERE server_id = $1", TEST_SERVER)
            await db.execute("DELETE FROM blacklist_servers WHERE server_id = $1", TEST_SERVER)
            await db.execute("DELETE FROM blacklist_users WHERE user_id = $1", TEST_USER)
            await db.execute("DELETE FROM stats WHERE server_id = $1", TEST_SERVER)
    except Exception:
        pass  # Nothing to clean, that's fine

    # ── Servers ───────────────────────────────────────────────────────────────
    section("Servers")

    try:
        await db_add_server(TEST_SERVER, "Test Server", "gaming", "small", "A test server", "English")
        ok("db_add_server()")
    except Exception as e:
        fail("db_add_server()", str(e))

    try:
        s = await db_get_server(TEST_SERVER)
        assert s is not None and s["name"] == "Test Server"
        ok("db_get_server()", f"name={s['name']}")
    except Exception as e:
        fail("db_get_server()", str(e))

    try:
        exists = await db_server_exists(TEST_SERVER)
        assert exists is True
        ok("db_server_exists() -> True")
    except Exception as e:
        fail("db_server_exists()", str(e))

    try:
        await db_update_server(TEST_SERVER, "niche", "music")
        s = await db_get_server(TEST_SERVER)
        assert s["niche"] == "music"
        ok("db_update_server()", "niche updated to music")
    except Exception as e:
        fail("db_update_server()", str(e))

    try:
        await db_update_server(TEST_SERVER, "invite_link", "https://discord.gg/test")
        ok("db_update_server() invite_link")
    except Exception as e:
        fail("db_update_server() invite_link", str(e))

    try:
        await db_add_server(TEST_SERVER2, "Test Server 2", "gaming", "medium", "Another test", "English")
        await db_update_server(TEST_SERVER2, "invite_link", "https://discord.gg/test2")
        ok("db_add_server() second server for discovery test")
    except Exception as e:
        fail("db_add_server() second server", str(e))

    try:
        all_servers = await db_get_all_servers()
        assert isinstance(all_servers, list)
        ok("db_get_all_servers()", f"{len(all_servers)} servers total")
    except Exception as e:
        fail("db_get_all_servers()", str(e))

    # ── Stats ─────────────────────────────────────────────────────────────────
    section("Stats")

    try:
        await db_update_stats(TEST_SERVER, joins=10, leaves=2)
        ok("db_update_stats() -- initial write (10 joins, 2 leaves)")
    except Exception as e:
        fail("db_update_stats() initial", str(e))

    try:
        await db_update_stats(TEST_SERVER, joins=5, leaves=1)
        ok("db_update_stats() -- accumulation (adds to today's total)")
    except Exception as e:
        fail("db_update_stats() accumulation", str(e))

    try:
        weekly = await db_get_weekly_stats(TEST_SERVER)
        assert isinstance(weekly, list) and len(weekly) >= 1
        today = weekly[-1]
        assert today["joins"] == 15, f"Expected 15 joins, got {today['joins']}"
        assert today["leaves"] == 3, f"Expected 3 leaves, got {today['leaves']}"
        assert abs(today["retention"] - 80.0) < 0.1, f"Expected ~80.0% retention, got {today['retention']}"
        ok("db_get_weekly_stats()", f"joins={today['joins']}, leaves={today['leaves']}, retention={today['retention']:.1f}%")
    except AssertionError as e:
        fail("db_get_weekly_stats() values wrong", str(e))
    except Exception as e:
        fail("db_get_weekly_stats()", str(e))

    # ── Premium ───────────────────────────────────────────────────────────────
    section("Premium")

    try:
        before = await db_is_premium(TEST_SERVER)
        assert before is False
        ok("db_is_premium() -> False before grant")
    except Exception as e:
        fail("db_is_premium() before grant", str(e))

    try:
        await db_set_premium(TEST_SERVER, days=30)
        after = await db_is_premium(TEST_SERVER)
        assert after is True
        ok("db_set_premium(days=30) + db_is_premium() -> True")
    except Exception as e:
        fail("db_set_premium()", str(e))

    try:
        entry = await db_get_premium_entry(TEST_SERVER)
        assert entry is not None and "expiry" in entry
        ok("db_get_premium_entry()", f"expiry={entry['expiry']}")
    except Exception as e:
        fail("db_get_premium_entry()", str(e))

    try:
        await db_set_premium(TEST_SERVER, days=0)
        entry = await db_get_premium_entry(TEST_SERVER)
        assert entry["expiry"] is None
        ok("db_set_premium(days=0) -> lifetime (expiry=None)")
    except Exception as e:
        fail("db_set_premium() lifetime", str(e))

    try:
        await db_revoke_premium(TEST_SERVER)
        revoked = await db_is_premium(TEST_SERVER)
        assert revoked is False
        ok("db_revoke_premium() -> db_is_premium() -> False")
    except Exception as e:
        fail("db_revoke_premium()", str(e))

    # ── User Premium ───────────────────────────────────────────────────────────
    try:
        before_user = await db_is_user_premium(TEST_USER)
        assert before_user is False
        ok("db_is_user_premium() -> False before grant")
    except Exception as e:
        fail("db_is_user_premium() before grant", str(e))

    try:
        await db_set_user_premium(TEST_USER, days=30)
        after_user = await db_is_user_premium(TEST_USER)
        assert after_user is True
        ok("db_set_user_premium(days=30) + db_is_user_premium() -> True")
    except Exception as e:
        fail("db_set_user_premium()", str(e))

    try:
        entry = await db_get_user_premium_entry(TEST_USER)
        assert entry is not None and "expiry" in entry
        ok("db_get_user_premium_entry()", f"expiry={entry['expiry']}")
    except Exception as e:
        fail("db_get_user_premium_entry()", str(e))

    try:
        await db_set_user_premium(TEST_USER, days=0)
        entry = await db_get_user_premium_entry(TEST_USER)
        assert entry["expiry"] is None
        ok("db_set_user_premium(days=0) -> lifetime (expiry=None)")
    except Exception as e:
        fail("db_set_user_premium() lifetime", str(e))

    try:
        await db_revoke_user_premium(TEST_USER)
        revoked = await db_is_user_premium(TEST_USER)
        assert revoked is False
        ok("db_revoke_user_premium() -> db_is_user_premium() -> False")
    except Exception as e:
        fail("db_revoke_user_premium()", str(e))

    # ── Collabs ───────────────────────────────────────────────────────────────
    section("Collabs")

    collab_data = {
        "collab_id":    TEST_COLLAB,
        "from_id":      TEST_SERVER,
        "from_name":    "Test Server",
        "from_user_id": "111111111",
        "to_id":        TEST_SERVER2,
        "to_name":      "Test Server 2",
        "collab_type":  "Shoutout",
        "message":      "Hey, want to do a mutual shoutout?",
        "sent":         datetime.date.today().isoformat(),
        "status":       "pending",
    }

    try:
        await db_add_collab(collab_data)
        ok("db_add_collab()")
    except Exception as e:
        fail("db_add_collab()", str(e))

    try:
        c = await db_get_collab(TEST_COLLAB)
        assert c is not None and c["collab_type"] == "Shoutout"
        ok("db_get_collab()", f"type={c['collab_type']}, status={c['status']}")
    except Exception as e:
        fail("db_get_collab()", str(e))

    try:
        pending = await db_get_pending_collabs(TEST_SERVER)
        assert len(pending["sent"]) >= 1, f"Expected >=1 sent, got {pending}"
        ok("db_get_pending_collabs()", f"sent={len(pending['sent'])}, received={len(pending['received'])}")
    except Exception as e:
        fail("db_get_pending_collabs()", str(e))

    try:
        await db_resolve_collab(TEST_COLLAB, "accepted")
        c = await db_get_collab(TEST_COLLAB)
        assert c["status"] == "accepted"
        ok("db_resolve_collab() -> accepted")
    except Exception as e:
        fail("db_resolve_collab()", str(e))

    # ── Milestones ────────────────────────────────────────────────────────────
    section("Milestones")

    try:
        await db_set_milestone_channel(TEST_SERVER, 123456789)
        ok("db_set_milestone_channel()")
    except Exception as e:
        fail("db_set_milestone_channel()", str(e))

    try:
        m = await db_get_milestone(TEST_SERVER)
        assert m is not None and m["channel_id"] == 123456789
        assert isinstance(m["triggered"], list)
        ok("db_get_milestone()", f"channel_id={m['channel_id']}, triggered={m['triggered']}")
    except Exception as e:
        fail("db_get_milestone()", str(e))

    try:
        await db_add_triggered_milestone(TEST_SERVER, 100)
        await db_add_triggered_milestone(TEST_SERVER, 250)
        await db_add_triggered_milestone(TEST_SERVER, 100)  # duplicate -- should not double-add
        m = await db_get_milestone(TEST_SERVER)
        assert m["triggered"].count(100) == 1, "100 should appear exactly once"
        assert 250 in m["triggered"]
        ok("db_add_triggered_milestone()", f"triggered={m['triggered']}")
    except Exception as e:
        fail("db_add_triggered_milestone()", str(e))

    try:
        all_ms = await db_get_all_milestones()
        assert isinstance(all_ms, list)
        ok("db_get_all_milestones()", f"{len(all_ms)} milestone configs")
    except Exception as e:
        fail("db_get_all_milestones()", str(e))

    try:
        await db_remove_milestone(TEST_SERVER)
        m = await db_get_milestone(TEST_SERVER)
        assert m is None
        ok("db_remove_milestone() -> db_get_milestone() -> None")
    except Exception as e:
        fail("db_remove_milestone()", str(e))

    # ── Blacklists ────────────────────────────────────────────────────────────
    section("Blacklists")

    try:
        before = await db_is_server_blacklisted(TEST_SERVER)
        assert before is False
        ok("db_is_server_blacklisted() -> False before blacklist")
    except Exception as e:
        fail("db_is_server_blacklisted() before", str(e))

    try:
        await db_blacklist_server(TEST_SERVER, reason="Test blacklist")
        after = await db_is_server_blacklisted(TEST_SERVER)
        assert after is True
        ok("db_blacklist_server() + db_is_server_blacklisted() -> True")
    except Exception as e:
        fail("db_blacklist_server()", str(e))

    try:
        await db_unblacklist_server(TEST_SERVER)
        cleared = await db_is_server_blacklisted(TEST_SERVER)
        assert cleared is False
        ok("db_unblacklist_server() -> db_is_server_blacklisted() -> False")
    except Exception as e:
        fail("db_unblacklist_server()", str(e))

    try:
        await db_blacklist_user(TEST_USER, reason="Test user blacklist")
        u = await db_is_user_blacklisted(TEST_USER)
        assert u is True
        ok("db_blacklist_user() + db_is_user_blacklisted() -> True")
    except Exception as e:
        fail("db_blacklist_user()", str(e))

    try:
        await db_unblacklist_user(TEST_USER)
        u = await db_is_user_blacklisted(TEST_USER)
        assert u is False
        ok("db_unblacklist_user() -> False")
    except Exception as e:
        fail("db_unblacklist_user()", str(e))

    # ── Discovery ─────────────────────────────────────────────────────────────
    section("Discovery")

    try:
        results = await db_get_servers_by_niche("gaming", exclude_id=TEST_SERVER)
        ids = [r["server_id"] for r in results]
        assert TEST_SERVER2 in ids, f"TEST_SERVER2 not in results: {ids}"
        assert TEST_SERVER not in ids
        ok("db_get_servers_by_niche()", f"{len(results)} result(s) found")
    except Exception as e:
        fail("db_get_servers_by_niche()", str(e))

    # ── Cleanup ───────────────────────────────────────────────────────────────
    section("Cleanup (removing test data)")

    try:
        await db_remove_server(TEST_SERVER)
        await db_remove_server(TEST_SERVER2)
        ok("Test servers removed")
    except Exception as e:
        fail("Cleanup", str(e))

    # ── Summary ───────────────────────────────────────────────────────────────
    total = passed + failed
    print(f"\n{'-' * 54}")
    print(f"  {BOLD}Results: {GREEN}{passed} passed{RESET}{BOLD}  .  {RED}{failed} failed{RESET}{BOLD}  .  {total} total{RESET}")
    print(f"{'-' * 54}\n")

    if failed == 0:
        print(f"  {GREEN}{BOLD}All tests passed -- your database is working correctly.{RESET}\n")
    else:
        print(f"  {RED}{BOLD}{failed} test(s) failed -- see errors above.{RESET}\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_tests())