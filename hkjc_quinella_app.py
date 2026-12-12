import streamlit as st
import requests
import time
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
from collections import defaultdict
import math

ENDPOINT = "https://info.cld.hkjc.com/graphql/base/"
HEADERS = {
    "Content-Type": "application/json",
    "Origin": "https://bet.hkjc.com",
    "Referer": "https://bet.hkjc.com/",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}
ODDS_QUERY = "query sp4e_racing_pmPool($date:String$venueCode:String$oddsTypes:[OddsType]$raceNo:Int){raceMeetings(date:$date venueCode:$venueCode){pmPools(oddsTypes:$oddsTypes raceNo:$raceNo){id status sellStatus oddsType lastUpdateTime oddsLastUpdateTime guarantee minTicketCost name_en name_ch leg{number races}cWinSelections{composite name_ch name_en starters}oddsNodes{combString oddsValue hotFavourite oddsDropValue bankerOdds{combString oddsValue}}}}}"

def fetch_quinella_odds(race_date, venue, race_no):
    variables = {"date": race_date, "venueCode": venue, "oddsTypes": ["QIN"], "raceNo": race_no}
    payload = {"operationName": "sp4e_racing_pmPool", "query": ODDS_QUERY, "variables": variables}
    try:
        r = requests.post(ENDPOINT, json=payload, headers=HEADERS, timeout=8)
        data = r.json()
        if "errors" in data or not data.get("data", {}).get("raceMeetings"):
            return None
        pools = data["data"]["raceMeetings"][0].get("pmPools", [])
        for pool in pools:
            if pool.get("oddsType") == "QIN":
                odds = {}
                for node in pool.get("oddsNodes", []):
                    comb = node.get("combString")
                    value = node.get("oddsValue")
                    if comb and value is not None:
                        odds[comb] = float(value)
                return odds
        return None
    except:
        return None

st.set_page_config(page_title="HKJC Quinella Tracker", layout="wide")
st.title("HKJC Quinella (連贏) Odds Movement Tracker")

col1, col2, col3 = st.columns(3)
with col1:
    race_date = st.text_input("Race Date (YYYY-MM-DD)", "2026-12-13")
with col2:
    venue = st.selectbox("Venue", ["ST", "HV"])
with col3:
    race_no = st.number_input("Race No.", 1, 12, 1)

interval = st.slider("Interval (seconds)", 2, 10, 3)
rounds = st.slider("Total rounds", 10, 60, 20)

if st.button("Start Tracking & Plot", type="primary"):
    progress = st.progress(0)
    status = st.empty()
    chart_placeholder = st.empty()
    summary_placeholder = st.empty()
    
    history = defaultdict(list)
    timestamps = []
    previous = None
    
    for i in range(rounds):
        odds = fetch_quinella_odds(race_date, venue, race_no)
        now = datetime.now().strftime("%H:%M:%S")
        timestamps.append(now)
        
        if odds:
            for comb, value in odds.items():
                history[comb].append(value)
            previous = odds
        else:
            if previous:
                for comb, value in previous.items():
                    history[comb].append(value)
        
        if history:
            # 只顯示最終賠率最高的前 15 個組合（避免圖太亂）
            final_odds = {comb: vals[-1] for comb, vals in history.items() if vals}
            top_combs = sorted(final_odds.keys(), key=lambda c: final_odds[c], reverse=True)[:15]
            
            df = pd.DataFrame({c: history[c] for c in top_combs})
            fig, ax = plt.subplots(figsize=(12, 6))
            
            colors = plt.cm.tab20.colors
            for idx, comb in enumerate(top_combs):
                color = colors[idx % len(colors)]
                ax.plot(range(len(df)), df[comb], 
                        label=f"{comb} ({final_odds[comb]:.1f})", 
                        marker="o", markersize=3, color=color)
            
            ax.set_title(f"{race_date} {venue} Race {race_no} — Quinella Odds Movement", fontsize=14, fontweight="bold")
            ax.set_xlabel("Measurement Number (each point = one poll)", fontsize=12)
            ax.set_ylabel("Quinella Odds", fontsize=12)
            ax.legend(bbox_to_anchor=(1.05, 1), loc="upper left", title="Combinations (final odds)", fontsize=8)
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            chart_placeholder.pyplot(fig)
            plt.close()
        
        status.text(f"Round {i+1}/{rounds} — {now}")
        progress.progress(min(1.0, (i + 1) / rounds))
        
        if i < rounds - 1:
            time.sleep(interval)
    
    if history and len(timestamps) > 1:
        scores = {}
        for comb, values in history.items():
            if len(values) < 2:
                continue
            probs = [1.0 / v for v in values]
            changes = [probs[j] - probs[j-1] for j in range(1, len(probs))]
            
            start_odds = values[0]
            n = len(changes)
            weighted_sum = 0.0
            weight_total = 0.0
            
            for idx, c in enumerate(changes):
                recency = math.exp((idx - (n - 1)) * 0.3)
                
                if c > 0:  # 落飛
                    base_weight = 1.5 + min(start_odds / 20, 3.0)  # 連贏賠率較高，調整係數
                else:      # 回飛
                    base_weight = 3.0
                
                w = base_weight * recency
                weighted_sum += c * w
                weight_total += w
            
            scores[comb] = weighted_sum / weight_total if weight_total > 0 else 0
        
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:8]
        
        with summary_placeholder.container():
            st.subheader("Top Quinella Combinations by Time-Weighted Score")
            for rank, (comb, score) in enumerate(ranked, 1):
                st.write(f"**{rank}. {comb}** — Score **{score:+.4f}**")

st.caption("Data source: HKJC GraphQL (personal use only) — Quinella")
