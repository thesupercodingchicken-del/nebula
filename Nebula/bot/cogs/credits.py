"""
credits.py -- Nebula by Server Builders
User credits system, reward redemption, daily quests & ad rewards.
/credits — view your credit balance
/redeem — redeem rewards
/dailybonus — claim daily login bonus
"""

from __future__ import annotations

import discord
from discord.ext import commands, tasks
from core import TAGLINE, BOT_NAME, Colour, brand_footer
from db import (
    get_pool, db_init_user_credits, db_get_user_credits, db_add_credits,
    db_get_reward_tiers, db_init_default_rewards, db_redeem_reward,
    db_increment_quest, db_get_quest_progress, db_record_analytics_event,
)


class Credits(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    @commands.slash_command(
        name="credits",
        description="View your Nebula credits balance and earning opportunities",
    )
    async def credits(self, ctx: discord.ApplicationContext) -> None:
        """Display user's credits and ways to earn them."""
        user_id = str(ctx.author.id)
        
        # Initialize if first time
        await db_init_user_credits(user_id, ctx.author.name)
        user = await db_get_user_credits(user_id)
        
        if not user:
            embed = discord.Embed(
                title="Error",
                description="Could not load your credits. Please try again.",
                color=Colour.RED,
            )
            return await ctx.respond(embed=embed, ephemeral=True)
        
        embed = discord.Embed(
            title="💰 Your Nebula Credits",
            color=Colour.BLUE,
        )
        embed.add_field(
            name="Current Balance",
            value=f"**{user['credits']:,}** credits",
            inline=False,
        )
        embed.add_field(
            name="Total Earned",
            value=f"{user['total_earned']:,} credits",
            inline=True,
        )
        embed.add_field(
            name="Rank",
            value="🎖️ Supporter" if user['credits'] >= 100 else "👤 Member",
            inline=True,
        )
        
        embed.add_field(
            name="📺 Ways to Earn",
            value="""
**Watch Ads** → 1 credit
**Complete Quests** → 50 credits
**Bump Your Server** → 2 credits
**Refer a Server** → 25 credits
**Write a Review** → 10 credits
**Daily Login Bonus** → 3 credits
            """,
            inline=False,
        )
        
        embed.set_footer(text=brand_footer("💡 Use /redeem to cash in!"))
        await ctx.respond(embed=embed)

    @commands.slash_command(
        name="redeem",
        description="Redeem your credits for rewards",
    )
    async def redeem(self, ctx: discord.ApplicationContext) -> None:
        """Show redemption options."""
        user_id = str(ctx.author.id)
        user = await db_get_user_credits(user_id)
        
        if not user:
            embed = discord.Embed(
                title="Error",
                description="Could not load your credits.",
                color=Colour.RED,
            )
            return await ctx.respond(embed=embed, ephemeral=True)
        
        tiers = await db_get_reward_tiers()
        if not tiers:
            await db_init_default_rewards()
            tiers = await db_get_reward_tiers()
        
        embed = discord.Embed(
            title="🎁 Redeem Rewards",
            description=f"Your Balance: **{user['credits']:,}** credits",
            color=Colour.GOLD,
        )
        
        for tier in tiers:
            status = "✅ Affordable" if user['credits'] >= tier['cost_credits'] else "❌ Too Expensive"
            duration = f"({tier['duration_days']} days)" if tier['duration_days'] else ""
            embed.add_field(
                name=f"{tier['icon']} {tier['reward_name']} {duration}",
                value=f"{tier['cost_credits']} credits — {status}\n_{tier['description']}_",
                inline=False,
            )
        
        # Create buttons for each reward
        view = RedeemView(self.bot, user_id, tiers)
        embed.set_footer(text=brand_footer("Click a button below to redeem!"))
        await ctx.respond(embed=embed, view=view, ephemeral=True)

    @commands.slash_command(
        name="dailybonus",
        description="Claim your daily 3-credit login bonus",
    )
    async def daily_bonus(self, ctx: discord.ApplicationContext) -> None:
        """Daily login bonus."""
        user_id = str(ctx.author.id)
        await db_init_user_credits(user_id, ctx.author.name)
        
        quest = await db_get_quest_progress(user_id, "daily_login")
        
        # Check if already claimed today (simple: just record attempt)
        if quest:
            embed = discord.Embed(
                title="Already Claimed",
                description="You've already claimed your daily bonus today! Come back tomorrow.",
                color=Colour.RED,
            )
            return await ctx.respond(embed=embed, ephemeral=True)
        
        # Award 3 credits and record
        await db_increment_quest(user_id, "daily_login")
        new_balance = await db_add_credits(user_id, 3, "daily_login")
        
        embed = discord.Embed(
            title="✅ Daily Bonus Claimed!",
            description=f"You earned **3 credits**!\n\nNew Balance: {new_balance:,} credits",
            color=Colour.GREEN,
        )
        embed.set_footer(text=brand_footer())
        await ctx.respond(embed=embed, ephemeral=True)


class RedeemView(discord.ui.View):
    """Interactive reward redemption buttons."""
    
    def __init__(self, bot: discord.Bot, user_id: str, tiers: list):
        super().__init__(timeout=300)
        self.bot = bot
        self.user_id = user_id
        self.tiers = tiers
        
        # Create button for each tier
        for tier in tiers:
            button = discord.ui.Button(
                label=f"{tier['icon']} {tier['reward_name']}",
                custom_id=f"redeem_{tier['id']}",
            )
            button.callback = self.redeem_button_callback
            self.add_item(button)
    
    async def redeem_button_callback(self, interaction: discord.Interaction) -> None:
        # Extract reward ID from button custom_id
        reward_id = int(interaction.custom_id.split("_")[1])
        
        success, message = await db_redeem_reward(self.user_id, reward_id)
        
        if success:
            embed = discord.Embed(
                title="✅ Reward Redeemed!",
                description=message,
                color=Colour.GREEN,
            )
        else:
            embed = discord.Embed(
                title="❌ Redemption Failed",
                description=message,
                color=Colour.RED,
            )
        
        embed.set_footer(text=brand_footer())
        await interaction.response.send_message(embed=embed, ephemeral=True)


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Credits(bot))
