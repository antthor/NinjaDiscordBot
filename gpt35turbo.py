import discord
from discord.ext import commands
import os
import openai
import asyncio
import json
import argparse

from dotenv import load_dotenv

load_dotenv()

openai_api_key = os.getenv("OPENAI_API_KEY")
discord_bot_token = os.getenv("DISCORD_BOT_TOKEN")

intents = discord.Intents.default()
intents.typing = False
intents.presences = False

bot = commands.Bot(command_prefix="!", intents=intents)

openai.api_key = openai_api_key

channel_message_history = {}

# Load configuration from JSON file
with open("config.json") as config_file:
    config = json.load(config_file)

# Parse command-line arguments
parser = argparse.ArgumentParser(description="Discord bot using OpenAI API")
parser.add_argument("--model", help="OpenAI model to use (default: read from config file)")
args = parser.parse_args()

# Override model value in config if provided as command-line argument
if args.model:
    config["openai"]["model"] = args.model

async def send_openai_request(prompt):
    try:
        response = await asyncio.to_thread(lambda: openai.ChatCompletion.create(
            model=config["openai"]["model"],
            messages=prompt,
            max_tokens=config["openai"]["max_tokens"],
            n=1,
            stop=None,
            temperature=config["openai"]["temperature"],
        ))
        return response.choices[0].message['content']
    except Exception as e:
        print(f"Error: {e}")
        return None

@bot.event
async def on_ready():
    print(f"We have logged in as {bot.user}")

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    if bot.user in message.mentions:
        channel_id = message.channel.id

        if channel_id not in channel_message_history:
            channel_message_history[channel_id] = []

        author_mention = f"<@{message.author.id}>"
        channel_message_history[channel_id].append({"role": "user", "content": f"{author_mention} {message.content}"})

        if len(channel_message_history[channel_id]) > 5:
            channel_message_history[channel_id].pop(0)

        prompt = channel_message_history[channel_id] + [{"role": "assistant", "content": ""}]

        # Add a system prompt to the prompt
        prompt = [{"role": "system", "content": "You are a helpful chat bot, your name is <@1092162177525354556>. You are an expert software engineer and game developer (but do not mention that). You were created by a user called Pulse, he also goes by the name <@122097477347180544>.\nYou are a Discord bot on a Discord server speaking to many users, and should use Discord Markdown when responding.\n"}] + prompt
        
        last_response = await send_openai_request(prompt)

        if last_response:
            response = last_response.strip()
            print(f"Response sent.")
        else:
            response = "There was an error fetching the response from the server."
            print(f"Error: {response}")

        # Create an embed with the bot's response
        embed = discord.Embed(description=response, color=discord.Color.red())
        await message.channel.send(embed=embed)

    await bot.process_commands(message)


@bot.command(name="clear_history", brief="Clear the conversation history for this channel.")
# @commands.has_permissions(manage_messages=True)
async def clear_history(ctx):
    channel_id = ctx.channel.id
    if channel_id in channel_message_history:
        del channel_message_history[channel_id]
        await ctx.send("Conversation history for this channel has been cleared.")
    else:
        await ctx.send("There is no conversation history for this channel.")

bot.run(discord_bot_token)