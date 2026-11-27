import asyncio
from contextlib import asynccontextmanager
import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

candles_store = {}
last_prices = {}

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
    print("[Binodex] Подключено к /graphic")
    for sub in SUBSCRIPTIONS:
        payload = {
            "method": "SUBSCRIBE",
            "symbol": sub["symbol"],
            "interval": sub["interval"],
            "otc": sub["otc"]
        }
        await sio.emit("graphic", payload, namespace="/graphic")
        await asyncio.sleep(0.08)

@sio.on("graphic", namespace="/graphic")
async def on_graphic(data):
    if not isinstance(data, dict) or "price" not in data:
        return

    symbol = data["symbol"]
    price = float(data["price"])
    ts_sec = int(data["timestamp"] / 1000)
    minute_ts = (ts_sec // 60) * 60

    last_prices[symbol] = price

    if symbol not in candles_store:
        candles_store[symbol] = []

    candles = candles_store[symbol]
    if not candles or candles[-1]["time"] < minute_ts:
        candles.append({
            "time": minute_ts,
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
            except Exception as e:
                print(f"[Binodex] Повтор через 5 сек: {e}")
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

def calc_ema(values, period):
    k = 2 / (period + 1)
    ema = values[0]
    for v in values[1:]:
        ema = v * k + ema * (1 - k)
    return ema

def analyze_trend_pullback(candles):
    """
    Стратегия: 3 EMA (9, 21, 50) + Stochastic (5, 3) на откате по тренду
    """
    if len(candles) < 25:
        return {
            "trend": "WAIT",
            "stoch": 50.0,
            "ema9": 0,
            "ema21": 0,
            "signal": "WAIT",
            "confidence": 0,
            "reason": f"Накопление базы ({len(candles)}/25 свечей). Не входить до завершения сбора."
        }

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]

    last_c = candles[-1]
    prev_c = candles[-2]
    price = last_c["close"]

    ema9 = calc_ema(closes[-30:], 9)
    ema21 = calc_ema(closes[-45:], 21)
    ema50 = calc_ema(closes[-60:], min(50, len(closes)))

    # Stochastic %K (период 5)
    low5 = min(lows[-5:])
    high5 = max(highs[-5:])
    stoch_k = ((price - low5) / (high5 - low5) * 100) if (high5 - low5) > 0 else 50.0

    # Предыдущий Stochastic %K
    prev_low5 = min(lows[-6:-1])
    prev_high5 = max(highs[-6:-1])
    prev_stoch = ((prev_c["close"] - prev_low5) / (prev_high5 - prev_low5) * 100) if (prev_high5 - prev_low5) > 0 else 50.0

    # Проверка веера EMA (строгий тренд)
    uptrend = (ema9 > ema21 > ema50) and (ema9 - ema21 > 0)
    downtrend = (ema9 < ema21 < ema50) and (ema21 - ema9 > 0)

    trend_label = "UP" if uptrend else ("DOWN" if downtrend else "FLAT")
    signal = "NEUTRAL"
    confidence = 0
    reason = "Рынок во флэте или без отката к EMA. Пропускаем во избежание минуса."

    # 1. ВХОД ВВЕРХ (CALL): строгий восходящий веер EMA + откат к EMA9/21 + выход Stochastic снизу вверх + зелёная свеча
    if uptrend:
        pulled_back = (last_c["low"] <= ema9 * 1.0002) or (prev_c["low"] <= ema21 * 1.0002)
        stoch_turn_up = (prev_stoch <= 30) and (stoch_k > prev_stoch)
        bullish_candle = price > last_c["open"]

        if pulled_back and stoch_turn_up and bullish_candle:
            signal = "BUY"
            confidence = min(94, int(86 + (30 - prev_stoch) * 0.25))
            reason = f"Трендовый отбой ВВЕРХ: веер EMA(9>21>50), откат к скользящей и разворот Stochastic ({round(prev_stoch)}→{round(stoch_k)}%)."

    # 2. ВХОД ВНИЗ (PUT): строгий нисходящий веер EMA + откат вверх к EMA9/21 + разворот Stochastic сверху вниз + красная свеча
    elif downtrend:
        pulled_back = (last_c["high"] >= ema9 * 0.9998) or (prev_c["high"] >= ema21 * 0.9998)
        stoch_turn_down = (prev_stoch >= 70) and (stoch_k < prev_stoch)
        bearish_candle = price < last_c["open"]

        if pulled_back and stoch_turn_down and bearish_candle:
            signal = "SELL"
            confidence = min(94, int(86 + (prev_stoch - 70) * 0.25))
            reason = f"Трендовый отбой ВНИЗ: веер EMA(9<21<50), ретест скользящей и разворот Stochastic ({round(prev_stoch)}→{round(stoch_k)}%)."

    return {
        "trend": trend_label,
        "stoch": round(stoch_k, 1),
        "ema9": round(ema9, 5),
        "ema21": round(ema21, 5),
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
        "candles_ready": {k: len(v) for k, v in candles_store.items()}
    }

@app.get("/api/scan")
async def scan_best():
    opportunities = []
    for sym, candles in candles_store.items():
        res = analyze_trend_pullback(candles)
        if res["signal"] in ("BUY", "SELL"):
            opportunities.append({
                "symbol": sym,
                "price": last_prices.get(sym),
                "signal": res["signal"],
                "confidence": res["confidence"],
                "stoch": res["stoch"],
                "reason": res["reason"]
            })
    opportunities.sort(key=lambda x: x["confidence"], reverse=True)
    return {"signals": opportunities}

@app.get("/api/market")
async def get_market(symbol: str = "EUR/USD-OTC"):
    candles = candles_store.get(symbol, [])
    indicators = analyze_trend_pullback(candles)
    return {
        "symbol": symbol,
        "price": last_prices.get(symbol),
        "candles": candles,
        "indicators": indicators
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
