import json
import requests
from google import genai
from google.genai import errors
from pydantic import BaseModel, Field

class FlatPin(BaseModel):
    title: str = Field(description="Clean property summary, e.g. '2BHK Semi-Furnished near Halasuru Metro'")
    listing_type: str = Field(description="'Whole Flat' or 'Room / Flatmate'")
    locality: str = Field(description="Specific Bengaluru neighborhood or landmark")
    metro_line: str = Field(description="'Purple Line', 'Green Line', 'Yellow Line', 'Pink Line', or 'Other'")
    latitude: float = Field(description="Approximate Bengaluru latitude for this exact locality/landmark (e.g. 12.9784 for Indiranagar)")
    longitude: float = Field(description="Approximate Bengaluru longitude for this exact locality/landmark (e.g. 77.6408 for Indiranagar)")
    bhk_type: str = Field(description="'1 RK', '1 BHK', '2 BHK', '3 BHK', or '4+ BHK'")
    monthly_rent_inr: int = Field(description="Monthly rent in INR (0 if unknown)")
    deposit_inr: int = Field(description="Security deposit in INR (0 if unknown)")
    furnishing: str = Field(description="'Furnished', 'Semi-Furnished', 'Unfurnished', or 'Not Specified'")
    preferences: str = Field(description="Extracted rules/amenities like 'Veg only, Non-smoker, Covered parking' or 'Open to all'")
    is_broker: bool = Field(description="True if broker/agency/service charge is mentioned; False if direct owner or flatmate")
    contact_details: str = Field(description="Extracted phone number, WhatsApp, or social handle; 'Available on source post' if hidden")
    source_url: str = Field(description="Original source URL")

class FlatPinBatch(BaseModel):
    flats: list[FlatPin]

def enrich_with_firecrawl(url: str, firecrawl_key: str) -> str:
    """Fetches full markdown text of a listing page if Firecrawl key is provided."""
    if not firecrawl_key:
        return ""
    try:
        res = requests.post(
            "https://api.firecrawl.dev/v1/scrape",
            headers={"Authorization": f"Bearer {firecrawl_key.strip()}", "Content-Type": "application/json"},
            json={"url": url, "formats": ["markdown"], "onlyMainContent": True},
            timeout=15
        )
        if res.status_code == 200:
            return res.json().get("data", {}).get("markdown", "")[:3500]
    except Exception:
        pass
    return ""

def scrape_bengaluru_flats(locality: str, bhk: str, serper_key: str, gemini_key: str, firecrawl_key: str = "") -> list[dict]:
    """Discovers public Bengaluru rental data and converts it into structured map pins."""
    queries = [
        f'site:reddit.com/r/bangalore "{locality}" "{bhk}" OR "flatmate" OR "room" rent 2026',
        f'site:facebook.com/groups "Flats and Flatmates Bangalore" "{locality}" "{bhk}"',
        f'site:nobroker.in "{locality}" "{bhk}" rent bangalore',
        f'site:housing.com "{locality}" "{bhk}" rent bangalore'
    ]
    
    raw_items = []
    headers = {"X-API-KEY": serper_key.strip(), "Content-Type": "application/json"}
    
    for q in queries:
        res = requests.post(
            "https://google.serper.dev/search",
            headers=headers,
            json={"q": q, "num": 8, "gl": "in"}
        )
        if res.status_code == 200:
            for item in res.json().get("organic", []):
                link = item.get("link", "")
                full_text = enrich_with_firecrawl(link, firecrawl_key) if firecrawl_key else ""
                raw_items.append({
                    "title": item.get("title", ""),
                    "snippet": item.get("snippet", ""),
                    "full_page_content": full_text,
                    "url": link
                })

    if not raw_items:
        return []

    client = genai.Client(api_key=gemini_key.strip())
    prompt = f"""
    You are building a zero-brokerage Bengaluru rental data engine like bengaluru.rent.
    Extract clean, structured flat and flatmate listings from these scraped records in {locality}, Bengaluru.
    - Convert '25k' to 25000, '1.2L' to 120000.
    - Estimate accurate Bengaluru latitude and longitude coordinates based on the specific street, metro station, or sub-locality mentioned (Bengaluru center is ~12.9716, 77.5946). Add tiny 0.001 offsets if multiple flats share the same neighborhood so pins don't overlap completely.
    - Extract any phone numbers, WhatsApp contacts, or Reddit/FB usernames into contact_details.
    - Flag is_broker=True if any brokerage, service charge, or real estate agency is detected.

    Scraped Data:
    {json.dumps(raw_items)}
    """

    last_error = None
    for model_id in ["gemini-3.8-flash", "gemini-3.5-flash-lite"]:
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": FlatPinBatch,
                },
            )
            return json.loads(response.text).get("flats", [])
        except errors.ClientError as e:
            last_error = e
            continue

    raise RuntimeError(f"Gemini API Error ({last_error.code}): {last_error.message}")
