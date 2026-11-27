import asyncio
from contextlib import asynccontextmanager
import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

candles_store = {}
last_prices = {}

SUBSCRIPTIONS = [
    {"symbol": "AUD/USD", "otc": True, "interval": "1m"},
    {"symbol": "EUR/USD", "otc": True, "interval": "1m"},
    {"symbol": "GBP/JPY", "otc": True, "interval": "1m"},
    {"symbol": "BTC", "otc": True, "interval": "1m"},
    {"symbol": "EUR/GBP", "otc": False, "interval": "1m"},
]

sio = socketio.AsyncClient(reconnection=True, reconnection_delay=3)

@sio.event(namespace="/graphic")
async def connect():
    print("[Binodex] Успешно подключено к /graphic")
    for sub in SUBSCRIPTIONS:
        payload = {
            "method": "SUBSCRIBE",
            "symbol": sub["symbol"],
            "interval": sub["interval"],
            "otc": sub["otc"]
        }
        await sio.emit("graphic", payload, namespace="/graphic")
        await asyncio.sleep(0.1)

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
        if len(candles) > 100:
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
                print(f"[Binodex] Повтор подключения через 5 сек: {e}")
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

def calc_indicators(closes):
    if len(closes) < 15:
        return {"rsi": 50.0, "ema": closes[-1] if closes else 0, "macd": 0.0, "signal": "WAIT"}

    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))

    avg_gain = sum(gains[-14:]) / 14
    avg_loss = sum(losses[-14:]) / 14
    rs = avg_gain / avg_loss if avg_loss != 0 else 100
    rsi = round(100 - (100 / (1 + rs)), 2)

    k = 2 / (20 + 1)
    ema = closes[0]
    for p in closes[1:]:
        ema = p * k + ema * (1 - k)

    def get_ema(data, period):
        mult = 2 / (period + 1)
        val = data[0]
        for x in data[1:]:
            val = x * mult + val * (1 - mult)
        return val

    macd_val = get_ema(closes, 12) - get_ema(closes, 26)

    last_close = closes[-1]
    if rsi < 32 and last_close > ema:
        sig = "BUY"
    elif rsi > 68 and last_close < ema:
        sig = "SELL"
    elif macd_val > 0 and last_close > ema:
        sig = "BUY"
    elif macd_val < 0 and last_close < ema:
        sig = "SELL"
    else:
        sig = "NEUTRAL"

    return {
        "rsi": rsi,
        "ema": round(ema, 5),
        "macd": round(macd_val, 6),
        "signal": sig
    }

@app.get("/")
async def root():
    return {"status": "online", "connected": sio.connected, "symbols": list(last_prices.keys())}

@app.get("/api/market")
async def get_market(symbol: str = "AUD/USD-OTC"):
    candles = candles_store.get(symbol, [])
    closes = [c["close"] for c in candles]
    indicators = calc_indicators(closes)
    return {
        "symbol": symbol,
        "price": last_prices.get(symbol),
        "candles": candles,
        "indicators": indicators
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
