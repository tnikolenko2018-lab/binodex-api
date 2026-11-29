import asyncio
import json
import math
import os
import secrets
import string
import threading
from contextlib import asynccontextmanager
import httpx
import socketio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "9211977436:AAENrubpMeFlLjR8gdeEyM5mrMb9B-mbMt0")
MINI_APP_URL = "https://tnikolenko2018-lab.github.io/aurelia-bot/?v=13"
ADMIN_IDS = {6165460388}

USERS_FILE = "activated_users.json"


def load_users() -> set:
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return set(int(x) for x in data) if isinstance(data, list) else set()
    except Exception:
        return set()


def save_users(users: set) -> None:
    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(list(users), f)
    except Exception:
        pass


unused_codes = set()
activated_users = load_users()

candles_store = {30: {}, 60: {}, 120: {}, 300: {}}
last_prices = {}

TF_TO_EXP = {
    30: 2,
    60: 3,
    120: 5,
    300: 15,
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
_bg_started = False
_bg_lock = threading.Lock()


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

    for tf_sec in (30, 60, 120, 300):
        update_tf_candle(tf_sec, symbol, price, ts_sec)


async def _socket_loop():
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


async def _ping_loop():
    while True:
        await asyncio.sleep(15)
        if sio.connected:
            try:
                await sio.emit("time_ping", namespace="/graphic")
            except Exception:
                pass


async def _background_runner():
    await asyncio.gather(_socket_loop(), _ping_loop())


def ensure_background_worker():
    global _bg_started
    with _bg_lock:
        if _bg_started:
            return
        _bg_started = True

        def _thread_target():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(_background_runner())

        t = threading.Thread(target=_thread_target, daemon=True)
        t.start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_background_worker()
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def generate_one_time_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{part1}-{part2}"


async def send_tg_message(chat_id: int, text: str, reply_markup: dict | None = None):
    if not BOT_TOKEN:
        return
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    async with httpx.AsyncClient(timeout=10) as client:
        await client.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload)


async def issue_new_code(chat_id: int):
    code = generate_one_time_code()
    unused_codes.add(code)
    await send_tg_message(
        chat_id,
        f"🔑 Одноразовый код (на 1 человека):\n<code>{code}</code>\n\nСвободных кодов: <b>{len(unused_codes)}</b>",
        {"inline_keyboard": [[{"text": "🔑 Выдать ещё код", "callback_data": "gen_code"}]]}
    )


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    ensure_background_worker()
    data = await request.json()

    cb = data.get("callback_query") or {}
    if cb:
        cb_id = cb.get("id")
        cb_data = cb.get("data") or ""
        user_id = (cb.get("from") or {}).get("id")
        chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id")

        if cb_id and BOT_TOKEN:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery",
                    json={"callback_query_id": cb_id}
                )

        if chat_id and user_id:
            if cb_data == "gen_code":
                if user_id in ADMIN_IDS:
                    await issue_new_code(chat_id)
                else:
                    await send_tg_message(chat_id, f"⛔ Кнопка только для админа. Ваш ID: <code>{user_id}</code>")
            elif cb_data == "enter_code":
                if user_id in activated_users or user_id in ADMIN_IDS:
                    await send_tg_message(
                        chat_id,
                        "✅ <b>Доступ уже открыт!</b>",
                        {"inline_keyboard": [[{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]]}
                    )
                else:
                    await send_tg_message(
                        chat_id,
                        "🔑 <b>Напиши одноразовый код в чат следующим сообщением</b> (например, <code>A9K4-72M1</code>):"
                    )
        return {"ok": True}

    msg = data.get("message") or {}
    user_id = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()

    if not chat_id or not user_id:
        return {"ok": True}

    if text.startswith("/newcode"):
        if user_id in ADMIN_IDS:
            await issue_new_code(chat_id)
        else:
            await send_tg_message(chat_id, f"⛔ Команда только для админа. Ваш ID: <code>{user_id}</code>")
        return {"ok": True}

    if text.startswith("/start"):
        if user_id in ADMIN_IDS:
            await send_tg_message(
                chat_id,
                "👑 <b>Панель администратора AURELIA AI</b>\nНажми <b>«🔑 Выдать код»</b> для генерации одноразового ключа на 1 человека:",
                {
                    "inline_keyboard": [
                        [{"text": "🔑 Выдать код", "callback_data": "gen_code"}],
                        [{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]
                    ]
                }
            )
        elif user_id in activated_users:
            await send_tg_message(
                chat_id,
                "👋 <b>Доступ к AURELIA AI подтверждён!</b>",
                {"inline_keyboard": [[{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]]}
            )
        else:
            await send_tg_message(
                chat_id,
                "👋 <b>Добро пожаловать в AURELIA AI!</b>\n\nДоступ только по одноразовому коду. Нажми <b>«🔑 Ввести код»</b> или отправь код сообщением:",
                {"inline_keyboard": [[{"text": "🔑 Ввести код", "callback_data": "enter_code"}]]}
            )
        return {"ok": True}

    if user_id not in activated_users and user_id not in ADMIN_IDS:
        code_candidate = text.upper()
        if code_candidate in unused_codes:
            unused_codes.remove(code_candidate)
            activated_users.add(user_id)
            save_users(activated_users)
            await send_tg_message(
                chat_id,
                "✅ <b>Код принят!</b> Доступ открыт для вашего аккаунта.",
                {"inline_keyboard": [[{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]]}
            )
        else:
            await send_tg_message(
                chat_id,
                "❌ <b>Неверный или уже использованный код.</b>\nЗапросите новый код у администратора и отправьте его сюда.",
                {"inline_keyboard": [[{"text": "🔑 Ввести код", "callback_data": "enter_code"}]]}
            )

    return {"ok": True}


@app.get("/api/check-access")
async def check_access(user_id: int = 0):
    ensure_background_worker()
    allowed = (user_id in activated_users) or (user_id in ADMIN_IDS)
    return {"allowed": allowed}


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


def calc_adx_series(highs, lows, closes, period=14):
    n = len(closes)
    if n < period + 2:
        return [20.0] * n
    tr_list, plus_dm_list, minus_dm_list = [], [], []
    for i in range(1, n):
        up_move = highs[i] - highs[i - 1]
        down_move = lows[i - 1] - lows[i]
        plus_dm = up_move if (up_move > down_move and up_move > 0) else 0.0
        minus_dm = down_move if (down_move > up_move and down_move > 0) else 0.0
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1])
        )
        tr_list.append(tr)
        plus_dm_list.append(plus_dm)
        minus_dm_list.append(minus_dm)

    dx_series = []
    for i in range(period - 1, len(tr_list)):
        tr_sum = sum(tr_list[i - period + 1:i + 1])
        if tr_sum <= 1e-12:
            dx_series.append(0.0)
            continue
        p_di = 100.0 * sum(plus_dm_list[i - period + 1:i + 1]) / tr_sum
        m_di = 100.0 * sum(minus_dm_list[i - period + 1:i + 1]) / tr_sum
        denom = p_di + m_di
        dx = 100.0 * abs(p_di - m_di) / denom if denom > 1e-12 else 0.0
        dx_series.append(dx)

    if not dx_series:
        return [20.0] * n
    adx_vals = calc_ema_series(dx_series, period)
    pad_len = n - len(adx_vals)
    return [adx_vals[0]] * pad_len + adx_vals


def get_tf_label(tf_sec: int) -> str:
    return {30: "30С", 60: "1М", 120: "2М", 300: "5М"}.get(tf_sec, "30С")


def analyze_smart_money(candles, tf_sec: int, tf_label: str):
    exp_min = TF_TO_EXP.get(tf_sec, 2)
    c_prev2, c_prev1, c_now = candles[-3], candles[-2], candles[-1]
    price = c_now["close"]

    lookback = candles[-16:-1]
    swing_high = max(c["high"] for c in lookback)
    swing_low = min(c["low"] for c in lookback)

    rng_now = max(c_now["high"] - c_now["low"], 1e-9)
    upper_wick = c_now["high"] - max(c_now["open"], c_now["close"])
    lower_wick = min(c_now["open"], c_now["close"]) - c_now["low"]

    sweep_high = (c_now["high"] > swing_high) and (c_now["close"] < swing_high) and (upper_wick / rng_now >= 0.42)
    sweep_low = (c_now["low"] < swing_low) and (c_now["close"] > swing_low) and (lower_wick / rng_now >= 0.42)

    bullish_fvg = c_prev2["high"] < c_now["low"]
    bearish_fvg = c_prev2["low"] > c_now["high"]

    bull_ob_hit = False
    bear_ob_hit = False
    for i in range(len(candles) - 12, len(candles) - 2):
        ob_c = candles[i]
        imp_c = candles[i + 1]
        imp_body = abs(imp_c["close"] - imp_c["open"])
        ob_body = max(abs(ob_c["close"] - ob_c["open"]), 1e-9)
        if (ob_c["close"] < ob_c["open"]) and (imp_c["close"] > imp_c["open"]) and (imp_body > ob_body * 1.5):
            if ob_c["low"] <= price <= ob_c["high"] and c_now["close"] > c_now["open"]:
                bull_ob_hit = True
        if (ob_c["close"] > ob_c["open"]) and (imp_c["close"] < imp_c["open"]) and (imp_body > ob_body * 1.5):
            if ob_c["low"] <= price <= ob_c["high"] and c_now["close"] < c_now["open"]:
                bear_ob_hit = True

    smc_zone = "FVG + OB" if (bullish_fvg or bearish_fvg) and (bull_ob_hit or bear_ob_hit) else (
        "SWEEP" if (sweep_high or sweep_low) else (
            "ORDER BLOCK" if (bull_ob_hit or bear_ob_hit) else (
                "FVG GAP" if (bullish_fvg or bearish_fvg) else "ДИАПАЗОН"
            )
        )
    )

    signal = "NEUTRAL"
    confidence = 0
    reason = f"SMC ТФ {tf_label}: ждём снятия ликвидности (Sweep) или реакции от Order Block / FVG."

    if sweep_low or (bull_ob_hit and bullish_fvg) or (bull_ob_hit and c_now["close"] > c_prev1["high"]):
        signal = "BUY"
        confidence = 93 if (sweep_low and bull_ob_hit) else 90
        pattern = "Liquidity Sweep снизу + откуп" if sweep_low else "тест бычьего Order Block / FVG"
        reason = f"SMC ТФ {tf_label} → Вход {exp_min} мин ВВЕРХ (CALL): зафиксирован {pattern}."

    elif sweep_high or (bear_ob_hit and bearish_fvg) or (bear_ob_hit and c_now["close"] < c_prev1["low"]):
        signal = "SELL"
        confidence = 93 if (sweep_high and bear_ob_hit) else 90
        pattern = "Liquidity Sweep сверху + сброс" if sweep_high else "тест медвежьего Order Block / FVG"
        reason = f"SMC ТФ {tf_label} → Вход {exp_min} мин ВНИЗ (PUT): зафиксирован {pattern}."

    return {
        "trend": "UP" if signal == "BUY" else ("DOWN" if signal == "SELL" else "FLAT"),
        "metric": 0.0,
        "adx": 0.0,
        "rsi": 50.0,
        "stoch": 50.0,
        "smc_zone": smc_zone,
        "smc_sweep": "ДА" if (sweep_high or sweep_low) else "НЕТ",
        "tf_sec": tf_sec,
        "exp": exp_min,
        "signal": signal,
        "confidence": confidence,
        "reason": reason
    }


def analyze_strategy(candles, tf_sec: int, strategy: str):
    exp_min = TF_TO_EXP.get(tf_sec, 2)
    tf_label = get_tf_label(tf_sec)

    if len(candles) < 26:
        return {
            "trend": "WAIT",
            "metric": 0.0,
            "adx": 0.0,
            "rsi": 50.0,
            "stoch": 50.0,
            "smc_zone": "СБОР",
            "smc_sweep": "—",
            "tf_sec": tf_sec,
            "exp": exp_min,
            "signal": "WAIT",
            "confidence": 0,
            "reason": f"ТФ {tf_label}: накопление свечей ({len(candles)}/26) для точного расчёта."
        }

    if strategy == "smc":
        return analyze_smart_money(candles, tf_sec, tf_label)

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    last_c = candles[-1]
    prev_c = candles[-2]
    price = last_c["close"]

    ema9_list = calc_ema_series(closes, 9)
    ema21_list = calc_ema_series(closes, 21)
    ema9_now, ema21_now = ema9_list[-1], ema21_list[-1]

    ema12_list = calc_ema_series(closes, 12)
    ema26_list = calc_ema_series(closes, 26)
    macd_series = [ema12_list[i] - ema26_list[i] for i in range(len(closes))]
    macd_now = macd_series[-1]
    macd_prev = macd_series[-2]

    adx_series = calc_adx_series(highs, lows, closes, 14)
    adx_now = round(adx_series[-1], 1)
    adx_prev = adx_series[-2]
    adx_rising = (adx_now >= 22.0) and (adx_series[-1] >= adx_prev)

    gains, losses = [], []
    for i in range(len(closes) - 7, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / 7
    avg_loss = sum(losses) / 7
    rs = avg_gain / avg_loss if avg_loss != 0 else 100
    rsi = round(100 - (100 / (1 + rs)), 1)

    low5_now = min(lows[-5:])
    high5_now = max(highs[-5:])
    stoch = round(((price - low5_now) / (high5_now - low5_now) * 100) if (high5_now - low5_now) > 0 else 50.0, 1)

    prev_close = closes[-2]
    low5_prev = min(lows[-6:-1])
    high5_prev = max(highs[-6:-1])
    stoch_prev = ((prev_close - low5_prev) / (high5_prev - low5_prev) * 100) if (high5_prev - low5_prev) > 0 else 50.0

    trend_label = "UP" if ema9_now > ema21_now else ("DOWN" if ema9_now < ema21_now else "FLAT")
    signal = "NEUTRAL"
    confidence = 0
    reason = ""

    if strategy == "extremes":
        macd_high_zone = (macd_now > 0) and (macd_now >= max(macd_series[-10:]) * 0.75)
        macd_low_zone = (macd_now < 0) and (macd_now <= min(macd_series[-10:]) * 0.75)

        if (rsi >= 68) and (stoch >= 75) and macd_high_zone:
            signal = "SELL"
            confidence = min(95, int(88 + (rsi - 68) * 0.35))
            reason = f"ВЕРХИ ТФ {tf_label} → Вход {exp_min} мин ВНИЗ (PUT): RSI({rsi}), Stoch({stoch}%) и MACD сошлись вверху."
        elif (rsi <= 32) and (stoch <= 25) and macd_low_zone:
            signal = "BUY"
            confidence = min(95, int(88 + (32 - rsi) * 0.35))
            reason = f"НИЗЫ ТФ {tf_label} → Вход {exp_min} мин ВВЕРХ (CALL): RSI({rsi}), Stoch({stoch}%) и MACD сошлись внизу."
        else:
            reason = f"ТФ {tf_label}: ждём схождения RSI ({rsi}), Stoch ({stoch}%) и MACD на верхах или низах."
    else:
        macd_up_ok = (macd_now > 0) and (macd_now >= macd_prev)
        macd_down_ok = (macd_now < 0) and (macd_now <= macd_prev)

        stoch_up_ok = (stoch > stoch_prev) and (stoch >= 40)
        stoch_down_ok = (stoch < stoch_prev) and (stoch <= 60)

        bb_w_now = calc_bb_width(closes[-20:])
        bb_w_prev = calc_bb_width(closes[-22:-2])
        bb_expanding = bb_w_now > bb_w_prev * 1.04

        body_now = abs(last_c["close"] - last_c["open"])
        rng_now = max(last_c["high"] - last_c["low"], 1e-9)
        clean_candle = (body_now / rng_now) >= 0.45

        if (ema9_now > ema21_now) and adx_rising and macd_up_ok and stoch_up_ok and bb_expanding and clean_candle and (price > prev_c["high"]):
            signal = "BUY"
            exp_pct = round(((bb_w_now / bb_w_prev) - 1) * 100, 1) if bb_w_prev > 0 else 5.0
            confidence = min(96, int(89 + min(exp_pct, 7)))
            reason = f"ТРЕНД ТФ {tf_label} → Вход {exp_min} мин ВВЕРХ: ADX({adx_now}) растёт, Stoch вверх, MACD>0, BB расширен (+{exp_pct}%)."
        elif (ema9_now < ema21_now) and adx_rising and macd_down_ok and stoch_down_ok and bb_expanding and clean_candle and (price < prev_c["low"]):
            signal = "SELL"
            exp_pct = round(((bb_w_now / bb_w_prev) - 1) * 100, 1) if bb_w_prev > 0 else 5.0
            confidence = min(96, int(89 + min(exp_pct, 7)))
            reason = f"ТРЕНД ТФ {tf_label} → Вход {exp_min} мин ВНИЗ: ADX({adx_now}) растёт, Stoch вниз, MACD<0, BB расширен (+{exp_pct}%)."
        else:
            reason = f"ТФ {tf_label}: фильтр от ложного пробоя (ADX {adx_now}, Stoch {stoch}%, MACD, BB) ждёт чистого импульса."

    return {
        "trend": trend_label,
        "metric": round(macd_now * 100000, 2),
        "adx": adx_now,
        "rsi": rsi,
        "stoch": stoch,
        "smc_zone": "—",
        "smc_sweep": "—",
        "tf_sec": tf_sec,
        "exp": exp_min,
        "signal": signal,
        "confidence": confidence,
        "reason": reason
    }


@app.get("/")
async def root():
    ensure_background_worker()
    return {
        "status": "online",
        "connected": sio.connected,
        "symbols": list(last_prices.keys()),
        "candles_30s": {k: len(v) for k, v in candles_store[30].items()}
    }


@app.get("/api/scan")
async def scan_best(tf: int = 30, strategy: str = "trend"):
    ensure_background_worker()
    tf_sec = tf if tf in (30, 60, 120, 300) else 30
    opportunities = []
    for sym, candles in candles_store[tf_sec].items():
        res = analyze_strategy(candles, tf_sec, strategy)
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
    ensure_background_worker()
    tf_sec = tf if tf in (30, 60, 120, 300) else 30
    candles = candles_store[tf_sec].get(symbol, [])
    indicators = analyze_strategy(candles, tf_sec, strategy)
    return {
        "symbol": symbol,
        "tf": tf_sec,
        "exp": indicators["exp"],
        "price": last_prices.get(symbol),
        "candles": candles,
        "indicators": indicators
    }


if __name__ == "__main__":
    ensure_background_worker()
    uvicorn.run(app, host="0.0.0.0", port=8000)
