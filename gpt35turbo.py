import discord
import re
from discord.ext import commands
import os
import base64
import io
import openai
import asyncio
import json
import argparse
import requests
import aiohttp
from PIL import Image
from discord import File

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
bad_words = ["porn", "nudity", "nude", "sexy", "xxx", "pussy", "penis"]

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

        bot_mention = f'<@{bot.user.id}>'

        print(message.content)

        if message.content.lower().startswith(bot_mention + " !generate"):
            prompt = message.content.replace("!generate", "").replace(bot_mention, "").strip()
            if contains_bad_words(prompt, bad_words):
                await message.channel.send("Sorry, but I cannot generate content with certain explicit language.")
                return

            if check_api_availability():
                await send_image_to_discord(prompt, message.channel)
            else:
                await message.channel.send("I can't generate images right now.")
        else:
            channel_id = message.channel.id

            if channel_id not in channel_message_history:
                channel_message_history[channel_id] = []

            author_mention = f"<@{message.author.id}>"
            channel_message_history[channel_id].append({"role": "user", "content": f"{author_mention}: {message.content}"})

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

def check_api_availability():
    try:
        response = requests.get("http://127.0.0.1:7860/", timeout=5)
        return response.status_code == 200
    except requests.exceptions.RequestException:
        return False

async def send_image_to_discord(prompt, channel):

    negative_prompt_pattern = r'\s*--n\s+(.+)'
    negative_prompt_match = re.search(negative_prompt_pattern, prompt)

    if negative_prompt_match:
        negative_prompt = negative_prompt_match.group(1)
        prompt = re.sub(negative_prompt_pattern, '', prompt).strip()
    else:
        negative_prompt = None

    # Extract width and height
    width_pattern = r'\s*--w\s+(\d+)'
    height_pattern = r'\s*--h\s+(\d+)'
    steps_pattern = r'\s*--s\s+(\d+)'
    cfgscale_pattern = r'\s*--c\s+(\d+)'

    width_match = re.search(width_pattern, prompt)
    height_match = re.search(height_pattern, prompt)
    steps_match = re.search(steps_pattern, prompt)
    cfgscale_match = re.search(cfgscale_pattern, prompt)

    if width_match:
        width = int(width_match.group(1))
        prompt = re.sub(width_pattern, '', prompt).strip()
    else:
        width = 768

    if height_match:
        height = int(height_match.group(1))
        prompt = re.sub(height_pattern, '', prompt).strip()
    else:
        height = 768

    if steps_match:
        steps = int(steps_match.group(1))
        prompt = re.sub(steps_pattern, '', prompt).strip()
    else:
        steps = 20
    
    if cfgscale_match:
        cfg_scale = int(cfgscale_match.group(1))
        prompt = re.sub(cfgscale_pattern, '', prompt).strip()
    else:
        cfg_scale = 3.5

    payload = {
        "prompt": prompt,
        "steps": steps,
        "cfg_scale": "3.5",
        "width": width,
        "height": height,
        "sampler_index": "DPM++ SDE Karras",
    }
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt

    if width:
        payload["width"] = width

    if height:
        payload["height"] = height
    
    print(payload)

    # Send request to the StableDiffusion API
    async with aiohttp.ClientSession() as session:
        async with session.post("http://127.0.0.1:7860/sdapi/v1/txt2img", json=payload) as response:
            r = await response.json()


    for i in r['images']:
        image = Image.open(io.BytesIO(base64.b64decode(i.split(",",1)[0])))
        image.save('output.png')

        # Send request to the PNG Info API
        async with aiohttp.ClientSession() as session:
            png_payload = {
                "image": "data:image/png;base64," + i
            }
            async with session.post("http://127.0.0.1:7860/sdapi/v1/png-info", json=png_payload) as response2:
                png_info_json = await response2.json()
                png_info = png_info_json.get("info")

        await channel.send(file=File('output.png'), content=png_info)


def contains_bad_words(prompt, bad_words):
    prompt_words = prompt.lower().split()
    return any(word in prompt_words for word in bad_words)

bot.run(discord_bot_token)