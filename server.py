import asyncio
import math
from contextlib import asynccontextmanager
import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Храним свечи по таймфреймам: candles_store[tf_sec][symbol] = [...]
candles_store = {60: {}, 120: {}, 180: {}}
last_prices = {}

TF_TO_EXP = {
    1: 3,   # 1m -> вход на 3 мин
    2: 5,   # 2m -> вход на 5 мин
    3: 10,  # 3m -> вход на 10 мин
}

SUBSCRIPTIONS = [
    {"symbol": "EUR/USD", "otc": False, "interval": "1m"},
    {"symbol": "GBP/USD", "otc": False, "interval": "1m"},
    {"symbol": "USD/JPY", "otc": False, "interval": "1m"},
    {"symbol": "EUR/GBP", "otc": False, "interval": "1m"},
    {"symbol": "AUD/USD", "otc": False, "interval": "1m"},
    {"symbol": "USD/CAD", "otc": False, "interval": "1m"},
    {"symbol": "EUR/JPY", "otc": False, "interval": "1m"},
    {"symbol": "EUR/USD", "otc": True, "interval": "1m"},
    {"symbol": "GBP/USD", "otc": True, "interval": "1m"},
    {"symbol": "AUD/USD", "otc": True, "interval": "1m"},
    {"symbol": "GBP/JPY", "otc": True, "interval": "1m"},
    {"symbol": "USD/CHF", "otc": True, "interval": "1m"},
    {"symbol": "BTC", "otc": True, "interval": "1m"},
    {"symbol": "ETH", "otc": True, "interval": "1m"},
]

sio = socketio.AsyncClient(reconnection=True, reconnection_delay=3)

@sio.event(namespace="/graphic")
async def connect():
    for sub in SUBSCRIPTIONS:
        payload = {
            "method": "SUBSCRIBE",
            "symbol": sub["symbol"],
            "interval": sub["interval"],
            "otc": sub["otc"]
        }
        await sio.emit("graphic", payload, namespace="/graphic")
        await asyncio.sleep(0.08)

def update_tf_candle(tf_sec: int, symbol: str, price: float, ts_sec: int):
    bucket_ts = (ts_sec // tf_sec) * tf_sec
    store = candles_store[tf_sec]
    if symbol not in store:
        store[symbol] = []

    candles = store[symbol]
    if not candles or candles[-1]["time"] < bucket_ts:
        candles.append({
            "time": bucket_ts,
            "open": price,
            "high": price,
            "low": price,
            "close": price
        })
        if len(candles) > 150:
            candles.pop(0)
    else:
        c = candles[-1]
        c["high"] = max(c["high"], price)
        c["low"] = min(c["low"], price)
        c["close"] = price

@sio.on("graphic", namespace="/graphic")
async def on_graphic(data):
    if not isinstance(data, dict) or "price" not in data:
        return

    symbol = data["symbol"]
    price = float(data["price"])
    ts_sec = int(data["timestamp"] / 1000)
    last_prices[symbol] = price

    for tf_sec in (60, 120, 180):
        update_tf_candle(tf_sec, symbol, price, ts_sec)

async def socket_worker():
    while True:
        if not sio.connected:
            try:
                await sio.connect(
                    "https://api-coins.binodex.app",
                    socketio_path="market",
                    transports=["websocket"],
                    namespaces=["/graphic"],
                    headers={"Origin": "https://binodex.app", "User-Agent": "Mozilla/5.0"}
                )
            except Exception:
                pass
        await asyncio.sleep(5)

async def time_ping_loop():
    while True:
        await asyncio.sleep(15)
        if sio.connected:
            try:
                await sio.emit("time_ping", namespace="/graphic")
            except Exception:
                pass

@asynccontextmanager
async def lifespan(app: FastAPI):
    t1 = asyncio.create_task(socket_worker())
    t2 = asyncio.create_task(time_ping_loop())
    yield
    t1.cancel()
    t2.cancel()
    if sio.connected:
        await sio.disconnect()

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def calc_ema_series(values, period):
    k = 2 / (period + 1)
    series = [values[0]]
    for v in values[1:]:
        series.append(v * k + series[-1] * (1 - k))
    return series

def calc_bb_width(closes_slice):
    n = len(closes_slice)
    sma = sum(closes_slice) / n
    var = sum((x - sma) ** 2 for x in closes_slice) / n
    return 4.0 * math.sqrt(var)

def analyze_strategy(candles, tf_min: int):
    exp_min = TF_TO_EXP.get(tf_min, 3)
    if len(candles) < 28:
        return {
            "trend": "WAIT",
            "stoch": 0.0,
            "ema9": 0,
            "ema21": 0,
            "tf": tf_min,
            "exp": exp_min,
            "signal": "WAIT",
            "confidence": 0,
            "reason": f"ТФ {tf_min}м: накопление свечей ({len(candles)}/28) для MACD и канала Боллинджера."
        }

    closes = [c["close"] for c in candles]
    last_c = candles[-1]
    price = last_c["close"]

    # 1. Пересечение EMA 9 / EMA 21 + глобальный тренд EMA 50
    ema9_list = calc_ema_series(closes, 9)
    ema21_list = calc_ema_series(closes, 21)
    ema50_list = calc_ema_series(closes, min(50, len(closes)))

    ema9_now, ema21_now, ema50_now = ema9_list[-1], ema21_list[-1], ema50_list[-1]
    fresh_cross_up = (ema9_now > ema21_now) and any(ema9_list[-i] <= ema21_list[-i] for i in range(2, 5))
    fresh_cross_down = (ema9_now < ema21_now) and any(ema9_list[-i] >= ema21_list[-i] for i in range(2, 5))

    # 2. MACD (12, 26) пересекает нулевую линию
    ema12_list = calc_ema_series(closes, 12)
    ema26_list = calc_ema_series(closes, 26)
    macd_now = ema12_list[-1] - ema26_list[-1]
    macd_prev = ema12_list[-2] - ema26_list[-2]
    macd_prev2 = ema12_list[-3] - ema26_list[-3]

    macd_cross_up = (macd_now > 0) and (macd_prev <= 0 or macd_prev2 <= 0)
    macd_cross_down = (macd_now < 0) and (macd_prev >= 0 or macd_prev2 >= 0)

    # 3. Расширение канала Боллинджера (20)
    bb_width_now = calc_bb_width(closes[-20:])
    bb_width_prev = calc_bb_width(closes[-22:-2])
    bb_expanding = bb_width_now > bb_width_prev * 1.03

    # 4. Фильтр силы тела свечи (без длинных встречных фитилей)
    full_range = last_c["high"] - last_c["low"]
    body = abs(price - last_c["open"])
    strong_body = (full_range > 0) and (body / full_range >= 0.55)

    trend_label = "UP" if ema9_now > ema21_now else ("DOWN" if ema9_now < ema21_now else "FLAT")
    signal = "NEUTRAL"
    confidence = 0
    reason = f"ТФ {tf_min}м: ждём совпадения EMA(9/21) + MACD(0) + расширения Bollinger."

    if (ema9_now > ema21_now) and (price > ema50_now) and (macd_now > 0) and (fresh_cross_up or macd_cross_up) and bb_expanding and strong_body and (price > last_c["open"]):
        signal = "BUY"
        exp_pct = round(((bb_width_now / bb_width_prev) - 1) * 100, 1) if bb_width_prev > 0 else 5.0
        confidence = min(95, int(89 + min(exp_pct, 6)))
        reason = f"ТФ {tf_min}м → Вход на {exp_min} мин ВВЕРХ: EMA9>EMA21, MACD>0, канал BB расширился (+{exp_pct}%), тело свечи сильное."

    elif (ema9_now < ema21_now) and (price < ema50_now) and (macd_now < 0) and (fresh_cross_down or macd_cross_down) and bb_expanding and strong_body and (price < last_c["open"]):
        signal = "SELL"
        exp_pct = round(((bb_width_now / bb_width_prev) - 1) * 100, 1) if bb_width_prev > 0 else 5.0
        confidence = min(95, int(89 + min(exp_pct, 6)))
        reason = f"ТФ {tf_min}м → Вход на {exp_min} мин ВНИЗ: EMA9<EMA21, MACD<0, канал BB расширился (+{exp_pct}%), тело свечи сильное."

    return {
        "trend": trend_label,
        "stoch": round(macd_now * 100000, 2),
        "ema9": round(ema9_now, 5),
        "ema21": round(ema21_now, 5),
        "tf": tf_min,
        "exp": exp_min,
        "signal": signal,
        "confidence": confidence,
        "reason": reason
    }

@app.get("/")
async def root():
    return {
        "status": "online",
        "connected": sio.connected,
        "symbols": list(last_prices.keys()),
        "candles_1m": {k: len(v) for k, v in candles_store[60].items()}
    }

@app.get("/api/scan")
async def scan_best(tf: int = 1):
    tf_min = tf if tf in (1, 2, 3) else 1
    tf_sec = tf_min * 60
    opportunities = []
    for sym, candles in candles_store[tf_sec].items():
        res = analyze_strategy(candles, tf_min)
        if res["signal"] in ("BUY", "SELL"):
            opportunities.append({
                "symbol": sym,
                "price": last_prices.get(sym),
                "signal": res["signal"],
                "confidence": res["confidence"],
                "tf": tf_min,
                "exp": res["exp"],
                "reason": res["reason"]
            })
    opportunities.sort(key=lambda x: x["confidence"], reverse=True)
    return {"signals": opportunities}

@app.get("/api/market")
async def get_market(symbol: str = "EUR/USD-OTC", tf: int = 1):
    tf_min = tf if tf in (1, 2, 3) else 1
    tf_sec = tf_min * 60
    candles = candles_store[tf_sec].get(symbol, [])
    indicators = analyze_strategy(candles, tf_min)
    return {
        "symbol": symbol,
        "tf": tf_min,
        "exp": indicators["exp"],
        "price": last_prices.get(symbol),
        "candles": candles,
        "indicators": indicators
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
