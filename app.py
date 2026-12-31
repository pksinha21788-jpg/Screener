import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import yfinance as yf

NIFTY50 = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BAJAJFINSV
BEL BHARTIARTL CIPLA COALINDIA DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH HDFCBANK HDFCLIFE
HINDALCO HINDUNILVR ICICIBANK ITC INFY INDIGO JSWSTEEL JIOFIN KOTAKBANK LT M&M MARUTI MAXHEALTH
NTPC NESTLEIND ONGC POWERGRID RELIANCE SBILIFE SHRIRAMFIN SBIN SUNPHARMA TCS TATACONSUM TMPV
TATASTEEL TECHM TITAN TRENT ULTRACEMCO WIPRO"""


def candle_type(o, h, l, c):
    rng, body = h - l, c - o
    if rng <= 0 or body <= 0:  # sirf bullish (hari) candle
        return None
    upper, lower = h - c, o - l
    if body >= 0.9 * rng:
        return "Marubozu"
    if lower >= 2 * body and upper <= 0.15 * rng:
        return "Hammer"
    return None


def analyse(df, min_angle, max_angle, unit, near_pct):
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    if len(df) < 55:
        return None
    ma = df["Close"].rolling(44).mean()
    # 10 din ka average roz ka % slope, angle me badla hua
    slope = ((ma.iloc[-1] / ma.iloc[-11]) - 1) * 100 / 10
    angle = math.degrees(math.atan(slope / unit))
    o, h, l, c = (float(df[k].iloc[-1]) for k in ["Open", "High", "Low", "Close"])
    m = float(ma.iloc[-1])
    kind = candle_type(o, h, l, c)
    touches = l <= m * (1 + near_pct / 100) and c > m
    if not (kind and touches and min_angle <= angle <= max_angle):
        return None
    return {"Date": df.index[-1].date(), "Candle": kind, "Close": round(c, 2),
            "44 MA": round(m, 2), "Angle": round(angle, 1),
            "Entry (high ke upar)": round(h, 2), "Stop loss": round(l, 2),
            "Target (1:2)": round(h + 2 * (h - l), 2)}


@st.cache_data(ttl=1800, show_spinner=False)
def fetch(symbols):
    return yf.download([s + ".NS" for s in symbols], period="1y", interval="1d",
                       group_by="ticker", auto_adjust=False, progress=False)


def main():
    st.set_page_config(page_title="44 MA Swing Screener", layout="wide")
    st.title("44 MA Swing Screener")
    st.caption("NSE, daily time frame: chadhta 44 SMA + bullish Hammer / Marubozu")
    with st.sidebar:
        lo, hi = st.slider("44 MA ka angle (degree)", 0, 80, (30, 60))
        unit = st.number_input("45° = roz kitna % MA badhe", 0.05, 2.0, 0.25, 0.05)
        near = st.slider("Candle ka low MA se kitna paas (%)", 0.0, 5.0, 2.0, 0.5)
    text = st.text_area("Shares (NSE symbol, space ya comma se alag)", NIFTY50)
    if not st.button("Scan karein", type="primary"):
        return
    symbols = sorted(set(text.upper().replace(",", " ").split()))
    if not symbols:
        st.warning("Kam se kam ek symbol likhein.")
        return
    with st.spinner("Data aa raha hai..."):
        data = fetch(symbols)
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    rows, failed = [], []
    for s in symbols:
        try:
            df = data[s + ".NS"].dropna(subset=["Close"])
            # market band hone se pehle aaj ki adhoori candle hata do
            if len(df) and df.index[-1].date() == now.date() and now.time() < time(15, 45):
                df = df.iloc[:-1]
            if len(df) < 55:
                failed.append(s)
                continue
            r = analyse(df, lo, hi, unit, near)
            if r:
                rows.append({"Share": s, **r})
        except KeyError:
            failed.append(s)
    st.subheader(f"{len(rows)} share mile ({len(symbols) - len(failed)} scan hue)")
    if rows:
        out = pd.DataFrame(rows).sort_values("Angle", ascending=False)
        st.dataframe(out, hide_index=True, use_container_width=True)
        st.download_button("CSV download karein", out.to_csv(index=False), "signals.csv")
    elif len(failed) < len(symbols):
        st.info("Aaj koi setup nahi bana. Angle ya MA ki doori badal kar dekhein.")
    if failed:
        st.warning("Data nahi mila: " + ", ".join(failed))
    st.caption("Sirf padhai ke liye, investment salah nahi. Trade se pehle chart check karein.")


if __name__ == "__main__":
    main()
