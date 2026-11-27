import asyncio
import math
from contextlib import asynccontextmanager
import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Свечи по таймфреймам в секундах: 30 сек, 60 сек (1м), 120 сек (2м)
candles_store = {30: {}, 60: {}, 120: {}}
last_prices = {}

# Соответствие ТФ (в сек) -> время экспирации (в мин)
TF_TO_EXP = {
    30: 3,   # 30 сек -> вход на 3 мин
    60: 5,   # 1 мин  -> вход на 5 мин
    120: 5,  # 2 мин  -> вход на 5 мин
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

    for tf_sec in (30, 60, 120):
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

def analyze_dual_strategy(candles, tf_sec: int, strategy: str):
    exp_min = TF_TO_EXP.get(tf_sec, 3)
    tf_label = "30С" if tf_sec == 30 else ("1М" if tf_sec == 60 else "2М")

    if len(candles) < 26:
        return {
            "trend": "WAIT",
            "metric": 0.0,
            "rsi": 50.0,
            "stoch": 50.0,
            "tf_sec": tf_sec,
            "exp": exp_min,
            "signal": "WAIT",
            "confidence": 0,
            "reason": f"ТФ {tf_label}: накопление свечей ({len(candles)}/26). Для 30С это займёт ~13 минут."
        }

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    last_c = candles[-1]
    price = last_c["close"]

    # Общие индикаторы: EMA, MACD, RSI(7), Stochastic(5)
    ema9_list = calc_ema_series(closes, 9)
    ema21_list = calc_ema_series(closes, 21)
    ema9_now, ema21_now = ema9_list[-1], ema21_list[-1]

    ema12_list = calc_ema_series(closes, 12)
    ema26_list = calc_ema_series(closes, 26)
    macd_series = [ema12_list[i] - ema26_list[i] for i in range(len(closes))]
    macd_now = macd_series[-1]
    macd_prev = macd_series[-2]

    # RSI (7)
    gains, losses = [], []
    for i in range(len(closes) - 7, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / 7
    avg_loss = sum(losses) / 7
    rs = avg_gain / avg_loss if avg_loss != 0 else 100
    rsi = round(100 - (100 / (1 + rs)), 1)

    # Stochastic %K (5)
    low5 = min(lows[-5:])
    high5 = max(highs[-5:])
    stoch = round(((price - low5) / (high5 - low5) * 100) if (high5 - low5) > 0 else 50.0, 1)

    trend_label = "UP" if ema9_now > ema21_now else ("DOWN" if ema9_now < ema21_now else "FLAT")
    signal = "NEUTRAL"
    confidence = 0
    reason = ""

    if strategy == "extremes":
        # СТРАТЕГИЯ 2: RSI + MACD + Stochastic сходятся на ВЕРХАХ (PUT) или НИЗАХ (CALL)
        # Для 30с и 1м -> вход 3 мин; для 2м -> вход 5 мин
        ext_exp = 3 if tf_sec in (30, 60) else 5

        # Схождение на верхах: RSI >= 70, Stochastic >= 78, MACD высоко выше нуля (и начинает загибаться или на пике)
        macd_peak_high = (macd_now > 0) and (macd_now >= max(macd_series[-10:]) * 0.85)
        macd_peak_low = (macd_now < 0) and (macd_now <= min(macd_series[-10:]) * 0.85)

        if (rsi >= 70) and (stoch >= 78) and macd_peak_high:
            signal = "SELL"
            exp_min = ext_exp
            confidence = min(95, int(87 + (rsi - 70) * 0.4))
            reason = f"ВЕРХИ ТФ {tf_label} → Вход {exp_min} мин ВНИЗ (PUT): RSI({rsi}), Stoch({stoch}%) и MACD сошлись в верхней зоне перекупленности."

        elif (rsi <= 30) and (stoch <= 22) and macd_peak_low:
            signal = "BUY"
            exp_min = ext_exp
            confidence = min(95, int(87 + (30 - rsi) * 0.4))
            reason = f"НИЗЫ ТФ {tf_label} → Вход {exp_min} мин ВВЕРХ (CALL): RSI({rsi}), Stoch({stoch}%) и MACD сошлись в нижней зоне перепроданности."
        else:
            exp_min = ext_exp
            reason = f"ТФ {tf_label}: ждём схождения RSI ({rsi}), Stoch ({stoch}%) и MACD на верхах или низах."

    else:
        # СТРАТЕГИЯ 1: Пересечение EMA(9/21) + MACD(0) + Расширение Bollinger Bands
        fresh_cross_up = (ema9_now > ema21_now) and any(ema9_list[-i] <= ema21_list[-i] for i in range(2, 5))
        fresh_cross_down = (ema9_now < ema21_now) and any(ema9_list[-i] >= ema21_list[-i] for i in range(2, 5))
        macd_cross_up = (macd_now > 0) and (macd_prev <= 0 or macd_series[-3] <= 0)
        macd_cross_down = (macd_now < 0) and (macd_prev >= 0 or macd_series[-3] >= 0)

        bb_w_now = calc_bb_width(closes[-20:])
        bb_w_prev = calc_bb_width(closes[-22:-2])
        bb_expanding = bb_w_now > bb_w_prev * 1.03

        if (ema9_now > ema21_now) and (macd_now > 0) and (fresh_cross_up or macd_cross_up) and bb_expanding and (price > last_c["open"]):
            signal = "BUY"
            exp_pct = round(((bb_w_now / bb_w_prev) - 1) * 100, 1) if bb_w_prev > 0 else 5.0
            confidence = min(95, int(88 + min(exp_pct, 7)))
            reason = f"ТФ {tf_label} → Вход {exp_min} мин ВВЕРХ: EMA9>EMA21, MACD>0 и канал BB расширился (+{exp_pct}%)."

        elif (ema9_now < ema21_now) and (macd_now < 0) and (fresh_cross_down or macd_cross_down) and bb_expanding and (price < last_c["open"]):
            signal = "SELL"
            exp_pct = round(((bb_w_now / bb_w_prev) - 1) * 100, 1) if bb_w_prev > 0 else 5.0
            confidence = min(95, int(88 + min(exp_pct, 7)))
            reason = f"ТФ {tf_label} → Вход {exp_min} мин ВНИЗ: EMA9<EMA21, MACD<0 и канал BB расширился (+{exp_pct}%)."
        else:
            reason = f"ТФ {tf_label}: ждём пересечения EMA(9/21) + MACD(0) + расширения канала Боллинджера."

    return {
        "trend": trend_label,
        "metric": round(macd_now * 100000, 2),
        "rsi": rsi,
        "stoch": stoch,
        "tf_sec": tf_sec,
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
        "candles_30s": {k: len(v) for k, v in candles_store[30].items()}
    }

@app.get("/api/scan")
async def scan_best(tf: int = 30, strategy: str = "trend"):
    tf_sec = tf if tf in (30, 60, 120) else 30
    opportunities = []
    for sym, candles in candles_store[tf_sec].items():
        res = analyze_dual_strategy(candles, tf_sec, strategy)
        if res["signal"] in ("BUY", "SELL"):
            opportunities.append({
                "symbol": sym,
                "price": last_prices.get(sym),
                "signal": res["signal"],
                "confidence": res["confidence"],
                "exp": res["exp"],
                "reason": res["reason"]
            })
    opportunities.sort(key=lambda x: x["confidence"], reverse=True)
    return {"signals": opportunities}

@app.get("/api/market")
async def get_market(symbol: str = "EUR/USD-OTC", tf: int = 30, strategy: str = "trend"):
    tf_sec = tf if tf in (30, 60, 120) else 30
    candles = candles_store[tf_sec].get(symbol, [])
    indicators = analyze_dual_strategy(candles, tf_sec, strategy)
    return {
        "symbol": symbol,
        "tf": tf_sec,
        "exp": indicators["exp"],
        "price": last_prices.get(symbol),
        "candles": candles,
        "indicators": indicators
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
