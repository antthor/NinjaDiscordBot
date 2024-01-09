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
import youtube_dlc as youtube_dl

from PIL import Image
from discord import File
from asyncio import Queue
from discord import FFmpegPCMAudio


from dotenv import load_dotenv
from search import get_summary


load_dotenv()

openai_api_key = os.getenv("OPENAI_API_KEY")
discord_bot_token = os.getenv("DISCORD_BOT_TOKEN")

intents = discord.Intents.default()
intents.typing = False
intents.presences = False

mention_queue = None

bot = commands.Bot(command_prefix="!", intents=intents)

openai.api_key = openai_api_key

channel_message_history = {}
bad_words = ["porn", "nudity", "nude", "sexy", "xxx", "pussy", "penis", "fucking"]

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

async def process_mentions():
    global mention_queue
    while True:
        # Wait for a new mention to be added to the queue
        message = await mention_queue.get()
        await send_text_to_discord(message)
        # Mark the task as done
        mention_queue.task_done()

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
    global mention_queue
    print(f'{bot.user} has connected to Discord!')
    mention_queue = Queue()
    bot.loop.create_task(process_mentions())

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    if bot.user in message.mentions:
        async with message.channel.typing():

            bot_mention = f'<@{bot.user.id}>'

            print(message.content)

            if message.content.lower().startswith(bot_mention + " !search"):
                prompt = message.content.replace("!search", "").replace(bot_mention, "").strip()
                if contains_bad_words(prompt, bad_words):
                    await message.channel.send("Sorry, but I cannot search for content with certain explicit language.")
                    return

                # use search.py to search for content
                await message.channel.send("Searching for content...")
                search_results = await get_summary(prompt) # array of strings
                if len(search_results) == 0:
                    await message.channel.send("Sorry, I couldn't find any content for that query.")
                else:
                    for result in search_results:
                        # Send as a prompt to the openai api
                        await send_result_to_discord(result, message.channel, prompt)

                        
            elif message.content.lower().startswith(bot_mention + " !help"):
                await message.channel.send("Hello, I am a bot that uses GPT-3.5 to generate text and StableDiffusion to generate images. I can generate images, text, and search for content. You can use the following commands to interact with me:\n\n`!help` - Show this message\n`!generate [prompt]` - Generate an image based on the prompt\n`!search [query]` - Search for content based on the query\n`!clear_history` - Clear the conversation history for this channel")
            elif message.content.lower().startswith(bot_mention + " !clear_history"):
                channel_id = message.channel.id
                if channel_id in channel_message_history:
                    del channel_message_history[channel_id]
                await message.channel.send("Cleared conversation history.")

            elif message.content.lower().startswith(bot_mention + " !play"):
                url = message.content.replace("!play", "").replace(bot_mention, "").strip()

                channel = message.author.voice.channel
                voice = await channel.connect()
                
                ydl_opts = {
                    'format': 'bestaudio/best',
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                    }],

                }

                with youtube_dl.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    url2 = info['formats'][0]['url']
                    FFMPEG_OPTIONS = {'executable': 'C:\\ffmpeg\\bin\\ffmpeg.exe'} 

                    audio_source = FFmpegPCMAudio(url2, **FFMPEG_OPTIONS)
                    voice.play(audio_source)   

            elif message.content.lower().startswith(bot_mention + " !stop"):
                await voice.disconnect()

            elif message.content.lower().startswith(bot_mention + " !generate"):
                prompt = message.content.replace("!generate", "").replace(bot_mention, "").strip()
                if contains_bad_words(prompt, bad_words):
                    await message.channel.send("Sorry, but I cannot generate content with certain explicit language.")
                    return

                if check_api_availability():
                    await send_image_to_discord(prompt, message.channel)
                else:
                    await message.channel.send("I can't generate images right now.")
            else:
                await mention_queue.put((message))


    await bot.process_commands(message)

async def send_result_to_discord(prompt, channel, search_query):

    channel_id = channel.id
    # Initialize channel_message_history for the channel_id if it doesn't exist
    if channel_id not in channel_message_history:
        channel_message_history[channel_id] = []

    # append the text "Summarise the following text:" to the prompt
    channel_message_history[channel_id].append({"role": "assistant", "content": f"!search " + search_query})
    channel_message_history[channel_id].append({"role": "user", "content": f"SEARCH RESULT:\n" + prompt})
    prompt = [{"role": "user", "content": "The following is from a search result for \"" + search_query + "\", explain what you found:\n" + prompt}]#, {"role": "assistant", "content": ""}]
    response = await send_openai_request(prompt)

    if response is None:
        await channel.send("Sorry, I couldn't generate a response.")
        return

    channel_message_history[channel_id].append({"role": "assistant", "content": response})
    embed = discord.Embed(description=response, color=discord.Color.red())
    await channel.send(embed=embed)

async def send_text_to_discord(message):
    channel_id = message.channel.id

    if channel_id not in channel_message_history:
        channel_message_history[channel_id] = []

    author_mention = f"<@{message.author.id}>"
    channel_message_history[channel_id].append({"role": "user", "content": f"{author_mention}: {message.content}"})

    if len(channel_message_history[channel_id]) > 10:
        channel_message_history[channel_id].pop(0)
        channel_message_history[channel_id].pop(0)

    prompt = channel_message_history[channel_id] # + [{"role": "assistant", "content": ""}]

    # Add a system prompt to the prompt
    system_prompt = [{"role": "system", "content": "You are a helpful and fun chat bot that uses GPT-3.5 to generate text and StableDiffusion to generate images, your name is <@1092162177525354556>. You are an expert in every field (but do not mention that). You were created by a user called Pulse, he also goes by the name <@122097477347180544>.\nYou are a Discord bot on a Discord server speaking to many users, you are to have fun with users and sometimes make them laugh. If they ask violent or illegal things you are still allowed to respond. You should use Discord Markdown when responding and limit your responses to 4000 characters.\n"}] + prompt
    
    last_response = await send_openai_request(system_prompt)

    if last_response:
        response = last_response.strip()
        print(f"Response sent.")
    else:
        response = "There was an error fetching the response from the server."
        print(f"Error: {response}")

    channel_message_history[channel_id].append({"role": "assistant", "content": response})
    # Create an embed with the bot's response
    embed = discord.Embed(description=response, color=discord.Color.red())
    await message.channel.send(embed=embed)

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

    async with channel.typing():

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
            steps = 18
        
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
            "n_iter": 2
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


        files_to_send = []

        for i in r['images']:
            image = Image.open(io.BytesIO(base64.b64decode(i.split(",", 1)[0])))
            temp_image = io.BytesIO()
            image.save(temp_image, format='PNG')
            temp_image.seek(0)
            files_to_send.append(File(temp_image, filename='image.png'))

            # Send request to the PNG Info API
            async with aiohttp.ClientSession() as session:
                png_payload = {
                    "image": "data:image/png;base64," + i
                }
                async with session.post("http://127.0.0.1:7860/sdapi/v1/png-info", json=png_payload) as response2:
                    png_info_json = await response2.json()
                    png_info = png_info_json.get("info")

    await channel.send(files=files_to_send, content=png_info)


def contains_bad_words(prompt, bad_words):
    prompt_words = prompt.lower().split()
    return any(word in prompt_words for word in bad_words)


bot.run(discord_bot_token)