import csv
import io
import math
import urllib.request
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import yfinance as yf

NIFTY50 = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BAJAJFINSV
BEL BHARTIARTL CIPLA COALINDIA DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH HDFCBANK HDFCLIFE
HINDALCO HINDUNILVR ICICIBANK ITC INFY INDIGO JSWSTEEL JIOFIN KOTAKBANK LT M&M MARUTI MAXHEALTH
NTPC NESTLEIND ONGC POWERGRID RELIANCE SBILIFE SHRIRAMFIN SBIN SUNPHARMA TCS TATACONSUM TMPV
TATASTEEL TECHM TITAN TRENT ULTRACEMCO WIPRO"""


FO_URL = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"
INDICES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"}


def parse_lots(text):
    lots = {}
    for row in csv.reader(io.StringIO(text)):
        cells = [x.strip() for x in row]
        if len(cells) < 3 or cells[1] in INDICES or cells[1].upper() == "SYMBOL":
            continue
        lot = next((x for x in cells[2:] if x.isdigit()), None)
        if cells[1] and lot:
            lots[cells[1]] = int(lot)
    return lots


@st.cache_data(ttl=43200, show_spinner=False)
def fo_lots():
    req = urllib.request.Request(FO_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        lots = parse_lots(r.read().decode("utf-8", "ignore"))
    if len(lots) < 100:  # galat ya adhoori file
        raise ValueError("F&O list adhoori")
    return lots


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
    return {"Candle time": df.index[-1], "Candle": kind, "Close": round(c, 2),
            "44 MA": round(m, 2), "Angle": round(angle, 1),
            "Entry (high ke upar)": round(h, 2), "Stop loss": round(l, 2),
            "Target (1:2)": round(h + 2 * (h - l), 2)}


# mode: (interval, period, 45° wala % slope, MA se doori %)
MODES = {"Swing (1 day)": ("1d", "1y", 0.25, 2.0),
         "Intraday (5 min)": ("5m", "1mo", 0.03, 0.3)}


@st.cache_data(ttl=60, show_spinner=False)
def fetch(symbols, interval, period):
    return yf.download([s + ".NS" for s in symbols], period=period, interval=interval,
                       group_by="ticker", auto_adjust=False, progress=False)


def main():
    st.set_page_config(page_title="44 MA Swing Screener", layout="wide")
    st.title("44 MA Screener")
    st.caption("NSE: chadhta 44 SMA + bullish Hammer / Marubozu")
    mode = st.radio("Trading type", list(MODES), horizontal=True)
    interval, period, unit_default, near_default = MODES[mode]
    with st.sidebar:
        lo, hi = st.slider("44 MA ka angle (degree)", 0, 80, (30, 60))
        unit = st.number_input("45° = har candle par kitna % MA badhe", 0.005, 2.0, unit_default,
                               0.005, format="%.3f", key="unit" + interval)
        near = st.slider("Candle ka low MA se kitna paas (%)", 0.0, 5.0, near_default, 0.1,
                         key="near" + interval)
    try:
        lots = fo_lots()
    except Exception:
        lots = {}
    up = st.file_uploader("F&O list (fo_mktlots.csv), auto load na ho to", type="csv")
    if up:
        lots = parse_lots(up.getvalue().decode("utf-8", "ignore")) or lots
    if lots:
        st.success(f"{len(lots)} F&O stocks load hue")
    else:
        st.warning("NSE se poori F&O list nahi aayi. Abhi sirf Nifty 50 (F&O) scan hoga.")
    text = st.text_area("F&O shares", " ".join(lots) if lots else NIFTY50,
                        key="list" + str(len(lots)))
    if not st.button("Scan karein", type="primary"):
        return
    symbols = sorted(set(text.upper().replace(",", " ").split()))
    if lots:
        symbols = [s for s in symbols if s in lots]  # sirf F&O
    if not symbols:
        st.warning("Kam se kam ek symbol likhein.")
        return
    with st.spinner("Data aa raha hai..."):
        data = fetch(symbols, interval, period)
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    rows, failed = [], []
    for s in symbols:
        try:
            df = data[s + ".NS"].dropna(subset=["Close"])
            # adhoori (chal rahi) candle hata do
            if interval == "1d":
                if len(df) and df.index[-1].date() == now.date() and now.time() < time(15, 45):
                    df = df.iloc[:-1]
            else:
                if df.index.tz is None:
                    df.index = df.index.tz_localize("UTC")
                df.index = df.index.tz_convert("Asia/Kolkata")
                df = df[df.index + timedelta(minutes=5) <= now]
            if len(df) < 55:
                failed.append(s)
                continue
            r = analyse(df, lo, hi, unit, near)
            if r and interval == "5m" and r["Candle time"].date() != now.date():
                r = None  # intraday me sirf aaj ke signal
            if r:
                r["Candle time"] = r["Candle time"].strftime("%d-%m-%Y" if interval == "1d" else "%d-%m %H:%M")
            if r:
                lot = lots.get(s)
                if lot:
                    r["Lot size"] = lot
                    r["SL par nuksaan / future lot (Rs)"] = round(
                        (r["Entry (high ke upar)"] - r["Stop loss"]) * lot)
                rows.append({"Share": s, **r})
        except KeyError:
            failed.append(s)
    st.subheader(f"{len(rows)} share mile ({len(symbols) - len(failed)} scan hue)")
    if rows:
        out = pd.DataFrame(rows).sort_values("Angle", ascending=False)
        st.dataframe(out, hide_index=True, use_container_width=True)
        st.download_button("CSV download karein", out.to_csv(index=False), "signals.csv")
    elif len(failed) < len(symbols):
        st.info("Abhi koi setup nahi mila. Intraday signal sirf aaj ki candle se aata hai.")
    if failed:
        st.warning("Data nahi mila: " + ", ".join(failed))
    st.caption("Sirf padhai ke liye, investment salah nahi. Trade se pehle chart check karein.")


if __name__ == "__main__":
    main()
