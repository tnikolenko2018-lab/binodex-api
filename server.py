import asyncio
import math
from contextlib import asynccontextmanager
import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

candles_store = {}
last_prices = {}

SUBSCRIPTIONS = [
    # Обычные биржевые пары (работают в будни во время сессий)
    {"symbol": "EUR/USD", "otc": False, "interval": "1m", "display": "EUR/USD"},
    {"symbol": "GBP/USD", "otc": False, "interval": "1m", "display": "GBP/USD"},
    {"symbol": "USD/JPY", "otc": False, "interval": "1m", "display": "USD/JPY"},
    {"symbol": "EUR/GBP", "otc": False, "interval": "1m", "display": "EUR/GBP"},
    {"symbol": "AUD/USD", "otc": False, "interval": "1m", "display": "AUD/USD"},
    {"symbol": "USD/CAD", "otc": False, "interval": "1m", "display": "USD/CAD"},
    {"symbol": "EUR/JPY", "otc": False, "interval": "1m", "display": "EUR/JPY"},
    # OTC и Крипта (работают 24/7)
    {"symbol": "EUR/USD", "otc": True, "interval": "1m", "display": "EUR/USD-OTC"},
    {"symbol": "GBP/USD", "otc": True, "interval": "1m", "display": "GBP/USD-OTC"},
    {"symbol": "AUD/USD", "otc": True, "interval": "1m", "display": "AUD/USD-OTC"},
    {"symbol": "GBP/JPY", "otc": True, "interval": "1m", "display": "GBP/JPY-OTC"},
    {"symbol": "USD/CHF", "otc": True, "interval": "1m", "display": "USD/CHF-OTC"},
    {"symbol": "BTC", "otc": True, "interval": "1m", "display": "BTC-OTC"},
    {"symbol": "ETH", "otc": True, "interval": "1m", "display": "ETH-OTC"},
]

sio = socketio.AsyncClient(reconnection=True, reconnection_delay=3)

@sio.event(namespace="/graphic")
async def connect():
    print("[Binodex] Подключено к /graphic, подписка на 14 пар...")
    for sub in SUBSCRIPTIONS:
        payload = {
            "method": "SUBSCRIBE",
            "symbol": sub["symbol"],
            "interval": sub["interval"],
            "otc": sub["otc"]
        }
        await sio.emit("graphic", payload, namespace="/graphic")
        await asyncio.sleep(0.08)

@sio.event(namespace="/graphic")
async def connect_error(data):
    print(f"[Binodex] Ошибка подключения: {data}")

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
        if len(candles) > 120:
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

def analyze_strategy(candles):
    """
    Стратегия: Bollinger Bands (20, 2.0) + Fast RSI (7) + Rejection Wick (отбой тенью)
    """
    if len(candles) < 21:
        return {
            "rsi": 50.0,
            "ema": candles[-1]["close"] if candles else 0,
            "macd": 0.0,
            "bb_upper": 0,
            "bb_lower": 0,
            "signal": "WAIT",
            "confidence": 0,
            "reason": f"Накопление свечей ({len(candles)}/21 мин). Подождите для точного анализа."
        }

    closes = [c["close"] for c in candles]
    last_c = candles[-1]
    prev_c = candles[-2]
    price = last_c["close"]

    # 1. Быстрый RSI (период 7)
    gains, losses = [], []
    for i in range(len(closes) - 7, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / 7
    avg_loss = sum(losses) / 7
    rs = avg_gain / avg_loss if avg_loss != 0 else 100
    rsi = round(100 - (100 / (1 + rs)), 2)

    # 2. Bollinger Bands (период 20, отклонение 2.0)
    bb_slice = closes[-20:]
    sma20 = sum(bb_slice) / 20
    variance = sum((x - sma20) ** 2 for x in bb_slice) / 20
    std_dev = math.sqrt(variance)
    bb_upper = sma20 + 2.0 * std_dev
    bb_lower = sma20 - 2.0 * std_dev

    # 3. EMA (20) для отображения на графике
    k = 2 / 21
    ema = closes[0]
    for p in closes[1:]:
        ema = p * k + ema * (1 - k)

    # 4. Анализ теней свечи (Rejection) и импульса
    body = abs(last_c["close"] - last_c["open"])
    upper_wick = last_c["high"] - max(last_c["open"], last_c["close"])
    lower_wick = min(last_c["open"], last_c["close"]) - last_c["low"]
    bb_pos = (price - bb_lower) / (bb_upper - bb_lower) if (bb_upper - bb_lower) > 0 else 0.5

    signal = "NEUTRAL"
    confidence = 0
    reason = "Цена внутри канала Боллинджера без перегрева. Ждём касания границ."

    # Условия на ВВЕРХ (CALL): пробой/касание нижней границы BB + перепроданность RSI(7) + откуп снизу
    if (price <= bb_lower * 1.0001 or prev_c["low"] <= bb_lower) and rsi <= 28:
        if lower_wick >= body * 0.6 or price > last_c["open"]:
            signal = "BUY"
            confidence = min(94, int(84 + (28 - rsi) * 0.5))
            reason = f"Отбой от нижней границы Bollinger + RSI(7)={rsi} (перепроданность) + откуп тенью снизу."

    # Условия на ВНИЗ (PUT): пробой/касание верхней границы BB + перекупленность RSI(7) + сброс сверху
    elif (price >= bb_upper * 0.9999 or prev_c["high"] >= bb_upper) and rsi >= 72:
        if upper_wick >= body * 0.6 or price < last_c["open"]:
            signal = "SELL"
            confidence = min(94, int(84 + (rsi - 72) * 0.5))
            reason = f"Отбой от верхней границы Bollinger + RSI(7)={rsi} (перекупленность) + давление продавцов сверху."

    return {
        "rsi": rsi,
        "ema": round(ema, 5),
        "macd": round(price - sma20, 6),
        "bb_upper": round(bb_upper, 5),
        "bb_lower": round(bb_lower, 5),
        "bb_pos": round(bb_pos * 100, 1),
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
    """Возвращает лучшие активные сигналы по всем парам"""
    opportunities = []
    for sym, candles in candles_store.items():
        res = analyze_strategy(candles)
        if res["signal"] in ("BUY", "SELL"):
            opportunities.append({
                "symbol": sym,
                "price": last_prices.get(sym),
                "signal": res["signal"],
                "confidence": res["confidence"],
                "rsi": res["rsi"],
                "reason": res["reason"]
            })
    opportunities.sort(key=lambda x: x["confidence"], reverse=True)
    return {"signals": opportunities}

@app.get("/api/market")
async def get_market(symbol: str = "AUD/USD-OTC"):
    candles = candles_store.get(symbol, [])
    indicators = analyze_strategy(candles)
    return {
        "symbol": symbol,
        "price": last_prices.get(symbol),
        "candles": candles,
        "indicators": indicators
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
