"""
ads.py -- Nebula by Server Builders
Paid ads backend for server listing with credit redemption.
"""

from __future__ import annotations

import discord
from discord.ext import commands
from core import Colour, brand_footer
from db import (
    db_get_user_credits,
    db_init_user_credits,
    db_subtract_credits,
    db_create_ad,
    db_get_active_ads,
)

AD_PLANS = {
    'featured':  {'name': 'Featured Listing (24h)', 'cost': 150, 'days': 1},
    'priority':  {'name': 'Priority Listing (7d)', 'cost': 250, 'days': 7},
    'banner':    {'name': 'Banner Campaign (30d)', 'cost': 800, 'days': 30},
}


class Ads(commands.Cog):
    def __init__(self, bot: discord.Bot):
        self.bot = bot

    @commands.slash_command(name='ads', description='Show active paid ads on Nebula.')
    async def ads(self, ctx: discord.ApplicationContext) -> None:
        ads = await db_get_active_ads()
        if not ads:
            return await ctx.respond('No active ads found right now.', ephemeral=True)

        embed = discord.Embed(
            title='📣 Active Nebula Ads',
            color=Colour.BLUE,
            description=f'{len(ads)} active promotion(s)'
        )
        for ad in ads[:10]:
            embed.add_field(
                name=f"{AD_PLANS.get(ad['plan'], {}).get('name', ad['plan'])}",
                value=(f"Server: **{ad.get('server_name', 'Unknown')}**\n"
                       f"Cost: **{ad['cost_credits']}** credits\n"
                       f"Expires: **{ad.get('expires_at', '—')}**"),
                inline=False,
            )

        embed.set_footer(text=brand_footer('Use /buyad to purchase new advertising slots.'))
        await ctx.respond(embed=embed, ephemeral=True)

    @commands.slash_command(name='buyad', description='Buy an ad slot using your credits.')
    @discord.option('plan', description='Ad plan slug (featured|priority|banner)', choices=list(AD_PLANS.keys()))
    async def buyad(self, ctx: discord.ApplicationContext, plan: str) -> None:
        user_id = str(ctx.author.id)
        server_id = str(ctx.guild.id) if ctx.guild else None

        if not server_id:
            return await ctx.respond('This command must be run in your server context.', ephemeral=True)

        await db_init_user_credits(user_id, ctx.author.name)
        user = await db_get_user_credits(user_id)
        plan_info = AD_PLANS.get(plan)

        if not plan_info:
            return await ctx.respond('Plan not found. Use featured / priority / banner.', ephemeral=True)

        if not user or user['credits'] < plan_info['cost']:
            return await ctx.respond('Insufficient credits. Use /credits to earn more.', ephemeral=True)

        success, new_balance = await db_subtract_credits(user_id, plan_info['cost'])
        if not success:
            return await ctx.respond('Failed to deduct credits. Please try again.', ephemeral=True)

        await db_create_ad(server_id, user_id, plan, plan_info['cost'], plan_info['days'])

        embed = discord.Embed(
            title='✅ Ad Purchased',
            color=Colour.GREEN,
            description=f"You bought **{plan_info['name']}** for **{plan_info['cost']}** credits.\n"
                        f"Remaining balance: **{new_balance}** credits."
        )
        embed.set_footer(text=brand_footer())
        await ctx.respond(embed=embed, ephemeral=True)


def setup(bot: discord.Bot) -> None:
    bot.add_cog(Ads(bot))
