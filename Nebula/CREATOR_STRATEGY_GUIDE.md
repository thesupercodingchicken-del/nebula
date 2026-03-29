# Nebula Creator Strategy — Implementation Guide

**Status:** MVP Ready for Integration
**Date:** March 26, 2026
**Components Completed:** Database, Bot Cogs, Supabase Functions, Server Showcase

---

## 🎯 Strategic Overview

The Nebula creator strategy transforms your Discord bot from a simple server discovery tool into a complete creator ecosystem:

1. **Revenue Model**: Ad-supported credits system + premium rewards
2. **Creator Value**: YouTube RSS integration + analytics correlation + exclusive features
3. **Monetization Path**: Free users earn credits → Premium access → Reduced churn

---

## 📦 What's New

### Database Schema (bot/db.py)
✅ **Added 9 new tables + 40+ functions**

- `users_credits` — User credit balances and earnings
- `reward_tiers` — Premium tier definitions (1-week Premium = 300 credits, etc.)
- `user_quest_progress` — Daily quests and completion tracking
- `user_rewards_redeemed` — Redemption history with expiration
- `creator_features` — YouTube RSS config per server
- `server_showcase` — Individual server pages (SEO-friendly)
- `analytics_events` — Event tracking for joins/content drops
- Indices for performance optimization

**Usage in code:**
```python
from db import (
    db_get_user_credits, db_add_credits, db_subtract_credits,
    db_get_reward_tiers, db_redeem_reward, db_setup_creator_features,
    db_create_server_showcase, db_record_analytics_event,
)
```

### Bot Cogs (bot/cogs/)

#### 1. **credits.py** — User Credit System
Discord commands:
- `/credits` — View balance and earning opportunities
- `/redeem` — Interactive reward redemption UI
- `/dailybonus` — 3-credit daily login bonus

Features:
- User credit initialization
- Reward tier redemption with button interaction
- Daily streak tracking
- Automatic credit deduction on redemption

#### 2. **creator.py** — YouTube RSS & Alerts
Discord commands:
- `/youtube_setup <channel_id>` — Connect YouTube Channel
- `/content_alerts <channel>` — Designate alert channel
- `/creator_package` (admin) — Full creator setup

Features:
- RSS feed polling (15-minute intervals)
- Automatic content drop alerts in designated channel
- Validation of YouTube channel authenticity
- Analytics event recording for correlation analysis

#### 3. **analytics.py** — Analytics & Correlation
Discord commands:
- `/server_analytics` — View 24-hour stats, joins, correlations

Features:
- Content drop event recording
- Join correlation scoring
- Insights recommendations for creators
- Background hourly correlation checks

### Bot Integration

**Updated main.py:**
```python
COGS = [
    # ... existing cogs ...
    "cogs.credits",    # NEW
    "cogs.creator",    # NEW
    "cogs.analytics",  # NEW
]
```

**Updated setup.py:**
```python
# When a server completes setup, automatically create server showcase
await db_create_server_showcase(
    server_id,
    slug,
    seo_title,
    seo_description
)
```

### Website Changes

#### 1. **server-page.html** — Individual Server Showcase
- **URL:** `serverbuilders.gg/server?slug=my-awesome-server`
- **Features:**
  - SEO metadata (Open Graph, meta tags)
  - Dynamic load from Supabase
  - Member count, weekly joins, engagement stats
  - Join button redirects to invite
  - Mobile responsive

#### 2. **Dashboard Credits Section** (to be integrated)
- User credit balance display
- Earning opportunities breakdown
- Redeem UI with reward preview
- Purchase history
- (See integration steps below)

### Supabase Functions (supabase/functions/)

#### 1. **create-server-showcase/index.ts**
Endpoint: `POST /functions/v1/create-server-showcase`
- Generates unique slug from server name
- Creates showcase entry with SEO metadata
- Returns shareable URL

#### 2. **manage-user-credits/index.ts**
Endpoint: `GET/POST /functions/v1/manage-user-credits`
- `?action=get&discord_id=123` — Get user credits
- `?action=add&discord_id=123` (POST) — Add credits
- `?action=redeem&discord_id=123` (POST) — Redeem reward

#### 3. **get-creator-insights/index.ts**
Endpoint: `GET /functions/v1/get-creator-insights?server_id=123`
- Returns 7-day analytics summary
- Join stats, content drops, correlation score
- AI-generated recommendations for creator

---

## 🚀 Quick Integration Steps

### Step 1: Deploy to Production

#### Database Migration
1. **Backup production database first**
2. Run pending migrations (the new schema is in SCHEMA variable in db.py)
3. Initialize default reward tiers:
   ```bash
   python -m bot.db  # Runs init_db()
   ```

#### Install Dependencies
```bash
pip install feedparser>=6.0.10
# Already in requirements.txt
```

#### Deploy Supabase Functions
```bash
supabase functions deploy create-server-showcase
supabase functions deploy manage-user-credits
supabase functions deploy get-creator-insights
```

Set environment variables in Supabase dashboard for each function.

### Step 2: Dashboard Integration

#### Add Credits Page to Dashboard HTML
Insert this into your dashboard sidebar (around credit icons):
```html
<li><a onclick="nav('credits')" data-view="credits">
    <span class="nav-icon">💰</span> Credits & Rewards</a></li>
```

#### Add Credits View HTML (add to dashboard after existing views)
```html
<div data-view="credits" style="display:none">
    <div class="topbar-title">💰 Credits & Rewards</div>
    <div class="content">
        <div class="cards-grid">
            <div class="stat-card">
                <div class="stat-label">Your Balance</div>
                <div class="stat-value" id="credit-balance">—</div>
                <div style="margin-top:8px;font-size:0.75rem;color:var(--subtle)">
                    Total Earned: <span id="credit-total">0</span>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-label">Premium Status</div>
                <div class="stat-value" id="premium-status">Free</div>
            </div>
        </div>

        <div class="panel">
            <div class="panel-header">
                <div class="panel-title">🎁 Available Rewards</div>
            </div>
            <div class="panel-body" id="rewards-list">
                <div class="loading"><p>Loading rewards...</p></div>
            </div>
        </div>
    </div>
</div>
```

#### Add JavaScript to Dashboard
```javascript
// Add to your dashboard's main script section
async function loadCreditsPage() {
    const discordId = parseInt(currentUser.id);
    
    // Get user credits
    const res = await fetch(
        `${SUPABASE_URL}/functions/v1/manage-user-credits?action=get&discord_id=${discordId}`
    );
    const user = await res.json();
    
    document.getElementById('credit-balance').textContent = user.credits.toLocaleString();
    document.getElementById('credit-total').textContent = user.total_earned.toLocaleString();
    
    // Load reward tiers
    const { data: tiers } = await supabase
        .from('reward_tiers')
        .select('*')
        .order('position', { ascending: true });
    
    const html = tiers.map(tier => `
        <div class="reward-card">
            <div style="font-size:1.8rem;margin-bottom:8px">${tier.icon}</div>
            <div style="font-weight:700;margin-bottom:4px">${tier.reward_name}</div>
            <div style="font-size:0.85rem;color:var(--subtle);margin-bottom:8px">
                ${tier.cost_credits} credits
            </div>
            <div style="font-size:0.8rem;color:var(--blue);margin-bottom:12px">
                ${tier.description}
            </div>
            <button onclick="redeemReward(${tier.id})" 
                class="btn btn-primary" 
                ${user.credits < tier.cost_credits ? 'disabled' : ''}>
                Redeem
            </button>
        </div>
    `).join('');
    
    document.getElementById('rewards-list').innerHTML = html;
}

async function redeemReward(rewardId) {
    const discordId = parseInt(currentUser.id);
    const res = await fetch(
        `${SUPABASE_URL}/functions/v1/manage-user-credits?action=redeem&discord_id=${discordId}`,
        {
            method: 'POST',
            body: JSON.stringify({ reward_id: rewardId })
        }
    );
    
    const result = await res.json();
    if (res.ok) {
        showToast(`✅ Redeemed: ${result.reward}!`, 'success');
        loadCreditsPage(); // Refresh
    } else {
        showToast(`❌ ${result.error}`, 'error');
    }
}
```

### Step 3: Test Creator Features

#### Local Testing
1. **Bot Setup**: Add your bot to a test server
2. **YouTube Setup**: Run `/youtube_setup <channel_id>`
   - Get a real YouTube channel ID from creator's URL
   - Bot should validate and create 15-minute RSS poller
3. **Server Showcase**: Visit `http://localhost:5173/server?slug=test-server`
   - Should display server info with SEO metadata

#### Production Launch
1. Deploy bot code changes
2. Run Supabase function deployments
3. Migrate database schema
4. Update dashboard HTML with credits page
5. Test `/credits` command in Discord
6. Test YouTube RSS via `/youtube_setup`

---

## 📊 Reward Tier Structure

Default tiers (initialized automatically):

| Reward | Cost | Duration | Purpose |
|--------|------|----------|---------|
| 1 Week Premium | 300 cr | 7 days | First premium tier |
| 1 Month Premium | 1000 cr | 30 days | Long-term premium |
| Featured (24h) | 150 cr | 1 day | Homepage feature |
| Boosted Bump | 75 cr | 1 use | Bump priority |
| Custom Color | 200 cr | — | Custom embed color |

**How it works:**
- Users earn credits via quests/ads/bumps/referrals
- Credits accumulate in `users_credits` table
- Redeem via `/redeem` command (Discord UI) or dashboard button
- Redemption recorded in `user_rewards_redeemed` with expiration

---

## 💡 Earning Mechanics

### Quest Types (Daily & One-Time)
- **Watch Ad** → 1 credit
- **Complete Quest** → 50 credits
- **Bump Server** → 2 credits
- **Refer Server** → 25 credits
- **Write Review** → 10 credits
- **Daily Login** → 3 credits

### Implementation
Each quest type triggers in corresponding cogs:
```python
# When user bumps server
await db_add_credits(user_id, 2, "bump")

# When user logs in daily
await db_increment_quest(user_id, "daily_login")
await db_add_credits(user_id, 3, "daily_login")
```

---

## 🎥 YouTube RSS Creator Features

### Setup Flow
1. Creator runs `/youtube_setup <channel_id>`
2. Bot validates channel via RSS feed
3. Creator runs `/content_alerts #channel`
4. Bot polls feed every 15 minutes
5. When new video detected → alert posted

### Integration with Analytics
- Each content drop recorded as event
- Correlated with joins in 24-hour window
- Drives recommendations: "Your last video drove 47 joins!"

### Data Captured
```python
{
    "video_title": "My Latest Video",
    "published": "2026-03-26T12:30:00Z",
    "channel_id": "UCxxxxx",
    "server_id": "123456789"
}
```

---

## 🔗 Server Showcase URLs

### Generate Unique Slug
Automatically created during `/apply` setup:
```python
slug = "awesome-gaming-community"
url = f"https://serverbuilders.gg/server?slug={slug}"
```

### SEO Metadata
Server page includes:
- Title: "{ServerName} — Nebula Network"
- Description: Server's short description
- OG Image: Server icon
- Canonical: serverbuilders.gg/server?slug=...

### Share Workflow
Creator can post in YouTube description:
```
Join my Discord: https://serverbuilders.gg/server?slug=my-server
```

---

## 📈 Analytics & Correlation

### Available Insights
- **7-day stats**: Total joins, average per day
- **Content drops detected**: Count of YouTube videos
- **Correlation score**: (Total Joins / Content Drops) × 10
- **Recommendations**: AI-generated creator guidance

### Creator Dashboard (Planned)
Show creators:
- "Your server gained 47 members after your last video"
- "Posting 3×/week = +12% join correlation"
- "Recommend mentioning server in video descriptions"

---

## 🛠 Configuration

### Environment Variables
Ensure these are set in .env:
```
DISCORD_TOKEN=your_token
DATABASE_URL=postgresql://...
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_ANON_KEY=eyxx...
SUPABASE_SERVICE_ROLE_KEY=eyxx...  # For functions
```

### Discord Intents (already set in main.py)
- `guilds` ✓
- `members` ✓
- `message_content` ✓

### Permissions Bot Needs
- Create invites
- Send messages
- Embed links
- Manage roles (for notifications)

---

## 🔄 Background Tasks (Cog Loop Functions)

| Task | Interval | Purpose |
|------|----------|---------|
| `youtube_poller` | 15 min | Check RSS feeds for new videos |
| `content_drop_correlator` | 1 hour | Analyze join correlation |
| `rotate_status` | 20 sec | Update Discord status |

All are in setup_tasks() in main.py or individual cogs.

---

## 📝 Monitoring & Debugging

### Check Credit Operations
```sql
SELECT discord_id, credits, total_earned 
FROM users_credits 
ORDER BY updated_at DESC 
LIMIT 10;
```

### Check YouTube Polling
```sql
SELECT server_id, youtube_feed_url, last_rss_check 
FROM creator_features 
WHERE youtube_feed_url IS NOT NULL 
ORDER BY last_rss_check DESC;
```

### Check Analytics Events
```sql
SELECT * FROM analytics_events 
WHERE event_type = 'content_drop' 
ORDER BY recorded_at DESC 
LIMIT 20;
```

---

## ✅ Launch Checklist

- [ ] Database migrations applied
- [ ] Supabase functions deployed
- [ ] Bot cogs loaded (credits, creator, analytics)
- [ ] Credits page integrated into dashboard HTML
- [ ] Reward tiers initialized
- [ ] YouTube RSS polling tested (manual run)
- [ ] Server showcase page tested locally
- [ ] Environment variables configured
- [ ] Production bot token updated
- [ ] Test user /credits command
- [ ] Test YouTube setup with real channel
- [ ] Test server showcase URL generation
- [ ] Monitor logs for 24 hours post-launch
- [ ] Document creator onboarding steps

---

## 🎯 Next Steps for Feature Expansion

### Phase 2: Creator Monetization
- Stripe integration for direct creator earnings
- Revenue share on ad clicks
- Exclusive creator tier with revenue splits

### Phase 3: Advanced Analytics
- Member retention dashboard
- Content performance correlations
- Audience overlap analysis

### Phase 4: Community
- Creator forum/marketplace
- Server swaps/collabs platform
- Verified creator badge system

---

## 📞 Support & Testing

**Test Creator Account:**
- YouTube Channel: [Insert test channel]
- Server ID: [Insert test server]

**Logs Location:**
- Bot stdout: Watch for `[Nebula]` prefixed messages
- Database: Check `analytics_events` table
- Supabase: View function logs in dashboard

---

**Document Version:** 1.0
**Last Updated:** March 26, 2026
**Author:** Server Builders Team
