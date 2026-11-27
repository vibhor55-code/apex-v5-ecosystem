import os
import requests
import yfinance as yf
import pandas as pd

TG_TOKEN = os.environ.get("TG_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

WATCHLIST = [
    "KAYNES", "CDSL", "AZAD", "TECHNOE", "GPPL", "RSYSTEMS", "RAIN", "IFCI",
    "SURYAROSNI", "EKC", "PARADEEP", "HEG", "TRENT", "DIXON", "BEL", "HAL",
    "MCX", "BSE", "ANGELONE", "PERSISTENT", "COFORGE", "KPITTECH", "CUMMINSIND",
    "RELIANCE", "HDFCBANK", "ICICIBANK", "SBIN", "BAJFINANCE", "LT"
]

def send_telegram(msg):
    if not TG_TOKEN or not TG_CHAT_ID:
        print("Missing TG_TOKEN or TG_CHAT_ID")
        return
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": TG_CHAT_ID, "text": msg, "parse_mode": "HTML"}, timeout=15)

def get_regime():
    for sym in ["^CRSLDX", "^NSEI"]:
        df = yf.download(sym, period="1y", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        if df is not None and len(df) > 200:
            c = df["Close"].dropna()
            last = float(c.iloc[-1])
            e20 = float(c.ewm(span=20, adjust=False).mean().iloc[-1])
            e50 = float(c.ewm(span=50, adjust=False).mean().iloc[-1])
            e200 = float(c.ewm(span=200, adjust=False).mean().iloc[-1])
            status = "🟢 GREEN" if (last > e20 and last > e50 and e50 > e200) else ("🟡 YELLOW" if last > e200 else "🔴 RED")
            bench = 0.4 * (last / float(c.iloc[-63]) - 1) + 0.3 * (last / float(c.iloc[-126]) - 1) + 0.3 * (last / float(c.iloc[0]) - 1)
            return status, bench
    return "N/A", 0.0

def run_scan():
    regime, bench = get_regime()
    picks = []

    for sym in WATCHLIST:
        try:
            df = yf.download(f"{sym}.NS", period="15mo", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df is None or len(df) < 150:
                continue

            c, h, l = df["Close"].dropna(), df["High"].dropna(), df["Low"].dropna()
            last = float(c.iloc[-1])
            e20 = float(c.ewm(span=20, adjust=False).mean().iloc[-1])
            w_close = c.resample("W").last().dropna()
            e40w = float(w_close.ewm(span=40, adjust=False).mean().iloc[-1])

            ext20 = (last - e20) / e20 * 100
            r10 = (float(h.iloc[-10:].max()) - float(l.iloc[-10:].min())) / last * 100
            r30 = (float(h.iloc[-30:].max()) - float(l.iloc[-30:].min())) / last * 100
            is_tight = (r10 < r30 * 0.70) and (r10 < 15.0)

            s_score = 0.4 * (last / float(c.iloc[-63]) - 1) + 0.3 * (last / float(c.iloc[-126]) - 1) + 0.3 * (last / float(c.iloc[0]) - 1)
            rs_raw = (s_score - bench) * 100

            if last > e40w and is_tight and (-5 <= ext20 <= 12) and rs_raw > 0:
                sl = round(max(e40w, float(l.iloc[-10:].min())), 2)
                picks.append((rs_raw, sym, round(last, 2), sl))
        except Exception:
            continue

    picks.sort(reverse=True)
    lines = [f"<b>🚀 Apex v5 Daily Alert</b>", f"Market Regime: <b>{regime}</b>\n"]
    if not picks:
        lines.append("No tight-base leaders triggered today.")
    else:
        for _, sym, price, sl in picks[:10]:
            lines.append(f"• <b>{sym}</b> | ₹{price} | SL: ₹{sl}")
    send_telegram("\n".join(lines))

if __name__ == "__main__":
    run_scan()
