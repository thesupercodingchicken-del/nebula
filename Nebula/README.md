# Nexus — by Server Builders
> **Build. Connect. Grow.**

Nexus is the official Discord growth and discovery bot for the **Server Builders** network.

---

## Setup

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Create your `.env` file**
   ```
   DISCORD_TOKEN=your_bot_token_here
   ```

3. **Configure constants in `core.py`**
   - `ALLOWED_USER_IDS` — your Discord user ID(s)
   - `SUPPORT_SERVER_ID` — your hub/support server ID
   - `SUPPORT_CATEGORY_ID` — category for application ticket channels
   - `SUPPORT_INVITE` — permanent invite to your support server
   - Log channel IDs (`LOG_ADD_CHANNEL_ID`, etc.)

4. **Run the bot**
   ```bash
   python main.py
   ```

---

## File Structure

```
nexus/
├── main.py              # Entry point, events, background tasks
├── core.py              # Shared constants, data stores, checks, embed factories
├── requirements.txt
└── cogs/
    ├── general.py       # /help, /about, /apply, /server_profile, /network_leave
    ├── discovery.py     # /discover (smart paginated server browser)
    ├── health.py        # /health (free snapshot + premium 7-day chart)
    ├── engage.py        # /engage, /milestones, weekly insights digest
    ├── collab.py        # /collab_request, /collab_list
    └── admin.py         # Dev-only: server management, blacklisting, premium control
```

---

## Commands

### Free (Everyone)
| Command | Description |
|---|---|
| `/help` | Full command guide |
| `/about` | About Nexus and Server Builders |
| `/apply` | Apply to join the Nexus network |
| `/server_profile` | View your server's public card |
| `/discover` | Browse servers by niche with smart scoring |
| `/health` | Basic today's join/leave/retention snapshot |
| `/network_leave` | Leave the Nexus network |

### Premium (Server subscription)
| Command | Description |
|---|---|
| `/health full:True` | Full 7-day chart + churn risk + engagement score |
| `/engage` | Engagement score (0–100) + personalised tips |
| `/collab_request` | Send a collab proposal to another network server |
| `/collab_list` | View your pending sent/received collab requests |
| `/milestones set` | Configure milestone celebration channel |
| `/insights` | Request your weekly digest DM immediately |

### Developer Only
| Command | Description |
|---|---|
| `/add_server` | Add a server to the network |
| `/remove_server` | Remove a server |
| `/update_server` | Edit a server's profile field |
| `/create_invite` | Generate and save a permanent invite |
| `/grant_premium` | Grant Premium to a server |
| `/revoke_premium` | Remove Premium from a server |
| `/premium_status` | Check a server's premium status |
| `/blacklist_server` | Blacklist a server |
| `/unblacklist_server` | Unblacklist a server |
| `/blacklist_user` | Blacklist a user |
| `/unblacklist_user` | Unblacklist a user |
| `/show_stats` | Dev view of any server's stats chart |
| `/leave_server` | Force bot to leave a server |

---

## Data Files (auto-created on first run)
| File | Contents |
|---|---|
| `nexus_servers.json` | Network server registry |
| `nexus_stats.json` | Rolling 7-day stats per server |
| `nexus_premium.json` | Premium subscriptions + expiry |
| `nexus_collabs.json` | Pending and historical collab requests |
| `nexus_milestones.json` | Triggered milestones per server |
| `blacklist_server.json` | Blacklisted server IDs |
| `blacklist_user.json` | Blacklisted user IDs |

---

*Nexus by Server Builders — Build. Connect. Grow.*
