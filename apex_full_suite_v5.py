import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from datetime import datetime
import pytz

# ==========================================
# PAGE CONFIG
# ==========================================
st.set_page_config(
    page_title="Apex Master Techno-Funda Scanner v5",
    page_icon="📈",
    layout="wide"
)

st.title("📈 Apex Master Techno-Funda Scanner — v5")
st.caption("Genuine Accuracy Upgrades: Nifty 500 Market Regime • Relative Strength (RS) • Tight Base (VCP) • 40W EMA Trail")

# ==========================================
# SIDEBAR CONTROLS
# ==========================================
st.sidebar.header("⚙️ Scanner Settings")

# Capital & Risk Management
st.sidebar.subheader("💰 Position Sizing (1%–2% Risk)")
total_capital = st.sidebar.number_input("Total Capital (₹)", min_value=50000, value=1000000, step=50000)
risk_pct = st.sidebar.slider("Risk per Trade (%)", min_value=0.5, max_value=2.0, value=1.5, step=0.25)

# Technical Filters
st.sidebar.subheader("🎯 Accuracy Filters")
min_rs_rank = st.sidebar.slider("Min RS Percentile Rank", 50, 95, 75, step=5)
max_extension_pct = st.sidebar.slider("Anti-Chase: Max % Above 20 EMA", 5, 25, 12, step=1)
require_tight_base = st.sidebar.checkbox("Require Tight Base (10D Range < 30D Range)", value=True)
require_above_40w = st.sidebar.checkbox("Require Price Above Weekly 40 EMA", value=True)

# Telegram Settings
st.sidebar.subheader("📲 Telegram Alerts (Optional)")
tg_token = st.sidebar.text_input("Bot Token", type="password")
tg_chat_id = st.sidebar.text_input("Chat ID")

# ==========================================
# HELPER FUNCTIONS
# ==========================================
def get_ist_volume_multiplier():
    """Projects intraday volume to full-day volume during NSE market hours (9:15 AM - 3:30 PM IST)."""
    ist = pytz.timezone("Asia/Kolkata")
    now = datetime.now(ist)
    market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)

    if now.weekday() >= 5 or now < market_open or now >= market_close:
        return 1.0
    elapsed_mins = (now - market_open).total_seconds() / 60.0
    if elapsed_mins < 15:
        return 1.0
    total_mins = 375.0
    return min(total_mins / elapsed_mins, 15.0)

def send_telegram_alert(message):
    if not tg_token or not tg_chat_id:
        st.warning("Enter both Telegram Bot Token and Chat ID in the sidebar first.")
        return False
    url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
    payload = {"chat_id": tg_chat_id, "text": message, "parse_mode": "HTML"}
    try:
        r = requests.post(url, json=payload, timeout=10)
        return r.status_code == 200
    except Exception:
        return False

@st.cache_data(ttl=3600)
def get_market_regime():
    """Checks Nifty 500 (^CRSLDX) with fallback to Nifty 50 (^NSEI)."""
    for sym, name in [("^CRSLDX", "Nifty 500"), ("^NSEI", "Nifty 50")]:
        try:
            df = yf.download(sym, period="1y", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df is not None and len(df) > 200:
                close = df["Close"].dropna()
                last = float(close.iloc[-1])
                ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
                ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
                ema200 = float(close.ewm(span=200, adjust=False).mean().iloc[-1])

                if last > ema20 and last > ema50 and ema50 > ema200:
                    status = "GREEN"
                    note = "Strong Uptrend — Full position sizing allowed."
                elif last > ema200:
                    status = "YELLOW"
                    note = "Choppy / Pullback — Be selective, tighten stops."
                else:
                    status = "RED"
                    note = "Downtrend — Protect capital, avoid fresh breakouts."

                ret_3m = (last / float(close.iloc[-63]) - 1) if len(close) > 63 else 0
                ret_6m = (last / float(close.iloc[-126]) - 1) if len(close) > 126 else 0
                ret_12m = (last / float(close.iloc[0]) - 1)
                bench_score = 0.4 * ret_3m + 0.3 * ret_6m + 0.3 * ret_12m

                return {
                    "name": name, "status": status, "note": note,
                    "last": last, "ema20": ema20, "ema50": ema50, "ema200": ema200,
                    "bench_score": bench_score
                }
        except Exception:
            continue
    return None

@st.cache_data(ttl=86400)
def fetch_nse_universe():
    """Fetches full NSE equity list directly from NSE archives with fallback."""
    url = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            from io import StringIO
            df = pd.read_csv(StringIO(r.text))
            symbols = df[df[" SERIES"].str.strip() == "EQ"]["SYMBOL"].str.strip().tolist() if " SERIES" in df.columns else df["SYMBOL"].str.strip().tolist()
            return sorted(list(set(symbols)))
    except Exception:
        pass
    return [
        "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "SBIN", "BHARTIARTL", "LT",
        "BAJFINANCE", "KAYNES", "CDSL", "AZAD", "TECHNOE", "GPPL", "RSYSTEMS", "RAIN",
        "IFCI", "SURYAROSNI", "EKC", "PARADEEP", "HEG", "TRENT", "DIXON", "BEL", "HAL",
        "MCX", "BSE", "ANGELONE", "PERSISTENT", "COFORGE", "KPITTECH", "CUMMINSIND"
    ]

def analyze_stock(symbol, bench_score, vol_mult):
    ticker = f"{symbol}.NS"
    try:
        df = yf.download(ticker, period="15mo", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        if df is None or len(df) < 150:
            return None

        close = df["Close"].dropna()
        high = df["High"].dropna()
        low = df["Low"].dropna()
        vol = df["Volume"].dropna()

        last_price = float(close.iloc[-1])
        if last_price < 20:
            return None

        ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])

        weekly_close = close.resample("W").last().dropna()
        ema40w = float(weekly_close.ewm(span=40, adjust=False).mean().iloc[-1]) if len(weekly_close) >= 40 else float(close.ewm(span=200, adjust=False).mean().iloc[-1])
        above_40w = last_price > ema40w

        ext_from_20ema = ((last_price - ema20) / ema20) * 100

        range_10d = (float(high.iloc[-10:].max()) - float(low.iloc[-10:].min())) / last_price * 100
        range_30d = (float(high.iloc[-30:].max()) - float(low.iloc[-30:].min())) / last_price * 100
        is_tight = (range_10d < range_30d * 0.70) and (range_10d < 15.0)

        avg_vol_20 = float(vol.iloc[-21:-1].mean())
        curr_vol_proj = float(vol.iloc[-1]) * vol_mult
        vol_ratio = curr_vol_proj / avg_vol_20 if avg_vol_20 > 0 else 0
        vol_dry_up = float(vol.iloc[-5:].mean()) < avg_vol_20 * 0.85

        ret_3m = (last_price / float(close.iloc[-63]) - 1) if len(close) > 63 else 0
        ret_6m = (last_price / float(close.iloc[-126]) - 1) if len(close) > 126 else 0
        ret_12m = (last_price / float(close.iloc[-250]) - 1) if len(close) > 250 else (last_price / float(close.iloc[0]) - 1)
        stock_score = 0.4 * ret_3m + 0.3 * ret_6m + 0.3 * ret_12m
        rs_vs_bench = (stock_score - bench_score) * 100

        sl_price = max(ema40w, float(low.iloc[-10:].min()))
        if sl_price >= last_price:
            sl_price = last_price * 0.92
        risk_per_share = last_price - sl_price
        risk_amount = total_capital * (risk_pct / 100.0)
        qty = int(risk_amount / risk_per_share) if risk_per_share > 0 else 0

        return {
            "Symbol": symbol,
            "Price (₹)": round(last_price, 2),
            "RS Raw": round(rs_vs_bench, 2),
            "10D Range (%)": round(range_10d, 1),
            "30D Range (%)": round(range_30d, 1),
            "Tight Base": "✅ Yes" if is_tight else "No",
            "Vol Dry-Up": "✅" if vol_dry_up else "-",
            "Vol Ratio (IST)": round(vol_ratio, 2),
            "Ext vs 20EMA (%)": round(ext_from_20ema, 1),
            "Above 40W EMA": above_40w,
            "40W EMA (₹)": round(ema40w, 2),
            "Suggested SL (₹)": round(sl_price, 2),
            "Qty (Risk-Sized)": qty,
            "Screener": f"https://www.screener.in/company/{symbol}/consolidated/",
            "TradingView": f"https://www.tradingview.com/chart/?symbol=NSE:{symbol}"
        }
    except Exception:
        return None

# ==========================================
# 1. MARKET REGIME BANNER
# ==========================================
regime = get_market_regime()
if regime:
    col1, col2, col3, col4 = st.columns(4)
    color_icon = "🟢" if regime["status"] == "GREEN" else ("🟡" if regime["status"] == "YELLOW" else "🔴")
    col1.metric(f"{regime['name']} Regime", f"{color_icon} {regime['status']}")
    col2.metric("Index Close", f"{regime['last']:,.1f}")
    col3.metric("50 EMA", f"{regime['ema50']:,.1f}")
    col4.metric("200 EMA", f"{regime['ema200']:,.1f}")
    st.info(f"**Market Health Verdict:** {regime['note']}")
else:
    st.warning("Could not fetch Nifty 500 regime data right now.")

st.divider()

# ==========================================
# 2. UNIVERSE SELECTION & SCANNER
# ==========================================
all_nse = fetch_nse_universe()

scan_mode = st.radio(
    "Select Scan Universe:",
    ["Custom / Watchlist Symbols", "Full NSE Universe (Batch Scan)"],
    horizontal=True
)

if scan_mode == "Custom / Watchlist Symbols":
    default_list = "KAYNES, CDSL, AZAD, TECHNOE, GPPL, RSYSTEMS, RAIN, IFCI, SURYAROSNI, EKC, PARADEEP, HEG, TRENT, DIXON, BEL, HAL, MCX, BSE"
    user_input = st.text_area("Enter NSE Symbols (comma-separated):", value=default_list)
    symbols_to_scan = [s.strip().upper() for s in user_input.split(",") if s.strip()]
else:
    st.caption(f"Total NSE EQ stocks loaded: {len(all_nse)}. Scan in batches to avoid Yahoo Finance rate limits.")
    batch_size = st.slider("Batch Size", 50, 300, 100, step=50)
    start_idx = st.number_input("Start Index", min_value=0, max_value=max(0, len(all_nse) - 1), value=0, step=batch_size)
    symbols_to_scan = all_nse[start_idx : start_idx + batch_size]

if st.button("🚀 Run Apex v5 Scan", type="primary"):
    bench_score = regime["bench_score"] if regime else 0.0
    vol_mult = get_ist_volume_multiplier()

    results = []
    progress = st.progress(0)
    status_text = st.empty()

    for i, sym in enumerate(symbols_to_scan):
        status_text.text(f"Scanning {sym} ({i+1}/{len(symbols_to_scan)})...")
        res = analyze_stock(sym, bench_score, vol_mult)
        if res:
            results.append(res)
        progress.progress((i + 1) / len(symbols_to_scan))

    status_text.empty()
    progress.empty()

    if not results:
        st.error("No valid stock data returned. Try a smaller batch or check your internet connection.")
    else:
        df_res = pd.DataFrame(results)
        df_res["RS Rank"] = (df_res["RS Raw"].rank(pct=True) * 99).round(0).astype(int)

        filtered = df_res[
            (df_res["RS Rank"] >= min_rs_rank) &
            (df_res["Ext vs 20EMA (%)"] <= max_extension_pct) &
            (df_res["Ext vs 20EMA (%)"] >= -5.0)
        ]
        if require_tight_base:
            filtered = filtered[filtered["Tight Base"] == "✅ Yes"]
        if require_above_40w:
            filtered = filtered[filtered["Above 40W EMA"] == True]

        filtered = filtered.sort_values(by="RS Rank", ascending=False)
        st.session_state["apex_v5_results"] = filtered

        st.success(f"Scan complete! Found **{len(filtered)}** high-conviction setups out of {len(df_res)} scanned.")

# ==========================================
# 3. DISPLAY RESULTS & TELEGRAM ALERT
# ==========================================
if "apex_v5_results" in st.session_state and not st.session_state["apex_v5_results"].empty:
    res_df = st.session_state["apex_v5_results"]

    st.dataframe(
        res_df[[
            "Symbol", "Price (₹)", "RS Rank", "Tight Base", "Vol Dry-Up",
            "Vol Ratio (IST)", "Ext vs 20EMA (%)", "40W EMA (₹)",
            "Suggested SL (₹)", "Qty (Risk-Sized)", "Screener", "TradingView"
        ]],
        column_config={
            "Screener": st.column_config.LinkColumn("Screener.in", display_text="Open"),
            "TradingView": st.column_config.LinkColumn("TradingView", display_text="Chart")
        },
        use_container_width=True,
        hide_index=True
    )

    if st.button("📲 Send Top Setups to Telegram"):
        top_picks = res_df.head(10)
        lines = [f"<b>🚀 Apex v5 High-Conviction Setups</b>\nRegime: {regime['status'] if regime else 'N/A'}\n"]
        for _, row in top_picks.iterrows():
            lines.append(
                f"• <b>{row['Symbol']}</b> | ₹{row['Price (₹)']} | RS: {row['RS Rank']} | "
                f"SL: ₹{row['Suggested SL (₹)']} | Qty: {row['Qty (Risk-Sized)']}"
            )
        if send_telegram_alert("\n".join(lines)):
            st.success("Sent to Telegram!")
        else:
            st.error("Failed to send Telegram message. Check your Token and Chat ID.")
