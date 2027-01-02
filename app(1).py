import csv
import io
import math
import urllib.request
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import yfinance as yf

FO_STOCKS = """360ONE ABB ACUTAAS ADANIENSOL ADANIENT ADANIGREEN ADANIPORTS ADANIPOWER ABCAPITAL ALKEM AMBER AMBUJACEM ANANDRATHI ANGELONE APARINDS APLAPOLLO APOLLOHOSP ASHOKLEY ASIANPAINT ASTRAL ATHERENERG
AUBANK AUROPHARMA DMART AXISBANK BAJAJ-AUTO BAJFINANCE BAJAJFINSV BANDHANBNK BANKBARODA BANKINDIA MAHABANK BDL BEL BHARATFORG BHEL BPCL BHARTIARTL BIOCON BLUESTARCO BOSCHLTD BRITANNIA BSE CANBK
CDSL CGPOWER CHOLAFIN CIPLA CUB COALINDIA COCHINSHIP COFORGE COLPAL CAMS CONCOR COROMANDEL CROMPTON CUMMINSIND CUPID DABUR DATAPATTNS DELHIVERY DIVISLAB DIXON DLF DRREDDY EICHERMOT ETERNAL
FEDERALBNK FORCEMOT FORTIS NYKAA GAIL GVT&D GLENMARK GMRAIRPORT GODFRYPHLP GODREJCP GODREJPROP GRASIM GROWW HAVELLS HBLENGINE HCLTECH HDFCAMC HDFCBANK HDFCLIFE HEROMOTOCO HINDALCO HAL
HINDPETRO HINDUNILVR HINDZINC POWERINDIA HYUNDAI ICICIBANK ICICIGI IDFCFIRSTB INDIANB INDHOTEL IOC IRFC INDUSTOWER INDUSINDBK NAUKRI INFY INDIGO ITC JINDALSTEL JIOFIN JSWENERGY JSWSTEEL
JUBLFOOD KALYANKJIL KARURVYSYA KAYNES KEI KFINTECH KOTAKBANK KPITTECH LTF LT LAURUSLABS LENSKART LICHSGFIN LICI LLOYDSME LODHA LTM LUPIN M&M MANAPPURAM MANKIND MARICO MARUTI MFSL MAXHEALTH
MAZDOCK MOTILALOFS MPHASIS MCX MUTHOOTFIN NATIONALUM NAVINFLUOR NBCC NESTLEIND NHPC NAM-INDIA NMDC NTPC OBEROIRLTY ONGC OIL PAYTM OFSS PAGEIND PATANJALI POLICYBZR PERSISTENT PETRONET PGEL
PHOENIXLTD PIIND PIDILITIND PNBHOUSING POLYCAB PFC POWERGRID PREMIERENE PRESTIGE PNB RADICO RVNL RBLBANK RECLTD RELIANCE SAGILITY MOTHERSON SBICARD SBILIFE SHREECEM SHRIRAMFIN SIEMENS ENRIN
SOLARINDS SONACOMS SRF SBIN SAIL SUNPHARMA SUPREMEIND SUZLON SWIGGY SYRMA TCS TATACONSUM TATAELXSI TMPV TATAPOWER TATASTEEL TDPOWERSYS TECHM TITAN TORNTPHARM TRENT TIINDIA TVSMOTOR
UJJIVANSFB ULTRACEMCO UNIONBANK UNITDSPR UNOMINDA UPL VBL VEDL VMM IDEA VOLTAS WAAREEENER WIPRO WOCKPHARMA YESBANK ZYDUSLIFE"""


FO_URL = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"
INDICES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"}


def parse_lots(text):
    lots = {}
    for row in csv.reader(io.StringIO(text)):
        cells = [x.strip() for x in row]
        if len(cells) < 3 or cells[1] in INDICES or cells[1].startswith("NIFTY") or cells[1].upper() == "SYMBOL":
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


N500_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"


def parse_n500(text):
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    return [r["Symbol"].strip() for r in rows if r.get("Symbol")]


@st.cache_data(ttl=43200, show_spinner=False)
def n500_list():
    req = urllib.request.Request(N500_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        symbols = parse_n500(r.read().decode("utf-8", "ignore"))
    if len(symbols) < 400:
        raise ValueError("Nifty 500 list adhoori")
    return symbols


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
    slope = ((ma.iloc[-1] / ma.iloc[-11]) - 1) * 100 / 10
    angle = math.degrees(math.atan(slope / unit))
    o, h, l, c = (float(df[k].iloc[-1]) for k in ["Open", "High", "Low", "Close"])
    m = float(ma.iloc[-1])
    # upar jaata MA, hari candle, close MA ke upar
    if not (min_angle <= angle <= max_angle and c > o and c > m):
        return None
    # pichhli 3 candle me se kisi ne MA ko chhua ho
    touched = bool((df["Low"].iloc[-3:] <= ma.iloc[-3:] * (1 + near_pct / 100)).any())
    kind = candle_type(o, h, l, c)
    strong = h > l and (c - o) >= 0.6 * (h - l)
    if touched and (kind or strong):
        grade, kind = "A: Setup", kind or "Strong green"
    elif c <= m * 1.05:
        grade, kind = "B: Watchlist", kind or "Green"
    else:
        return None
    return {"Grade": grade, "Candle time": df.index[-1], "Candle": kind,
            "Close": round(c, 2), "44 MA": round(m, 2), "Angle": round(angle, 1),
            "Entry (high ke upar)": round(h, 2), "Stop loss": round(l, 2),
            "Target (1:2)": round(h + 2 * (h - l), 2)}


# mode: (interval, period, 45° wala % slope, MA se doori %)
MODES = {"Swing (1 day)": ("1d", "2y", 0.25, 2.0),
         "Intraday (5 min)": ("5m", "1mo", 0.03, 0.3),
         "Intraday (15 min)": ("15m", "1mo", 0.05, 0.5)}


@st.cache_data(ttl=60, show_spinner=False)
def fetch(symbols, interval, period):
    tickers = [s + ".NS" for s in symbols]
    # 100-100 ke batch me, taaki Yahoo block kam kare
    parts = [yf.download(tickers[i:i + 100], period=period, interval=interval,
                         group_by="ticker", auto_adjust=False, progress=False)
             for i in range(0, len(tickers), 100)]
    return pd.concat(parts, axis=1)


def outcome(after, entry, sl, target, intraday_day=None):
    """Signal ke baad wali candles se result. Ek hi candle me dono lage to SL maante hain."""
    if intraday_day is not None:
        after = after[after.index.date == intraday_day]
    if len(after) == 0:
        return "Entry ka intezaar" if intraday_day is None else "Entry nahi hua"
    if after["High"].iloc[0] <= entry:  # agli candle me entry price paar nahi hua
        return "Entry nahi hua"
    for high, low in zip(after["High"], after["Low"]):
        if low <= sl:
            return "SL hit"
        if high >= target:
            return "Target hit"
    return "Chalu"


def history(df, lo, hi, unit, near, intraday, lookback=30, on_date=None):
    rows = []
    if on_date:
        ends = [i + 1 for i, t in enumerate(df.index) if t.date() == on_date and i >= 54]
    else:
        ends = range(max(55, len(df) - lookback), len(df) + 1)
    for end in ends:
        r = analyse(df.iloc[:end], lo, hi, unit, near)
        if not r or r["Grade"] != "A: Setup":
            continue
        t = r["Candle time"]
        status = outcome(df.iloc[end:], r["Entry (high ke upar)"], r["Stop loss"],
                         r["Target (1:2)"], t.date() if intraday else None)
        rows.append({"Signal time": t.strftime("%d-%m %H:%M" if intraday else "%d-%m-%Y"),
                     "Status": status, "Entry": r["Entry (high ke upar)"],
                     "Stop loss": r["Stop loss"], "Target": r["Target (1:2)"]})
    return rows


def swing_high(daily, wing=3):
    """Aakhri confirmed daily swing high: dono taraf ki `wing` candle se ooncha."""
    highs = daily["High"].tolist()
    for i in range(len(highs) - wing - 1, wing - 1, -1):
        if highs[i] > max(highs[i - wing:i]) and highs[i] >= max(highs[i + 1:i + wing + 1]):
            return float(highs[i])
    return None


def pdh_breakout(intra, daily, day, min_cr):
    today = intra[intra.index.date == day]
    prev = daily[daily.index.date < day].dropna(subset=["High"])
    if len(today) == 0 or len(prev) < 10:
        return None
    first = today.iloc[0]
    if (today.index[0].hour, today.index[0].minute) != (9, 15):
        return None
    close, high, low = float(first["Close"]), float(first["High"]), float(first["Low"])
    pdh, swing = float(prev["High"].iloc[-1]), swing_high(prev)
    crore = close * float(first["Volume"]) / 1e7  # lagbhag traded value
    if swing is None or not (close > pdh and close > swing and crore >= min_cr):
        return None
    entry, target = round(high, 2), round(high + 2 * (high - low), 2)
    after = today.iloc[1:]
    above = (after["High"] > entry).to_numpy()
    if above.any():
        status = outcome(after.iloc[above.argmax():], entry, round(low, 2), target, day)
    else:
        status = "Entry abhi nahi hua"
    return {"Value (Cr)": round(crore, 1), "Close": round(close, 2), "PDH": round(pdh, 2),
            "Swing high": round(swing, 2), "Entry": entry, "Stop loss": round(low, 2),
            "Target (1:2)": target, "Status": status}


def main():
    st.set_page_config(page_title="44 MA Swing Screener", layout="wide")
    st.title("44 MA Screener v9")
    st.caption("NSE: chadhta 44 SMA + bullish Hammer / Marubozu")
    section = st.radio("Scan", ["1. F&O Swing", "2. Nifty 500 Swing", "3. Intraday", "4. PDH Breakout"], horizontal=True)
    if section == "4. PDH Breakout":
        st.caption("Pehli 15 min candle: PDH aur daily swing high ke upar close + badi traded value")
        mode = "Intraday (15 min)"
        universe = st.radio("Share list", ["F&O stocks", "Nifty 500"], horizontal=True)
        min_cr = st.number_input("Pehli candle ki kam se kam value (crore Rs)", 1.0, 500.0, 15.0, 1.0)
    elif section == "3. Intraday":
        mode = st.radio("Time frame", ["Intraday (5 min)", "Intraday (15 min)"], horizontal=True)
        universe = st.radio("Share list", ["F&O stocks", "Nifty 500"], horizontal=True)
    else:
        mode = "Swing (1 day)"
        universe = "Nifty 500" if "Nifty 500" in section else "F&O stocks"
    interval, period, unit_default, near_default = MODES[mode]
    with st.sidebar:
        lo, hi = st.slider("44 MA ka angle (degree)", 0, 80, (10, 60))
        unit = st.number_input("45° = har candle par kitna % MA badhe", 0.005, 2.0, unit_default,
                               0.005, format="%.3f", key="unit" + interval)
        near = st.slider("Candle ka low MA se kitna paas (%)", 0.0, 5.0, near_default, 0.1,
                         key="near" + interval)
    try:
        lots = fo_lots()
    except Exception:
        lots = {}
    if universe == "Nifty 500":
        try:
            names = n500_list()
        except Exception:
            names = []
        up = st.file_uploader("ind_nifty500list.csv, auto load na ho to", type="csv", key="n500")
        if up:
            names = parse_n500(up.getvalue().decode("utf-8", "ignore")) or names
        if names:
            st.success(f"{len(names)} Nifty 500 shares load hue")
        else:
            st.warning("Nifty 500 list load nahi hui. NSE se CSV download karke upload karein.")
        text = st.text_area("Nifty 500 shares", " ".join(names), key="n500list" + str(len(names)))
    else:
        up = st.file_uploader("F&O list (fo_mktlots.csv), auto load na ho to", type="csv")
        if up:
            lots = parse_lots(up.getvalue().decode("utf-8", "ignore")) or lots
        if lots:
            st.success(f"{len(lots)} F&O stocks load hue")
        else:
            st.warning("NSE se poori F&O list nahi aayi. App me pehle se di gayi F&O list scan hogi.")
        text = st.text_area("F&O shares", " ".join(lots) if lots else " ".join(FO_STOCKS.split()),
                            key="list" + str(len(lots)))
    show_history = st.checkbox("Pichhle signals ka Target / SL result bhi dikhayein")
    day = st.date_input("Purani date ka data (aaj ke liye khali chhodein)", value=None,
                        max_value=datetime.now(ZoneInfo("Asia/Kolkata")).date(), format="DD-MM-YYYY")
    if not st.button("Scan karein", type="primary"):
        return
    symbols = sorted(set(text.upper().replace(",", " ").split()))
    if lots and universe == "F&O stocks":
        symbols = [s for s in symbols if s in lots]  # sirf F&O
    if not symbols:
        st.warning("Kam se kam ek symbol likhein.")
        return
    with st.spinner("Data aa raha hai..."):
        data = fetch(symbols, interval, period)
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    if section == "4. PDH Breakout":
        with st.spinner("Daily data aa raha hai..."):
            daily = fetch(symbols, "1d", "2y")
        frames = {}
        for s in symbols:
            try:
                df = data[s + ".NS"].dropna(subset=["Close"])
                if df.index.tz is None:
                    df.index = df.index.tz_localize("UTC")
                df.index = df.index.tz_convert("Asia/Kolkata")
                df = df[df.index + timedelta(minutes=15) <= now]
                if len(df):
                    frames[s] = df
            except KeyError:
                pass
        if not frames:
            st.warning("Data nahi mila. Thodi der baad scan karein.")
            return
        on = day or max(f.index[-1].date() for f in frames.values())
        found = []
        for s, df in frames.items():
            try:
                r = pdh_breakout(df, daily[s + ".NS"], on, min_cr)
            except KeyError:
                continue
            if r:
                found.append({"Share": s, "Chart": "https://www.tradingview.com/chart/?symbol=NSE:"
                              + s.replace("&", "_").replace("-", "_") + "&interval=15", **r})
        st.subheader(f"{on:%d-%m-%Y}: {len(found)} breakout ({len(frames)} scan hue)")
        if found:
            st.dataframe(pd.DataFrame(found).sort_values("Value (Cr)", ascending=False),
                         hide_index=True, width="stretch",
                         column_config={"Chart": st.column_config.LinkColumn(
                             "TradingView", display_text="Chart kholein")})
        else:
            st.info("Is din koi share teeno rule par khara nahi utra.")
        return
    rows, failed, past = [], [], []
    traded = False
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
                df = df[df.index + timedelta(minutes=int(interval[:-1])) <= now]
            if len(df) < 55:
                failed.append(s)
                continue
            if day:
                traded = traded or bool((df.index.date == day).any())
                past += [{"Share": s, **x} for x in
                         history(df, lo, hi, unit, near, interval != "1d", on_date=day)]
                continue
            if show_history:
                past += [{"Share": s, **x}
                         for x in history(df, lo, hi, unit, near, interval != "1d")]
            r = analyse(df, lo, hi, unit, near)
            if r and interval != "1d" and r["Candle time"].date() != now.date():
                r = None  # intraday me sirf aaj ke signal
            if r:
                r["Candle time"] = r["Candle time"].strftime("%d-%m-%Y" if interval == "1d" else "%d-%m %H:%M")
            if r:
                lot = lots.get(s)
                if lot:
                    r["Lot size"] = lot
                    r["SL par nuksaan / future lot (Rs)"] = round(
                        (r["Entry (high ke upar)"] - r["Stop loss"]) * lot)
                prev = analyse(df.iloc[:-1], lo, hi, unit, near)
                tv = {"1d": "D", "5m": "5", "15m": "15"}[interval]
                code = s.replace("&", "_").replace("-", "_")
                r = {"Chart": f"https://www.tradingview.com/chart/?symbol=NSE:{code}&interval={tv}", **r}
                rows.append({"Share": s, "Naya?": "Haan" if not prev else "Nahi", **r})
        except KeyError:
            failed.append(s)
    if day:
        st.subheader(f"{day:%d-%m-%Y}: {len(past)} A setup")
        if past:
            h = pd.DataFrame(past)
            st.write(" | ".join(f"{k}: {v}" for k, v in h["Status"].value_counts().items()))
            st.dataframe(h, hide_index=True, width="stretch")
        elif traded:
            st.info("Is date par koi A setup nahi bana.")
        else:
            st.warning("Is date ka data nahi mila: market band tha ya date bahut purani hai.")
        if failed:
            st.warning("Data nahi mila: " + ", ".join(failed))
        return
    a_count = sum(r["Grade"] == "A: Setup" for r in rows)
    st.subheader(f"{a_count} pakke setup ({len(symbols) - len(failed)} scan hue)")
    if rows:
        out = pd.DataFrame(rows).sort_values(["Grade", "Naya?", "Angle"],
                                             ascending=[True, True, False])
        # saare A setup, aur 10 poore karne ke liye B watchlist
        out = out.head(max(10, int((out["Grade"] == "A: Setup").sum())))
        st.dataframe(out, hide_index=True, width="stretch",
                     column_config={"Chart": st.column_config.LinkColumn("TradingView", display_text="Chart kholein")})
        st.download_button("CSV download karein", out.to_csv(index=False), "signals.csv")
    elif len(failed) < len(symbols):
        st.info("Abhi koi setup nahi mila. Intraday signal sirf aaj ki candle se aata hai.")
    if show_history:
        st.subheader("Pichhle A setup ka result (aakhri 30 candle)")
        if past:
            h = pd.DataFrame(past).iloc[::-1]
            hit = int((h["Status"] == "Target hit").sum())
            miss = int((h["Status"] == "SL hit").sum())
            st.write(f"Target hit: {hit} | SL hit: {miss} | Chalu: {int((h['Status'] == 'Chalu').sum())}")
            st.dataframe(h, hide_index=True, width="stretch")
        else:
            st.info("Pichhli 30 candle me koi A setup nahi mila.")
    if failed:
        st.warning("Data nahi mila: " + ", ".join(failed))
    st.caption("Sirf padhai ke liye, investment salah nahi. Trade se pehle chart check karein.")


if __name__ == "__main__":
    main()
