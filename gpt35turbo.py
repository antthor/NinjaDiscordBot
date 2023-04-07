import discord
from discord.ext import commands
import os
import openai
import asyncio

from dotenv import load_dotenv

load_dotenv()

openai_api_key = os.getenv("OPENAI_API_KEY")
discord_bot_token = os.getenv("DISCORD_BOT_TOKEN")

intents = discord.Intents.default()
intents.typing = False
intents.presences = False

bot = commands.Bot(command_prefix="!", intents=intents)

openai.api_key = openai_api_key

previous_messages = {}

async def send_openai_request(prompt):
    try:
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(None, lambda: openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=prompt,
            max_tokens=1024,
            n=1,
            stop=None,
            temperature=0.7,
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

        if channel_id not in previous_messages:
            previous_messages[channel_id] = []

        author_mention = f"<@{message.author.id}>"
        previous_messages[channel_id].append({"role": "user", "content": f"{author_mention} {message.content}"})

        if len(previous_messages[channel_id]) > 5:
            previous_messages[channel_id].pop(0)

        prompt = previous_messages[channel_id] + [{"role": "assistant", "content": ""}]

        # Add a system prompt to the prompt
        prompt = [{"role": "system", "content": "You are a helpful chat bot, your name is <@1092162177525354556>. You are an expert software engineer and game developer (but do not mention that). You were created by a user called Pulse, he also goes by the name <@122097477347180544>.\nYou are a Discord bot on a Discord server speaking to many users, and should use Discord Markdown when responding.\n"}] + prompt
        
        last_response = await send_openai_request(prompt)

        if last_response:
            response = last_response.strip()
        else:
            response = "There was an error fetching the response from the server."

        await message.channel.send(response)

    await bot.process_commands(message)

bot.run(discord_bot_token)