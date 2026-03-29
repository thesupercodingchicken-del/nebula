import discord, os
from dotenv import load_dotenv
load_dotenv()

bot = discord.Bot()

@bot.event
async def on_ready():
    await bot.http.bulk_upsert_global_commands(bot.application_id, [])
    print("All commands cleared!")
    await bot.close()

bot.run(os.getenv("DISCORD_TOKEN"))