import streamlit as st
import pandas as pd
from scraper import fetch_raw_search_results, parse_flats_with_ai

st.set_page_config(page_title="BLR Flat Finder", page_icon="🏠", layout="wide")

st.title("🏠 Bengaluru Direct Flat & Flatmate Aggregator")
st.caption("Scans NoBroker, Housing.com, Reddit, and public Facebook groups in one click.")

# Automatically pull keys from Streamlit Secrets if available
serper_key = st.secrets.get("SERPER_API_KEY", "")
gemini_key = st.secrets.get("GEMINI_API_KEY", "")

# Sidebar Controls
with st.sidebar:
    # Only show manual input boxes if keys are NOT found in Secrets
    if not serper_key or not gemini_key:
        st.header("🔑 API Keys")
        if not serper_key:
            serper_key = st.text_input("Serper API Key", type="password")
        if not gemini_key:
            gemini_key = st.text_input("Gemini API Key", type="password")
        st.divider()
    else:
        st.success("✅ API Keys loaded from Secrets")

    st.header("📍 Search Filters")
    locality = st.selectbox(
        "Bengaluru Locality",
        ["Indiranagar", "Halasuru", "Koramangala", "HSR Layout", "MG Road", "Domlur", "Whitefield", "Bellandur", "Jayanagar"]
    )
    bhk = st.selectbox("Flat Type", ["1 RK", "1 BHK", "2 BHK", "3 BHK"])
    max_rent = st.number_input("Max Monthly Rent (₹)", min_value=5000, max_value=200000, value=35000, step=1000)
    owner_only = st.checkbox("Hide Brokers (Direct Owner / Flatmate Only)", value=True)
    
    scan_btn = st.button("🔍 Scan Bengaluru Web", type="primary", use_container_width=True)

# Main Execution
if scan_btn:
    if not serper_key or not gemini_key:
        st.error("Missing API keys. Please add them to Streamlit Secrets or paste them in the sidebar.")
    else:
        with st.spinner(f"Scanning portals & social feeds for {bhk} in {locality}..."):
            raw_data = fetch_raw_search_results(locality, bhk, serper_key)
            structured_flats = parse_flats_with_ai(raw_data, gemini_key)
            
        if not structured_flats:
            st.warning("No listings found. Try a broader locality or different BHK type.")
        else:
            df = pd.DataFrame(structured_flats)
            df = df.drop_duplicates(subset=["url"])
            
            if owner_only:
                df = df[df["is_broker"] == False]
            df = df[(df["monthly_rent_inr"] == 0) | (df["monthly_rent_inr"] <= max_rent)]
            
            col1, col2, col3 = st.columns(3)
            col1.metric("Flats Found", len(df))
            valid_rents = df[df["monthly_rent_inr"] > 0]["monthly_rent_inr"]
            avg_rent = f"₹{int(valid_rents.mean()):,}" if not valid_rents.empty else "N/A"
            col2.metric("Average Listed Rent", avg_rent)
            col3.metric("Direct Owner / No-Broker", len(df[df["is_broker"] == False]))
            
            st.dataframe(
                df,
                column_config={
                    "url": st.column_config.LinkColumn("Listing Link", display_text="Open Post 🔗"),
                    "monthly_rent_inr": st.column_config.NumberColumn("Rent (₹)", format="₹%d"),
                    "deposit_inr": st.column_config.NumberColumn("Deposit (₹)", format="₹%d"),
                    "is_broker": st.column_config.CheckboxColumn("Broker?")
                },
                use_container_width=True,
                hide_index=True
            )
            
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "📥 Download Flats as CSV",
                data=csv,
                file_name=f"blr_flats_{locality.lower()}_{bhk.replace(' ', '')}.csv",
                mime="text/csv"
            )
