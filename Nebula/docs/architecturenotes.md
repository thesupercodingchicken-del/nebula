# Nebula — Architecture & API Safety Notes

## Should you use JSON instead of Supabase for anything?

### ✅ Use JSON files for:
- **core.py constants** (already done) — `ALLOWED_USER_IDS`, colour codes, support IDs
- **Word block lists** — if they're global/static, store in a `wordblock.json` file and reload on bot start. Only move to DB if per-server word blocks are needed (which automod already handles per-server in DB)
- **Niche/category lists** — `niches.json` for the list of valid niche names used across bot and website
- **Cooldown durations** — store in `config.json` so you can change them without a code deploy

### ❌ Keep in Supabase (don't move to JSON):
- Everything per-server (server_setup, bump_servers, collabs, milestones, etc.)
- User behaviour data (niche_preferences, blacklists)
- Reports and logs — need to be queryable

### ❌ Should you build your own database?
**No, not right now.** Supabase is the right call at this stage because:
- Free tier is generous (500MB, unlimited API calls)
- You get a REST API for free (used by the dashboard website)
- Row-level security handles website auth
- Building your own DB layer (even SQLite) would add significant complexity and hosting burden

If you ever outgrow Supabase, migrate to a managed Postgres instance (Railway, Neon, Render) — not a custom solution.

---

## Server Profile URLs — Don't Store in DB

Discord invite links change and expire. Instead of storing them, generate them on demand:

```python
# In bot: generate via guild.vanity_url or create a temporary one
invite = await guild.create_invite(max_age=0, max_uses=0, unique=False)
# max_age=0 = never expires, max_uses=0 = unlimited

# Store ONLY the invite code (not full URL):
# e.g. "mgSGZJM6yA" — reconstruct as f"https://discord.gg/{code}"
```

For the listing site, just show the stored invite_link column as-is. When the bot syncs a guild, regenerate the invite and update it. Don't store Discord CDN icon URLs as permanent — they expire. Instead, construct them from the guild ID and icon hash at display time:

```
https://cdn.discordapp.com/icons/{guild_id}/{icon_hash}.png
```

Store `icon_hash` in the DB, not the full URL.

---

## API Safety — Discord Bot Best Practices

### Why bots get banned:
1. **Sending too many messages too fast** — hitting rate limits repeatedly
2. **Mass DMs** — sending unsolicited DMs to members at scale
3. **Scraping member data** — fetching member lists aggressively
4. **Selfbotting patterns** — automating actions that look like a user

### What Nebula does that needs care:

| Feature | Risk | Mitigation in place |
|---|---|---|
| Bump broadcasts | Medium — sends to N channels fast | ✅ 0.5s delay between sends, 30min per-channel cooldown |
| DM affiliation | High — mass DMs to new members | ✅ Only on member join, only if server opted in, only if member has DMs open |
| Collab DMs | Medium | ✅ Moved to dashboard, no longer uses DMs |
| Automod | Low | ✅ Guild-scoped listeners only |

### Rate limit guidelines:
- Discord allows **50 requests/second** globally, **5 requests/second** per route
- The `asyncio.sleep(0.5)` in bump broadcasts keeps you well within limits
- For commands that post messages (bump, collab, logging): always use `await ctx.defer()` before any async work to avoid the 3-second slash command timeout
- Use `self.bot.get_channel()` (cache) before `fetch_channel()` (API call) — already doing this

### Terms of Service compliance:
- ✅ No selfbotting — using bot token only
- ✅ No scraping — only reading data from guilds the bot is in
- ✅ DM affiliation is opt-in per server AND per user (consent button)
- ✅ No storing message content — automod deletes, doesn't log message content long-term
- ⚠️ **Watch**: bulk operations during on_ready (syncing all guilds). Add a small sleep between each guild sync to avoid a burst of API calls at startup

### Recommended startup rate limiting:
```python
# In main.py on_ready, replace:
for guild in self.bot.guilds:
    await db_sync_guild(guild)

# With:
for guild in self.bot.guilds:
    await db_sync_guild(guild)
    await asyncio.sleep(0.1)  # 10 guilds/second max during startup
```

---

## Automod Word Block — Website Integration

The `automod_config` table has a `banned_words` column. The website should:
1. Read this column for the current guild when the automod page loads
2. Allow the admin to edit the word list
3. Save back to Supabase

For **bump broadcasts** — before posting, check if the server's description or name contains any global banned words. The `builder.py` cog and `bump.py` can both call a shared helper:

```python
async def _contains_banned_words(text: str, server_id: str) -> bool:
    pool = await get_pool()
    async with pool.acquire() as db:
        row = await db.fetchrow("SELECT banned_words FROM automod_config WHERE server_id=$1", server_id)
    if not row or not row["banned_words"]:
        return False
    words = [w.strip().lower() for w in row["banned_words"].split(",") if w.strip()]
    text_lower = text.lower()
    return any(w in text_lower for w in words)
```

---

## Collab Message TTL

Messages are deleted after **14 days** by the `_cleanup_loop` in `builder.py`.
Web conversations (collab threads) where there's been no activity for **3 days** can be auto-closed:

```sql
-- Add to cleanup cron in Supabase or in cleanup_loop:
UPDATE collabs SET status = 'expired'
WHERE status = 'accepted'
  AND id IN (
    SELECT c.collab_id FROM collabs c
    LEFT JOIN collab_messages m ON m.collab_id = c.collab_id
    GROUP BY c.collab_id
    HAVING MAX(m.sent_at) < NOW() - INTERVAL '3 days'
       OR COUNT(m.id) = 0
  );
```