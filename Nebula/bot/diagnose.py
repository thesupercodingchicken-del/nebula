"""
diagnose.py — Nebula database connection diagnostics
Run this to find out exactly why Supabase won't connect.

Usage:
    python diagnose.py
"""

import asyncio
import os
import socket
import sys

from dotenv import load_dotenv

load_dotenv()

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def ok(t):   print(f"  {GREEN}✓{RESET}  {t}")
def fail(t): print(f"  {RED}✗{RESET}  {t}")
def warn(t): print(f"  {YELLOW}!{RESET}  {t}")
def info(t): print(f"  {CYAN}→{RESET}  {t}")
def sec(t):  print(f"\n{BOLD}{CYAN}── {t} {'─'*(50-len(t))}{RESET}")


async def main():
    sec("1. Checking DATABASE_URL")

    raw = os.getenv("DATABASE_URL", "")
    if not raw:
        fail("DATABASE_URL is not set in your .env file")
        info("Add this line to your .env file:")
        print("     DATABASE_URL=postgresql://postgres:[PASSWORD]@db.[REF].supabase.co:5432/postgres")
        sys.exit(1)

    ok(f"DATABASE_URL is set: {raw[:40]}...")

    # ── Parse the URL ─────────────────────────────────────────────────────────
    sec("2. Parsing the URL")

    try:
        # Works for postgresql://user:pass@host:port/db
        after_scheme = raw.split("://", 1)[1]          # user:pass@host:port/db
        userinfo, hostpart = after_scheme.rsplit("@", 1)
        host_port, dbname  = hostpart.split("/", 1)
        if ":" in host_port:
            host, port = host_port.rsplit(":", 1)
            port = int(port)
        else:
            host = host_port
            port = 5432

        password = userinfo.split(":", 1)[1] if ":" in userinfo else ""

        ok(f"Host   : {host}")
        ok(f"Port   : {port}")
        ok(f"DB     : {dbname}")

        # Warn about common password mistakes
        if "[YOUR-PASSWORD]" in password or "[PASSWORD]" in password:
            fail("Password still contains the placeholder [YOUR-PASSWORD]")
            info("Replace [YOUR-PASSWORD] with your actual Supabase database password")
            sys.exit(1)

        if not password:
            fail("No password found in the URL")
            info("Format should be: postgresql://postgres:YOURPASSWORD@db.xxx.supabase.co:5432/postgres")
            sys.exit(1)

        ok(f"Password looks set ({len(password)} chars)")

    except Exception as e:
        fail(f"Could not parse DATABASE_URL: {e}")
        info("Expected format: postgresql://postgres:[PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres")
        sys.exit(1)

    # ── DNS resolution ────────────────────────────────────────────────────────
    sec("3. DNS resolution (can your machine find the host?)")

    try:
        ip = socket.gethostbyname(host)
        ok(f"DNS resolved: {host} → {ip}")
    except socket.gaierror as e:
        fail(f"DNS failed: cannot resolve '{host}'")
        fail(f"Error: {e}")
        print()
        warn("This means your machine cannot find the Supabase server.")
        warn("Most likely causes:")
        print()
        print("  1. The project reference in your URL is wrong.")
        info(   "   Go to Supabase → Settings → Database → copy the connection string again fresh.")
        print()
        print("  2. Your Supabase project is paused.")
        info(   "   Go to supabase.com → your project → check if it says 'Paused'.")
        info(   "   Free tier projects pause after 1 week of inactivity. Click 'Restore'.")
        print()
        print("  3. You have no internet or a firewall is blocking the connection.")
        info(   "   Try: ping 8.8.8.8  in your terminal to check basic internet.")
        sys.exit(1)

    # ── TCP connection ────────────────────────────────────────────────────────
    sec("4. TCP connection (can your machine reach port 5432?)")

    try:
        sock = socket.create_connection((host, port), timeout=8)
        sock.close()
        ok(f"TCP connection to {host}:{port} successful")
    except (socket.timeout, OSError) as e:
        fail(f"Cannot reach {host}:{port}")
        fail(f"Error: {e}")
        print()
        warn("Port 5432 is being blocked.")
        warn("Most likely causes:")
        print()
        print("  1. A firewall or antivirus is blocking outbound port 5432.")
        info(   "   Try disabling your firewall/VPN temporarily and run again.")
        print()
        print("  2. Your ISP or network blocks PostgreSQL ports.")
        info(   "   Fix: In Supabase, go to Settings → Database → Connection pooling.")
        info(   "   Use the pooler connection string (port 6543) instead of direct (5432).")
        info(   "   The pooler URL looks like: postgresql://postgres.[REF]:[PASS]@aws-0-eu-west-2.pooler.supabase.com:6543/postgres")
        sys.exit(1)

    # ── Actual asyncpg connection ─────────────────────────────────────────────
    sec("5. Authenticating with asyncpg")

    try:
        import asyncpg
    except ImportError:
        fail("asyncpg is not installed")
        info("Run: pip install asyncpg")
        sys.exit(1)

    try:
        conn = await asyncpg.connect(raw, timeout=10)
        version = await conn.fetchval("SELECT version()")
        await conn.close()
        ok("Authentication successful!")
        ok(f"PostgreSQL version: {version[:40]}...")
    except asyncpg.InvalidPasswordError:
        fail("Wrong password")
        info("Go to Supabase → Settings → Database → Reset database password")
        info("Then update DATABASE_URL in your .env with the new password")
        sys.exit(1)
    except asyncpg.TooManyConnectionsError:
        warn("Connected but too many connections open")
        info("This will resolve itself — free tier has a 60 connection limit")
        info("Restart your bot and try again in a minute")
    except Exception as e:
        fail(f"asyncpg connection failed: {e}")
        info("Try using the connection pooler URL from Supabase instead (see step 4 above)")
        sys.exit(1)

    # ── Final check: tables exist ─────────────────────────────────────────────
    sec("6. Checking tables exist")

    expected = ["servers", "stats", "premium", "collabs",
                "milestones", "blacklist_servers", "blacklist_users"]
    try:
        conn = await asyncpg.connect(raw, timeout=10)
        rows = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        )
        await conn.close()
        existing = {r["tablename"] for r in rows}

        all_good = True
        for t in expected:
            if t in existing:
                ok(f"Table '{t}' exists")
            else:
                fail(f"Table '{t}' is MISSING")
                all_good = False

        if not all_good:
            print()
            warn("Some tables are missing. Run the schema in Supabase SQL Editor:")
            info("1. Go to your Supabase project → SQL Editor → New query")
            info("2. Paste the SCHEMA string from the top of db.py")
            info("3. Click Run")
            print()
            info("Or just run:  python db.py")
            info("That calls init_db() which creates all missing tables automatically.")

    except Exception as e:
        fail(f"Could not check tables: {e}")

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*54}")
    print(f"  {GREEN}{BOLD}All checks passed — run python test_db.py now.{RESET}")
    print(f"{'─'*54}\n")


if __name__ == "__main__":
    asyncio.run(main())