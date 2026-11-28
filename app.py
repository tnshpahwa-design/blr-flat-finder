import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from scraper import scrape_bengaluru_flats

st.set_page_config(page_title="BLR Rent Map & Data Engine", page_icon="📍", layout="wide")

st.title("📍 Bengaluru Direct Rent Map & Flat Data Engine")
st.caption("Scrapes live owner & flatmate data across Bengaluru — real rents, metro lines, zero brokerage.")

serper_key = st.secrets.get("SERPER_API_KEY", "")
gemini_key = st.secrets.get("GEMINI_API_KEY", "")
firecrawl_key = st.secrets.get("FIRECRAWL_API_KEY", "")

with st.sidebar:
    if not serper_key or not gemini_key:
        st.header("🔑 API Keys")
        if not serper_key:
            serper_key = st.text_input("Serper API Key", type="password")
        if not gemini_key:
            gemini_key = st.text_input("Gemini API Key", type="password")
        st.divider()
    else:
        st.success("✅ API Keys active")

    st.header("🎯 Target Micro-Market")
    locality = st.selectbox(
        "Neighborhood",
        ["Indiranagar", "Halasuru", "Koramangala", "HSR Layout", "MG Road", "Domlur", "Whitefield", "Bellandur", "Jayanagar", "Malleswaram"]
    )
    bhk = st.selectbox("Configuration", ["1 RK", "1 BHK", "2 BHK", "3 BHK"])
    listing_filter = st.radio("Looking For", ["All", "Whole Flat", "Room / Flatmate"])
    max_rent = st.slider("Max Monthly Rent (₹)", min_value=5000, max_value=120000, value=40000, step=1000)
    owner_only = st.checkbox("Strict Zero-Brokerage Only", value=True)
    
    scan_btn = st.button("🚀 Scrape & Map Flats", type="primary", use_container_width=True)

if "flat_data" not in st.session_state:
    st.session_state.flat_data = []

if scan_btn:
    if not serper_key or not gemini_key:
        st.error("Add SERPER_API_KEY and GEMINI_API_KEY in Streamlit Secrets first.")
    else:
        with st.spinner(f"Scraping & geocoding {bhk} data in {locality}..."):
            st.session_state.flat_data = scrape_bengaluru_flats(
                locality, bhk, serper_key, gemini_key, firecrawl_key
            )

if st.session_state.flat_data:
    df = pd.DataFrame(st.session_state.flat_data).drop_duplicates(subset=["source_url"])
    
    if owner_only:
        df = df[df["is_broker"] == False]
    if listing_filter != "All":
        df = df[df["listing_type"] == listing_filter]
    df = df[(df["monthly_rent_inr"] == 0) | (df["monthly_rent_inr"] <= max_rent)]

    # Top Rent Benchmark Bar
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Mapped Pins", len(df))
    valid_rents = df[df["monthly_rent_inr"] > 0]["monthly_rent_inr"]
    c2.metric("Median Area Rent", f"₹{int(valid_rents.median()):,}" if not valid_rents.empty else "N/A")
    valid_deps = df[df["deposit_inr"] > 0]["deposit_inr"]
    c3.metric("Median Deposit", f"₹{int(valid_deps.median()):,}" if not valid_deps.empty else "N/A")
    c4.metric("Direct Contacts Found", len(df[~df["contact_details"].str.contains("Available on source", na=False)]))

    # Interactive Bengaluru Map
    st.subheader("🗺️ Live Rent Map")
    center_lat = df["latitude"].mean() if not df.empty else 12.9716
    center_lng = df["longitude"].mean() if not df.empty else 77.5946
    m = folium.Map(location=[center_lat, center_lng], zoom_start=14, tiles="CartoDB positron")

    for _, row in df.iterrows():
        pin_color = "green" if row["listing_type"] == "Whole Flat" else "blue"
        rent_label = f"₹{row['monthly_rent_inr']:,}/mo" if row["monthly_rent_inr"] > 0 else "Rent on request"
        popup_html = f"""
        <b>{row['title']}</b><br>
        <b>Type:</b> {row['listing_type']} ({row['bhk_type']})<br>
        <b>Rent:</b> {rent_label} | <b>Deposit:</b> ₹{row['deposit_inr']:,}<br>
        <b>Metro:</b> {row['metro_line']}<br>
        <b>Details:</b> {row['preferences']}<br>
        <b>Contact:</b> {row['contact_details']}
        """
        folium.Marker(
            [row["latitude"], row["longitude"]],
            popup=folium.Popup(popup_html, max_width=280),
            tooltip=f"{row['bhk_type']} • {rent_label}",
            icon=folium.Icon(color=pin_color, icon="home")
        ).add_to(m)

    st_folium(m, width=None, height=450, returned_objects=[])

    # Structured Property Cards (No raw link clutter)
    st.subheader("📋 Extracted Flat & Flatmate Data")
    for _, row in df.iterrows():
        with st.container(border=True):
            col_a, col_b, col_c = st.columns([3, 1.5, 1.5])
            with col_a:
                badge = "🟢 WHOLE FLAT" if row["listing_type"] == "Whole Flat" else "🔵 FLATMATE / ROOM"
                st.markdown(f"**{badge} • {row['title']}**")
                st.caption(f"📍 {row['locality']} ({row['metro_line']})  |  🛋️ {row['furnishing']}  |  ✨ {row['preferences']}")
            with col_b:
                rent_str = f"₹{row['monthly_rent_inr']:,}/mo" if row["monthly_rent_inr"] > 0 else "Check Contact"
                dep_str = f"₹{row['deposit_inr']:,}" if row["deposit_inr"] > 0 else "Not listed"
                st.markdown(f"**Rent:** {rent_str}")
                st.caption(f"Deposit: {dep_str}")
            with col_c:
                st.markdown(f"**Contact:** `{row['contact_details']}`")
                st.link_button("Verify Original Post", row["source_url"], use_container_width=True)

    # Export Full Dataset
    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button("📥 Download Complete Dataset (CSV)", csv, f"blr_rent_data_{locality.lower()}.csv", "text/csv")
