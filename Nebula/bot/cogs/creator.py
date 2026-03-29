"""
creator.py -- Nebula by Server Builders
Creator features: YouTube RSS feeds, content drop alerts, subscriber integration.
/youtube_setup — configure YouTube RSS feed
/content_alerts — set content drop alert channel
"""

from __future__ import annotations

import discord
from discord.ext import commands, tasks
import feedparser
import datetime
from core import TAGLINE, BOT_NAME, Colour, brand_footer, ALLOWED_USER_IDS

# compatibility for py-cord / discord.py decorator name differences

def _resolve_default_member_permissions():
    if hasattr(discord, "default_member_permissions"):
        return discord.default_member_permissions
    if hasattr(discord, "app_commands") and hasattr(discord.app_commands, "default_permissions"):
        return discord.app_commands.default_permissions

    # Fallback: no-op decorator (for very old discord.py versions)
    def _no_op(**kwargs):
        def _decorator(func):
            return func
        return _decorator

    return _no_op


default_member_permissions = _resolve_default_member_permissions()

from db import (
    get_pool, db_setup_creator_features, db_get_creator_features,
    db_set_content_drop_channel, db_get_all_youtube_feeds, db_update_rss_check_time,
    db_record_analytics_event, db_server_exists,
)


class Creator(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot
        self.youtube_poller.start()

    @commands.slash_command(
        name="youtube_setup",
        description="[Creator] Set up YouTube RSS feed for content drop alerts",
    )
    @default_member_permissions(administrator=True)
    async def youtube_setup(
        self,
        ctx: discord.ApplicationContext,
        youtube_channel_id: str,
    ) -> None:
        """Configure YouTube RSS feed for a server."""
        server_id = str(ctx.guild.id)
        user_id = str(ctx.author.id)
        
        if not await db_server_exists(server_id):
            embed = discord.Embed(
                title="Server Not Found",
                description="Please add your server to Nebula first using `/apply`.",
                color=Colour.RED,
            )
            return await ctx.respond(embed=embed, ephemeral=True)
        
        # Generate RSS feed URL from YouTube channel ID
        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={youtube_channel_id}"
        
        # Verify feed is valid
        try:
            feed = feedparser.parse(feed_url)
            if not feed.entries:
                raise Exception("No entries found in feed")
        except Exception as e:
            embed = discord.Embed(
                title="❌ Invalid YouTube Channel",
                description=f"Could not verify channel: {str(e)}\n\nMake sure the Channel ID is correct (not username).",
                color=Colour.RED,
            )
            return await ctx.respond(embed=embed, ephemeral=True)
        
        # Save configuration
        await db_setup_creator_features(server_id, user_id, youtube_channel_id, feed_url)
        
        embed = discord.Embed(
            title="✅ YouTube Feed Connected",
            description=f"Channel ID: `{youtube_channel_id}`\n\nI'll post alerts when new videos drop.",
            color=Colour.GREEN,
        )
        embed.add_field(
            name="Next Step",
            value="Use `/content_alerts` to set the alert channel.",
            inline=False,
        )
        embed.set_footer(text=brand_footer())
        await ctx.respond(embed=embed, ephemeral=True)

    @commands.slash_command(
        name="content_alerts",
        description="[Creator] Set the channel for YouTube content drop alerts",
    )
    @default_member_permissions(administrator=True)
    async def content_alerts(
        self,
        ctx: discord.ApplicationContext,
        channel: discord.TextChannel,
    ) -> None:
        """Set alert channel for content drops."""
        server_id = str(ctx.guild.id)
        
        # Verify bot has permissions in target channel
        perms = channel.permissions_for(ctx.guild.me)
        if not perms.send_messages or not perms.embed_links:
            embed = discord.Embed(
                title="❌ Insufficient Permissions",
                description=f"I need Send Messages and Embed Links in {channel.mention}.",
                color=Colour.RED,
            )
            return await ctx.respond(embed=embed, ephemeral=True)
        
        await db_set_content_drop_channel(server_id, channel.id)
        
        embed = discord.Embed(
            title="✅ Alert Channel Set",
            description=f"Content drop alerts will post to {channel.mention}.",
            color=Colour.GREEN,
        )
        embed.set_footer(text=brand_footer())
        await ctx.respond(embed=embed, ephemeral=True)

    @commands.slash_command(
        name="creator_package",
        description="[Admin] Set up complete Creator Package (setup + YouTube + mods)",
    )
    async def creator_package_command(
        self,
        ctx: discord.ApplicationContext,
        creator_user: discord.User,
        youtube_channel_id: str,
        alert_channel: discord.TextChannel,
    ) -> None:
        """Admin command to set up full creator package."""
        if ctx.author.id not in ALLOWED_USER_IDS:
            await ctx.respond("You don't have permission to use this command.", ephemeral=True)
            return
        
        server_id = str(ctx.guild.id)
        creator_id = str(creator_user.id)
        
        # Set up YouTube + alert channel
        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={youtube_channel_id}"
        await db_setup_creator_features(server_id, creator_id, youtube_channel_id, feed_url)
        await db_set_content_drop_channel(server_id, alert_channel.id)
        
        # Record analytics event
        await db_record_analytics_event(
            server_id,
            "creator_package_setup",
            {
                "creator_id": creator_id,
                "youtube_channel": youtube_channel_id,
                "alert_channel": alert_channel.id,
            }
        )
        
        embed = discord.Embed(
            title="✅ Creator Package Configured",
            description=f"**Creator:** {creator_user.mention}\n**YouTube Channel:** {youtube_channel_id}\n**Alert Channel:** {alert_channel.mention}",
            color=Colour.GREEN,
        )
        embed.set_footer(text=brand_footer())
        await ctx.respond(embed=embed, ephemeral=True)

    @tasks.loop(minutes=15)
    async def youtube_poller(self) -> None:
        """Poll YouTube feeds for new videos every 15 minutes."""
        try:
            feeds = await db_get_all_youtube_feeds()
            
            for feed_config in feeds:
                try:
                    server_id = feed_config["server_id"]
                    channel_id = feed_config["content_drop_channel"]
                    feed_url = feed_config["youtube_feed_url"]
                    
                    if not channel_id or not feed_url:
                        continue
                    
                    # Fetch feed
                    feed = feedparser.parse(feed_url)
                    if not feed.entries:
                        continue
                    
                    # Get latest entry
                    latest = feed.entries[0]
                    
                    # Discord timestamp (for timezone)
                    try:
                        published = datetime.datetime.strptime(
                            latest.published[:19], "%Y-%m-%dT%H:%M:%S"
                        )
                    except:
                        published = datetime.datetime.now()
                    
                    # Only post if less than 15 min old (within poll interval)
                    age = datetime.datetime.now() - published
                    if age.total_seconds() > 900:  # 15 minutes
                        continue
                    
                    # Post alert
                    channel = self.bot.get_channel(channel_id)
                    if channel:
                        embed = discord.Embed(
                            title="🎥 New Video Posted!",
                            description=f"[{latest.title}]({latest.link})",
                            color=Colour.BLUE,
                            timestamp=published,
                        )
                        embed.set_footer(text=brand_footer("New video alert"))
                        await channel.send(embed=embed)
                    
                    # Record analytics event
                    await db_record_analytics_event(
                        server_id,
                        "content_drop",
                        {"video_title": latest.title, "published": published.isoformat()},
                    )
                    
                    # Update last check time
                    await db_update_rss_check_time(server_id)
                
                except Exception as e:
                    print(f"[{BOT_NAME}] YouTube poll error for {feed_config.get('server_id')}: {e}")
        
        except Exception as e:
            print(f"[{BOT_NAME}] YouTube poller error: {e}")

    @youtube_poller.before_loop
    async def before_youtube_poller(self) -> None:
        await self.bot.wait_until_ready()


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Creator(bot))
