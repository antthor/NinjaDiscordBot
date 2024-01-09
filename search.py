
import os
from googleapiclient.discovery import build
from summarizer import Summarizer
from transformers import pipeline, AutoTokenizer
import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
import concurrent.futures
import asyncio
import os
import httpx

from dotenv import load_dotenv

load_dotenv()
google_api_key = os.getenv("GOOGLE_API_KEY")

# Use a smaller and faster pre-trained model
model_name = "google/pegasus-xsum"
tokenizer = AutoTokenizer.from_pretrained(model_name)
summarizer = pipeline("summarization", model=model_name, tokenizer=tokenizer, device=0)  # Set device=0 to use GPU

def clean_html(html):
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text()
    cleaned_text = ' '.join(text.split())
    return cleaned_text

async def summarize_batch(batch):
    loop = asyncio.get_event_loop()
    with concurrent.futures.ThreadPoolExecutor() as executor:
        summaries = await loop.run_in_executor(executor, lambda: summarizer(batch, max_length=75, min_length=30, do_sample=False))
    return summaries

            
async def process_url(url, batch_size=8):
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url)
        if response.status_code == 200:
            soup = BeautifulSoup(response.content, "html.parser")
            for element in soup(["script", "style", "noscript", "iframe", "embed", "object", "param", "img", "svg", "figure", "figcaption", "header", "footer", "nav", "aside", "audio", "video", "button", "input"]):
                element.extract()
            text = soup.get_text()
            clean_text = " ".join(text.split())
            if clean_text:
                max_length = 1024
                summary = ""

                chunks = [clean_text[i:i+max_length] for i in range(0, len(clean_text), max_length)]

                # Process chunks in parallel batches
                summaries = []
                for i in range(0, len(chunks), batch_size):
                    batch = chunks[i:i + batch_size]
                    batch_summaries = await summarize_batch(batch)
                    summaries.extend([summary['summary_text'] for summary in batch_summaries])

                summary = " ".join(summaries)

                return summary.strip()
    except Exception as e:
        print(f"Error processing URL: {url}\n{e}")
        return None

# Function that searches google via googleapis and returns the summary of the first result
async def get_summary(query):
    # Set up the Google API client
    # google_api_key = ""
    cx = "014354128692240372031:npgwlhyzbem"
    service = build("customsearch", "v1", developerKey=google_api_key)

    # Perform the search
    results = service.cse().list(
        q=query,
        cx=cx,
        gl="countryUK",
        lr="lang_en",
        num=1,
        c2coff=1
    ).execute()

    if "items" in results:
        urls = [result["link"] for result in results["items"]]

        print(f"Found {len(urls)} results"
                f" out of {results['searchInformation']['totalResults']} total results")
                
        summaries = await asyncio.gather(*(process_url(url) for url in urls))

        valid_summaries = [summary for summary in summaries if summary is not None]

        if valid_summaries:
            print(f"Found {len(valid_summaries)} valid summaries"
                    f" out of {len(summaries)} summaries")
            # Concatenate summaries only up to 1000 tokens
            return valid_summaries
        else:
            return ["No valid results found"]
    else:
        return ["No results found"]

#query = "RTX4090"
#summaries = await get_summary(query)
#for i, summary in enumerate(summaries):
#    print(f"Summary {i+1}: {summary}\n")