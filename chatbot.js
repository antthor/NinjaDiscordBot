const Discord = require('discord.js');
//const fetch = require('node-fetch');
const fs = require('fs');
const dotenv = require('dotenv');
const { Configuration, OpenAIApi } = require("openai");

dotenv.config();

const openaiApiKey = process.env.OPENAI_API_KEY;
const discordBotToken = process.env.DISCORD_BOT_TOKEN;

const intents = new Discord.Intents(Discord.Intents.ALL);
intents.remove('GUILD_PRESENCES', 'TYPING_START');

const client = new Discord.Client({ intents });
let mention_queue = [];

const config = JSON.parse(fs.readFileSync('config.json'));


const args = process.argv.slice(2);
const modelArgIndex = args.findIndex((arg) => arg === '--model');
if (modelArgIndex !== -1 && args[modelArgIndex + 1]) {
  config.openai.model = args[modelArgIndex + 1];
}

async function process_mentions() {
    while (mention_queue.length > 0) {
        const message = mention_queue.shift();
        await send_text_to_discord(message);
    }
    setTimeout(process_mentions, 1000);
  }
  
async function send_openai_request(prompt) {

    const configuration = new Configuration({
        apiKey: openaiApiKey,
      });
    const openai = new OpenAIApi(configuration);

    let openaiConfig = config.openai;

    if (prompt.length > 0) {
        openaiConfig = Object.assign({}, openaiConfig, { prompt });
    }

    try {
        const completion = await openai.createCompletion(config.openai);
        return completion.data.choices[0].message.content;
    } catch (e) {
        console.error(`Error: ${e}`);
        return null;
    }
}
  
  // Other helper functions like contains_bad_words, send_result_to_discord, etc.
  

client.on('ready', async () => {
    console.log(`${client.user.tag} has connected to Discord!`);
    process_mentions();
});
  
  client.on('messageCreate', async (message) => {
    if (message.author.bot) return;
  
    const botMention = `<@!${client.user.id}>`;
  
    if (message.mentions.has(client.user)) {
      const commandWithPrefix = message.content.split(' ')[1];
      const command = commandWithPrefix.slice(1).toLowerCase();
  
      if (command === 'search') {
        const prompt = message.content.replace('!search', '').replace(botMention, '').trim();
        if (contains_bad_words(prompt, bad_words)) {
          await message.channel.send('Sorry, but I cannot search for content with certain explicit language.');
          return;
        }
  
        await message.channel.send('Searching for content...');
        const searchResults = await get_summary(prompt); // array of strings
        if (searchResults.length === 0) {
          await message.channel.send('Sorry, I couldn\'t find any content for that query.');
        } else {
          for (const result of searchResults) {
            await send_result_to_discord(result, message.channel, prompt);
          }
        }
      } else if (command === 'help') {
        await message.channel.send('Hello, I am a bot that uses GPT-3.5 to generate text and StableDiffusion to generate images. I can generate images, text, and search for content. You can use the following commands to interact with me:\n\n`!help` - Show this message\n`!generate [prompt]` - Generate an image based on the prompt\n`!search [query]` - Search for content based on the query\n`!clear_history` - Clear the conversation history for this channel');
      } else if (command === 'clear_history') {
        const channelId = message.channel.id;
        if (channelId in channel_message_history) {
          delete channel_message_history[channelId];
        }
        await message.channel.send('Cleared conversation history.');
      } else if (command === 'generate') {
        const prompt = message.content.replace('!generate', '').replace(botMention, '').trim();
        if (contains_bad_words(prompt, bad_words)) {
          await message.channel.send('Sorry, but I cannot generate content with certain explicit language.');
          return;
        }
  
        if (check_api_availability()) {
          await send_image_to_discord(prompt, message.channel);
        } else {
          await message.channel.send('I can\'t generate images right now.');
        }
      } else {
        mention_queue.push(message);
      }
    }
  });

  async function send_text_to_discord(message) {

    const system_prompt = config.system_prompt;
    const channelId = message.channel.id;
  
    if (!channel_message_history[channelId]) {
      channel_message_history[channelId] = [];
    }
  
    const authorMention = `<@${message.author.id}>`;
    channel_message_history[channelId].push({ role: 'user', content: `${authorMention}: ${message.content}` });
  
    if (channel_message_history[channelId].length > 10) {
      channel_message_history[channelId].shift();
      channel_message_history[channelId].shift();
    }
  
    const prompt = channel_message_history[channelId];
  
    // Add a system prompt to the prompt
    const systemPrompt = [
      {
        role: 'system',
        content: system_prompt,
      },
    ].concat(prompt);
  
    const lastResponse = await send_openai_request(systemPrompt);
  
    let response;
    if (lastResponse) {
      response = lastResponse.trim();
      console.log('Response sent.');
    } else {
      response = 'There was an error fetching the response from the server.';
      console.log(`Error: ${response}`);
    }
  
    channel_message_history[channelId].push({ role: 'assistant', content: response });
    // Create an embed with the bot's response
    const embed = new Discord.MessageEmbed()
      .setDescription(response)
      .setColor('#FF0000'); // Use Discord.Color.RED as hexadecimal
    await message.channel.send({ embeds: [embed] });
  }
  
client.login(discordBotToken);
