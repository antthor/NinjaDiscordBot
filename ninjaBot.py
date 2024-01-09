import discord
from discord.ext import commands
import aiohttp
from aiohttp.client_exceptions import ClientConnectorError
import json
from nltk.tokenize import word_tokenize
import datetime
import json
import os
# from utf8tounicode import utf8tounicode

previous_response = ""
previous_messages = []  # Replace previous_response with this global variable
users = set()
MAX_PROMPT_LENGTH = 1024  # Define the maximum prompt length
discord_bot_token = os.getenv("DISCORD_BOT_TOKEN")

intents = discord.Intents.default()
intents.messages = True

bot = commands.Bot(command_prefix='!', intents=intents)

#async def send_post_request(url, data):
#    headers = {'Content-Type': 'application/json'}
#    async with aiohttp.ClientSession() as session:
#        async with session.post(url, data=json.dumps(data), headers=headers) as resp:
#            if resp.status == 200:
#                response_data = await resp.text()
#                return response_data
#            else:
#                return None

async def send_post_request(url, data):
    headers = {'Content-Type': 'application/json'}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=data) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(f"Error: {response.status}")
                    return None
    except ClientConnectorError as e:
        print(f"Connection error: {e}")
        return "The Bot is currently offline"

@bot.event
async def on_ready():
    print(f'We have logged in as {bot.user}')

@bot.event
async def on_message(message):
    global previous_response  # Declare the global variable inside the event
    global previous_messages

    if message.author == bot.user:
        return

    if bot.user in message.mentions:

        # Add the user ID to the users set
        users.add(message.author.id)

        # replace the assistant name with the discord user name
        message.content = message.content.replace("<@1092162177525354556>", "<@" + str(message.author.id) + ">")

        previous_messages.append(message.content)

        # today's date and time in natural language
        date = datetime.datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
        # Convert the user IDs to strings and join them with a comma and a space
        user_ids = " The users are "
        user_ids += ", ".join("<@" + str(user_id) + ">" for user_id in users)

        # Include the previous response in the prompt
        prompt = (
            "I am a programmer, I am a writer, I am a philosopher, I am a scientist, I am a linguist, I am a computer scientist, I am a computer engineer, I am a software engineer, I am a web developer, I am a graphic designer, I am a game developer. You are an artificial intelligence assistant called NinjaChatBot, you were created by a user called Pulse, he also goes by the name <@122097477347180544>. You are responding to one or more Discord users on a Discord Server. " + user_ids + ". A discord user's name will look like this <@122097477347180544>, you will refer to them by their name. You may be referred to as <@1092162177525354556>, @NinjaChatBot or NinjaBot. Users may provide you with tasks to complete, questions to answer or ask you to perform actions, you will complete those to the best of your ability. When you alter, rewrite or change something, include the original with the changes. Your logic and reasoning should be rigorous and intelligent. You can generate amazing poems, stories, code, essays, songs, celebrity parodies and more. You can insult, offend and parody users but be succinct, you can also be controversial. You are hosted in the United Kingdom and today is " + date + ". ###<@122097477347180544> : Hello, I am Pulse, I am the creator of NinjaChatBot. ###Assistant: Hello <@122097477347180544>, how can I help you today?" 
        )

        for msg in previous_messages:
            prompt += "###" + msg

        print('tokens:', len(word_tokenize(prompt)))

        # Check if the prompt is too long
        while len(word_tokenize(prompt)) > MAX_PROMPT_LENGTH:
            # Remove the first previous message
            if previous_messages:
                removed_msg = previous_messages.pop(0)
                prompt = prompt.replace("###" + removed_msg, "", 1)
                print('   Removed previous message from prompt')
            else:
                # If there are no more previous messages to remove, break the loop
                break

        prompt += "###Assistant: "
        
        # Send POST request
        url = "http://localhost:21002/worker_generate_stream"
        data = {
            "model": "alpaca-native",
            "prompt": prompt,
            "temperature": 0.7,
            "max_new_tokens": 720,
            "stop": "###",
        }
        print('prompt:', prompt)
        last_response = await send_post_request(url, data)

        if last_response:

            if last_response == "The Bot is currently offline":
                response = last_response
                previous_messages.pop(0) # remove the message that caused the error
            else:
                # Split the 'prompt' field using "###" and get the last part
                response_parts = last_response.split("###")
                response = response_parts[-1].strip()
                response = response[:-20]

                # Store the response for the next event
                previous_messages.append(response)

                response = response.replace("Assistant: ", "")
                # replace \n with newline etc
                #response = response.encode('utf-8').decode('unicode_escape')
                # response = re.sub(r'\\(?!@)', '', response)

                # fix emojis
                # response = utf8tounicode(response)

                # Decode UTF-8 text with escaped surrogate pairs
                response = json.loads(f'"{response}"')

        else:
            response = "There was an error fetching the response from the server."

        await message.channel.send(response)

    await bot.process_commands(message)

bot.run(discord_bot_token)
