import json
import requests
from google import genai
from google.genai import errors
from pydantic import BaseModel, Field

class FlatListing(BaseModel):
    title: str = Field(description="Short title of the flat/room")
    locality: str = Field(description="Bengaluru neighborhood, e.g. Indiranagar, Halasuru, HSR")
    bhk_type: str = Field(description="1RK, 1BHK, 2BHK, 3BHK, or Shared Room")
    monthly_rent_inr: int = Field(description="Monthly rent in INR (0 if not mentioned)")
    deposit_inr: int = Field(description="Security deposit in INR (0 if not mentioned)")
    is_broker: bool = Field(description="True if posted by a broker or mentions brokerage/service charge; False if direct owner/flatmate")
    contact_info: str = Field(description="Phone number, WhatsApp, or 'Check Link' if not visible")
    source: str = Field(description="NoBroker, Housing, Reddit, Facebook, or Other")
    url: str = Field(description="Direct link to the listing")

class ListingBatch(BaseModel):
    listings: list[FlatListing]

def fetch_raw_search_results(locality: str, bhk: str, serper_api_key: str) -> list[dict]:
    """Queries Google Search via Serper across portals & social groups."""
    queries = [
        f'site:nobroker.in "{locality}" "{bhk}" rent bangalore',
        f'site:housing.com "{locality}" "{bhk}" rent bangalore',
        f'site:reddit.com/r/bangalore "{locality}" "{bhk}" OR "flatmate" OR "flat" rent',
        f'site:facebook.com/groups "Flats and Flatmates Bangalore" "{locality}" "{bhk}"'
    ]
    
    all_results = []
    headers = {"X-API-KEY": serper_api_key.strip(), "Content-Type": "application/json"}
    
    for q in queries:
        response = requests.post(
            "https://google.serper.dev/search",
            headers=headers,
            json={"q": q, "num": 10, "gl": "in"}
        )
        if response.status_code == 200:
            organic = response.json().get("organic", [])
            for item in organic:
                all_results.append({
                    "title": item.get("title", ""),
                    "snippet": item.get("snippet", ""),
                    "link": item.get("link", "")
                })
    return all_results

def parse_flats_with_ai(raw_results: list[dict], gemini_api_key: str) -> list[dict]:
    """Uses Gemini to clean messy search snippets into structured flat data."""
    if not raw_results:
        return []
        
    client = genai.Client(api_key=gemini_api_key.strip())
    prompt = f"""
    Extract Bengaluru rental flat listings from these search results. 
    Convert '25k' to 25000, '1.5L' to 150000. 
    Flag is_broker=True if you see words like 'brokerage', 'service charge', '15 days rent', or agency names.
    
    Raw Data:
    {json.dumps(raw_results)}
    """
    
    try:
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": ListingBatch,
            },
        )
        parsed = json.loads(response.text)
        return parsed.get("listings", [])
    except errors.ClientError as e:
        raise RuntimeError(f"Gemini API Error ({e.code}): {e.message}")
