import asyncio
import hashlib
import hmac
import json
import math
import os
import secrets
import string
import threading
import time
import urllib.parse
from contextlib import asynccontextmanager
import httpx
import socketio
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
MINI_APP_URL = "https://tnikolenko2018-lab.github.io/aurelia-bot/?v=15"
ADMIN_IDS = {6165460388, 6186314012}

UPSTASH_REDIS_REST_URL = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().strip('"').rstrip("/")
UPSTASH_REDIS_REST_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip().strip('"')

REDIS_USERS_KEY = "aurelia:activated_users"
REDIS_CODES_KEY = "aurelia:unused_codes"
REDIS_SEEN_USERS_KEY = "aurelia:seen_users"
REDIS_USER_META_KEY = "aurelia:user_meta"
USERS_FILE = "activated_users.json"


def _redis_enabled() -> bool:
    return bool(UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN)


def redis_cmd(*args):
    if not _redis_enabled():
        return None
    try:
        with httpx.Client(timeout=8) as client:
            resp = client.post(
                UPSTASH_REDIS_REST_URL,
                headers={"Authorization": f"Bearer {UPSTASH_REDIS_REST_TOKEN}"},
                json=list(args),
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            if data.get("error"):
                return None
            return data.get("result")
    except Exception:
        return None


def record_user_activity(user: dict, source: str, allowed: bool | None = None) -> None:
    if not isinstance(user, dict) or "id" not in user:
        return
    uid = int(user["id"])
    meta = {
        "id": uid,
        "username": user.get("username") or "",
        "first_name": user.get("first_name") or "",
        "last_name": user.get("last_name") or "",
        "source": source,
        "allowed": allowed,
        "last_seen": int(time.time()),
    }
    print(
        f"[ACTIVITY] src={source} id={uid} user=@{meta['username']} allowed={allowed}",
        flush=True,
    )
    if _redis_enabled():
        redis_cmd("SADD", REDIS_SEEN_USERS_KEY, str(uid))
        redis_cmd("HSET", REDIS_USER_META_KEY, str(uid), json.dumps(meta, ensure_ascii=False))


def _load_local_users() -> set[int]:
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {int(x) for x in data} if isinstance(data, list) else set()
    except Exception:
        return set()


def _save_local_users(users: set[int]) -> None:
    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(list(users), f)
    except Exception:
        pass


def load_activated_users() -> set[int]:
    local_users = _load_local_users()
    if _redis_enabled():
        res = redis_cmd("SMEMBERS", REDIS_USERS_KEY)
        if isinstance(res, list):
            users = set()
            for item in res:
                try:
                    users.add(int(item))
                except Exception:
                    pass
            if not users and local_users:
                for uid in local_users:
                    redis_cmd("SADD", REDIS_USERS_KEY, str(uid))
                return local_users
            return users
    return local_users


def add_activated_user(user_id: int) -> None:
    uid = int(user_id)
    activated_users.add(uid)
    _save_local_users(activated_users)
    if _redis_enabled():
        redis_cmd("SADD", REDIS_USERS_KEY, str(uid))


def is_user_activated(user_id: int) -> bool:
    uid = int(user_id)
    if uid in ADMIN_IDS or uid in activated_users:
        return True
    if _redis_enabled():
        res = redis_cmd("SISMEMBER", REDIS_USERS_KEY, str(uid))
        if res == 1 or res is True:
            activated_users.add(uid)
            _save_local_users(activated_users)
            return True
    return False


def load_unused_codes() -> set[str]:
    if _redis_enabled():
        res = redis_cmd("SMEMBERS", REDIS_CODES_KEY)
        if isinstance(res, list):
            return {str(c).strip().upper() for c in res if str(c).strip()}
    return set()


def add_unused_code(code: str) -> None:
    clean_code = code.strip().upper()
    unused_codes.add(clean_code)
    if _redis_enabled():
        redis_cmd("SADD", REDIS_CODES_KEY, clean_code)


def consume_unused_code(code: str) -> bool:
    clean_code = code.strip().upper()
    if _redis_enabled():
        removed = redis_cmd("SREM", REDIS_CODES_KEY, clean_code)
        unused_codes.discard(clean_code)
        return removed == 1 or removed is True
    if clean_code in unused_codes:
        unused_codes.remove(clean_code)
        return True
    return False


def get_unused_codes_count() -> int:
    if _redis_enabled():
        res = redis_cmd("SCARD", REDIS_CODES_KEY)
        if isinstance(res, int):
            return res
    return len(unused_codes)


def verify_telegram_init_data(init_data: str) -> dict | None:
    if not init_data or not BOT_TOKEN:
        return None
    parsed = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        return None

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        return None

    user_raw = parsed.get("user")
    if not user_raw:
        return None
    try:
        user = json.loads(user_raw)
        return user if isinstance(user, dict) and "id" in user else None
    except Exception:
        return None


def require_activated_user(x_telegram_init_data: str | None = Header(default=None)) -> int:
    user = verify_telegram_init_data(x_telegram_init_data or "")
    if not user:
        print("[AUTH] rejected: missing or invalid initData", flush=True)
        raise HTTPException(status_code=401, detail="Unauthorized")
    user_id = int(user["id"])
    allowed = is_user_activated(user_id)
    record_user_activity(user, source="api", allowed=allowed)
    if not allowed:
        raise HTTPException(status_code=403, detail="Access denied")
    return user_id


unused_codes = load_unused_codes()
activated_users = load_activated_users()

candles_store = {30: {}, 60: {}, 120: {}, 300: {}}
last_prices = {}
last_tick_monotonic = time.monotonic()
last_reconnect_monotonic = 0.0

TF_TO_EXP = {
    30: 2,
    60: 3,
    120: 5,
    300: 15,
}

SUBSCRIPTIONS = [
    {"symbol": "EUR/CAD", "otc": False, "interval": "1m"},
    {"symbol": "GBP/CAD", "otc": False, "interval": "1m"},
    {"symbol": "NZD/USD", "otc": False, "interval": "1m"},
    {"symbol": "EUR/GBP", "otc": False, "interval": "1m"},
    {"symbol": "EUR/CHF", "otc": False, "interval": "1m"},
    {"symbol": "AUD/CAD", "otc": False, "interval": "1m"},
    {"symbol": "AUD/USD", "otc": False, "interval": "1m"},
    {"symbol": "GBP/JPY", "otc": False, "interval": "1m"},
    {"symbol": "CAD/JPY", "otc": False, "interval": "1m"},
    {"symbol": "EUR/JPY", "otc": False, "interval": "1m"},
    {"symbol": "GBP/AUD", "otc": False, "interval": "1m"},
    {"symbol": "EUR/AUD", "otc": False, "interval": "1m"},
    {"symbol": "GBP/CHF", "otc": False, "interval": "1m"},
    {"symbol": "CHF/JPY", "otc": False, "interval": "1m"},
    {"symbol": "USD/CHF", "otc": False, "interval": "1m"},
    {"symbol": "EUR/USD", "otc": False, "interval": "1m"},
    {"symbol": "USD/CHF", "otc": True, "interval": "1m"},
    {"symbol": "NZD/USD", "otc": True, "interval": "1m"},
    {"symbol": "EUR/USD", "otc": True, "interval": "1m"},
    {"symbol": "USD/CAD", "otc": True, "interval": "1m"},
    {"symbol": "USD/JPY", "otc": True, "interval": "1m"},
    {"symbol": "GBP/USD", "otc": True, "interval": "1m"},
    {"symbol": "AUD/USD", "otc": True, "interval": "1m"},
    {"symbol": "AUD/JPY", "otc": True, "interval": "1m"},
    {"symbol": "GBP/CAD", "otc": True, "interval": "1m"},
    {"symbol": "CHF/JPY", "otc": True, "interval": "1m"},
    {"symbol": "EUR/CHF", "otc": True, "interval": "1m"},
    {"symbol": "AUD/CHF", "otc": True, "interval": "1m"},
    {"symbol": "GBP/JPY", "otc": True, "interval": "1m"},
    {"symbol": "BTC", "otc": True, "interval": "1m"},
    {"symbol": "ETH", "otc": True, "interval": "1m"},
]

sio: socketio.AsyncClient | None = None
_bg_started = False
_bg_lock = threading.Lock()


def _is_socket_connected() -> bool:
    return sio is not None and bool(sio.connected)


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
            "close": price,
        })
        if len(candles) > 150:
            candles.pop(0)
    else:
        c = candles[-1]
        c["high"] = max(c["high"], price)
        c["low"] = min(c["low"], price)
        c["close"] = price


def _build_socket_client() -> socketio.AsyncClient:
    client = socketio.AsyncClient(
        reconnection=False,
        logger=False,
        engineio_logger=False,
    )

    @client.event(namespace="/graphic")
    async def connect():
        global last_tick_monotonic
        last_tick_monotonic = time.monotonic()
        print("[SOCKET] Connected to /graphic, subscribing...", flush=True)
        for sub in SUBSCRIPTIONS:
            payload = {
                "method": "SUBSCRIBE",
                "symbol": sub["symbol"],
                "interval": sub["interval"],
                "otc": sub["otc"],
            }
            try:
                await client.emit("graphic", payload, namespace="/graphic")
            except Exception as e:
                print(f"[SOCKET] Subscribe error ({sub['symbol']}): {e}", flush=True)
            await asyncio.sleep(0.08)

    @client.event(namespace="/graphic")
    async def disconnect():
        print("[SOCKET] Disconnected from /graphic", flush=True)

    @client.on("graphic", namespace="/graphic")
    async def on_graphic(data):
        global last_tick_monotonic
        if not isinstance(data, dict) or "price" not in data:
            return

        last_tick_monotonic = time.monotonic()
        symbol = data["symbol"]
        price = float(data["price"])
        ts_sec = int(data["timestamp"] / 1000)
        last_prices[symbol] = price

        for tf_sec in (30, 60, 120, 300):
            update_tf_candle(tf_sec, symbol, price, ts_sec)

    return client


async def _reset_and_connect_socket():
    global sio, last_reconnect_monotonic
    now = time.monotonic()
    if now - last_reconnect_monotonic < 20:
        return
    last_reconnect_monotonic = now

    old_client = sio
    sio = None
    if old_client is not None:
        try:
            await old_client.disconnect()
        except Exception:
            pass
        await asyncio.sleep(1.5)

    new_client = _build_socket_client()
    try:
        await new_client.connect(
            "https://api-coins.binodex.app",
            socketio_path="market",
            transports=["websocket"],
            namespaces=["/graphic"],
            headers={"Origin": "https://binodex.app", "User-Agent": "Mozilla/5.0"},
        )
        sio = new_client
        last_tick_monotonic = time.monotonic()
        print("[SOCKET] Fresh connection established", flush=True)
    except Exception as e:
        sio = None
        print(f"[SOCKET] Connect error: {e}", flush=True)
        try:
            await new_client.disconnect()
        except Exception:
            pass


async def _socket_loop():
    while True:
        tick_age = time.monotonic() - last_tick_monotonic
        if _is_socket_connected() and tick_age > 45:
            print(f"[WATCHDOG] No ticks for {tick_age:.1f}s (>45s), forcing fresh socket reconnect...", flush=True)
            await _reset_and_connect_socket()
        elif not _is_socket_connected():
            await _reset_and_connect_socket()

        await asyncio.sleep(5)


async def _ping_loop():
    while True:
        await asyncio.sleep(15)
        client = sio
        if client is not None and client.connected:
            try:
                await client.emit("time_ping", namespace="/graphic")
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
    add_unused_code(code)
    free_count = get_unused_codes_count()
    await send_tg_message(
        chat_id,
        f"🔑 Одноразовый код (на 1 человека):\n<code>{code}</code>\n\nСвободных кодов: <b>{free_count}</b>",
        {"inline_keyboard": [[{"text": "🔑 Выдать ещё код", "callback_data": "gen_code"}]]},
    )


async def send_seen_users_report(chat_id: int):
    raw_meta = redis_cmd("HGETALL", REDIS_USER_META_KEY) if _redis_enabled() else None
    entries = []
    if isinstance(raw_meta, list):
        for i in range(0, len(raw_meta) - 1, 2):
            try:
                meta = json.loads(raw_meta[i + 1])
                entries.append(meta)
            except Exception:
                pass
    entries.sort(key=lambda x: x.get("last_seen", 0), reverse=True)
    if not entries:
        await send_tg_message(chat_id, "Список активности пока пуст.")
        return
    lines = [f"👥 <b>Активные аккаунты ({len(entries)}):</b>"]
    for m in entries[:30]:
        uname = f"@{m['username']}" if m.get("username") else "без ника"
        flag = "✅" if m.get("allowed") else "⛔"
        lines.append(f"{flag} <code>{m.get('id')}</code> • {uname} • {m.get('source')}")
    await send_tg_message(chat_id, "\n".join(lines))


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    ensure_background_worker()
    data = await request.json()

    cb = data.get("callback_query") or {}
    if cb:
        cb_id = cb.get("id")
        cb_data = cb.get("data") or ""
        user_obj = cb.get("from") or {}
        user_id = user_obj.get("id")
        chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id")

        if cb_id and BOT_TOKEN:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery",
                    json={"callback_query_id": cb_id},
                )

        if chat_id and user_id:
            record_user_activity(user_obj, source=f"cb:{cb_data}", allowed=is_user_activated(user_id))
            if cb_data == "gen_code":
                if user_id in ADMIN_IDS:
                    await issue_new_code(chat_id)
                else:
                    await send_tg_message(chat_id, f"⛔ Кнопка только для админа. Ваш ID: <code>{user_id}</code>")
            elif cb_data == "enter_code":
                if is_user_activated(user_id):
                    await send_tg_message(
                        chat_id,
                        "✅ <b>Доступ уже открыт!</b>",
                        {"inline_keyboard": [[{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]]},
                    )
                else:
                    await send_tg_message(
                        chat_id,
                        "🔑 <b>Напиши одноразовый код в чат следующим сообщением</b> (например, <code>A9K4-72M1</code>):",
                    )
        return {"ok": True}

    msg = data.get("message") or {}
    user_obj = msg.get("from") or {}
    user_id = user_obj.get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()

    if not chat_id or not user_id:
        return {"ok": True}

    record_user_activity(user_obj, source="msg", allowed=is_user_activated(user_id))

    if text.startswith("/who"):
        if user_id in ADMIN_IDS:
            await send_seen_users_report(chat_id)
        else:
            await send_tg_message(chat_id, f"⛔ Команда только для админа. Ваш ID: <code>{user_id}</code>")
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
                        [{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}],
                    ]
                },
            )
        elif is_user_activated(user_id):
            await send_tg_message(
                chat_id,
                "👋 <b>Доступ к AURELIA AI подтверждён!</b>",
                {"inline_keyboard": [[{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]]},
            )
        else:
            await send_tg_message(
                chat_id,
                "👋 <b>Добро пожаловать в AURELIA AI!</b>\n\nДоступ только по одноразовому коду. Нажми <b>«🔑 Ввести код»</b> или отправь код сообщением:",
                {"inline_keyboard": [[{"text": "🔑 Ввести код", "callback_data": "enter_code"}]]},
            )
        return {"ok": True}

    if not is_user_activated(user_id):
        code_candidate = text.upper()
        if consume_unused_code(code_candidate):
            add_activated_user(user_id)
            record_user_activity(user_obj, source="activated", allowed=True)
            await send_tg_message(
                chat_id,
                "✅ <b>Код принят!</b> Доступ открыт для вашего аккаунта.",
                {"inline_keyboard": [[{"text": "⚡ Открыть AURELIA AI", "web_app": {"url": MINI_APP_URL}}]]},
            )
        else:
            await send_tg_message(
                chat_id,
                "❌ <b>Неверный или уже использованный код.</b>\nЗапросите новый код у администратора и отправьте его сюда.",
                {"inline_keyboard": [[{"text": "🔑 Ввести код", "callback_data": "enter_code"}]]},
            )

    return {"ok": True}


@app.get("/api/check-access")
async def check_access(x_telegram_init_data: str | None = Header(default=None)):
    ensure_background_worker()
    user = verify_telegram_init_data(x_telegram_init_data or "")
    if not user:
        print("[CHECK] rejected: missing or invalid initData", flush=True)
        return {"allowed": False}
    uid = int(user["id"])
    allowed = is_user_activated(uid)
    record_user_activity(user, source="check-access", allowed=allowed)
    return {"allowed": allowed}


def calc_ema_series(values, period: int):
    if not values:
        return []
    k = 2.0 / (period + 1)
    series = [float(values[0])]
    for v in values[1:]:
        series.append(float(v) * k + series[-1] * (1.0 - k))
    return series


def calc_rsi_at(closes, end_idx: int, period: int = 7) -> float:
    if end_idx < period:
        return 50.0
    gains, losses = [], []
    for i in range(end_idx - period + 1, end_idx + 1):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 1)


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
            abs(lows[i] - closes[i - 1]),
        )
        tr_list.append(tr)
        plus_dm_list.append(plus_dm)
        minus_dm_list.append(minus_dm)

    dx_series = []
    for i in range(period - 1, len(tr_list)):
        tr_sum = sum(tr_list[i - period + 1 : i + 1])
        if tr_sum <= 1e-12:
            dx_series.append(0.0)
            continue
        p_di = 100.0 * sum(plus_dm_list[i - period + 1 : i + 1]) / tr_sum
        m_di = 100.0 * sum(minus_dm_list[i - period + 1 : i + 1]) / tr_sum
        denom = p_di + m_di
        dx = 100.0 * abs(p_di - m_di) / denom if denom > 1e-12 else 0.0
        dx_series.append(dx)

    if not dx_series:
        return [20.0] * n
    adx_vals = calc_ema_series(dx_series, period)
    pad_len = n - len(adx_vals)
    return [adx_vals[0]] * pad_len + adx_vals


def get_tf_label(tf_sec: int) -> str:
    return {30: "30С", 60: "1М", 120: "2М", 300: "5М"}.get(tf_sec, "1М")


def analyze_extremes(candles, tf_sec: int, tf_label: str):
    exp_min = TF_TO_EXP.get(tf_sec, 3)
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]

    closed_c = candles[-2]
    prev_closed_c = candles[-3]

    ema21_closed = calc_ema_series(closes[:-1], 21)[-1]
    adx_now = round(calc_adx_series(highs[:-1], lows[:-1], closes[:-1], 14)[-1], 1)

    rsi_closed = calc_rsi_at(closes, len(closes) - 2, 7)
    rsi_prev = calc_rsi_at(closes, len(closes) - 3, 7)

    low5_closed = min(lows[-6:-1])
    high5_closed = max(highs[-6:-1])
    stoch = round(
        ((closed_c["close"] - low5_closed) / (high5_closed - low5_closed) * 100)
        if (high5_closed - low5_closed) > 0
        else 50.0,
        1,
    )

    rng = max(closed_c["high"] - closed_c["low"], 1e-9)
    body = abs(closed_c["close"] - closed_c["open"])
    upper_wick = closed_c["high"] - max(closed_c["open"], closed_c["close"])
    lower_wick = min(closed_c["open"], closed_c["close"]) - closed_c["low"]

    prev_body = abs(prev_closed_c["close"] - prev_closed_c["open"])

    bull_pinbar = (lower_wick / rng >= 0.45) and (lower_wick > body * 1.2) and (closed_c["close"] >= closed_c["open"])
    bull_engulf = (
        (prev_closed_c["close"] < prev_closed_c["open"])
        and (closed_c["close"] > closed_c["open"])
        and (body >= prev_body * 0.95)
        and (closed_c["close"] >= prev_closed_c["open"])
    )

    bear_pinbar = (upper_wick / rng >= 0.45) and (upper_wick > body * 1.2) and (closed_c["close"] <= closed_c["open"])
    bear_engulf = (
        (prev_closed_c["close"] > prev_closed_c["open"])
        and (closed_c["close"] < closed_c["open"])
        and (body >= prev_body * 0.95)
        and (closed_c["close"] <= prev_closed_c["open"])
    )

    rsi_exit_up = (rsi_prev <= 28.0) and (rsi_closed > 30.0) and (rsi_closed > rsi_prev)
    rsi_exit_down = (rsi_prev >= 72.0) and (rsi_closed < 70.0) and (rsi_closed < rsi_prev)

    trend_label = "UP" if closed_c["close"] > ema21_closed else ("DOWN" if closed_c["close"] < ema21_closed else "FLAT")
    signal = "NEUTRAL"
    confidence = 0
    pattern_name = "НЕТ"
    reason = f"ВЕРХИ/НИЗЫ {tf_label} (по закрытию): ждём выход RSI ({rsi_prev}→{rsi_closed}) из зоны + пин-бар/поглощение."

    if rsi_exit_up and (bull_pinbar or bull_engulf):
        signal = "BUY"
        pattern_name = "ПИН-БАР" if bull_pinbar else "ПОГЛОЩЕНИЕ"
        confidence = min(96, int(88 + min(rsi_closed - rsi_prev, 6) + (2 if (bull_pinbar and bull_engulf) else 0)))
        reason = (
            f"ВЕРХИ/НИЗЫ {tf_label} (по закрытию) → CALL {exp_min} мин ВВЕРХ: "
            f"RSI вышел ({rsi_prev}→{rsi_closed}), подтверждён паттерн {pattern_name}."
        )
    elif rsi_exit_down and (bear_pinbar or bear_engulf):
        signal = "SELL"
        pattern_name = "ПИН-БАР" if bear_pinbar else "ПОГЛОЩЕНИЕ"
        confidence = min(96, int(88 + min(rsi_prev - rsi_closed, 6) + (2 if (bear_pinbar and bear_engulf) else 0)))
        reason = (
            f"ВЕРХИ/НИЗЫ {tf_label} (по закрытию) → PUT {exp_min} мин ВНИЗ: "
            f"RSI вышел ({rsi_prev}→{rsi_closed}), подтверждён паттерн {pattern_name}."
        )

    return {
        "trend": trend_label,
        "metric": rsi_closed,
        "adx": adx_now,
        "rsi": rsi_closed,
        "stoch": stoch,
        "smc_zone": f"RSI ВЫХОД + {pattern_name}",
        "smc_sweep": "ДА" if (bull_pinbar or bear_pinbar or bull_engulf or bear_engulf) else "НЕТ",
        "tf_sec": tf_sec,
        "exp": exp_min,
        "signal": signal,
        "confidence": confidence,
        "reason": reason,
    }


def analyze_scalp_ema(candles, tf_sec: int, tf_label: str):
    exp_min = 3 if tf_sec in (30, 60) else 5
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    last_c = candles[-1]
    prev_c = candles[-2]
    price = last_c["close"]

    ema9_series = calc_ema_series(closes, 9)
    ema21_series = calc_ema_series(closes, 21)

    ema9_now = ema9_series[-1]
    ema9_prev = ema9_series[-2] if len(ema9_series) > 1 else ema9_now
    ema21_now = ema21_series[-1]
    ema21_prev = ema21_series[-2] if len(ema21_series) > 1 else ema21_now

    adx_now = round(calc_adx_series(highs, lows, closes, 14)[-1], 1)
    rsi = calc_rsi_at(closes, len(closes) - 1, 7)

    low5_now = min(lows[-5:])
    high5_now = max(highs[-5:])
    stoch = round(((price - low5_now) / (high5_now - low5_now) * 100) if (high5_now - low5_now) > 0 else 50.0, 1)

    tol = max(price * 0.0012, 1e-6)
    touch_ema9 = (last_c["low"] <= ema9_now + tol and last_c["high"] >= ema9_now - tol) or (
        prev_c["low"] <= ema9_prev + tol and prev_c["high"] >= ema9_prev - tol
    )
    touch_ema21 = (last_c["low"] <= ema21_now + tol and last_c["high"] >= ema21_now - tol) or (
        prev_c["low"] <= ema21_prev + tol and prev_c["high"] >= ema21_prev - tol
    )
    pullback_to_ema = touch_ema9 or touch_ema21

    ema9_up = ema9_now > ema9_prev
    ema21_up = ema21_now > ema21_prev
    ema9_down = ema9_now < ema9_prev
    ema21_down = ema21_now < ema21_prev

    bull_candle = last_c["close"] > last_c["open"]
    bear_candle = last_c["close"] < last_c["open"]

    trend_label = (
        "UP"
        if (ema9_now > ema21_now and ema9_up and ema21_up)
        else ("DOWN" if (ema9_now < ema21_now and ema9_down and ema21_down) else "FLAT")
    )
    signal = "NEUTRAL"
    confidence = 0
    reason = f"EMA 9 / EMA 21 ({tf_label}): ждём возврат к EMA9/EMA21, направление обеих линий и свечу подтверждения."

    if (ema9_now > ema21_now) and ema9_up and ema21_up and pullback_to_ema and bull_candle:
        signal = "SELL"
        zone_txt = "EMA9/EMA21" if (touch_ema9 and touch_ema21) else ("EMA9" if touch_ema9 else "EMA21")
        confidence = min(
            95,
            int(86 + (4 if touch_ema9 and touch_ema21 else 2) + min(abs(price - ema9_now) / max(price, 1e-9) * 1000, 5)),
        )
        reason = f"EMA 9 / EMA 21 ({tf_label}) → PUT {exp_min} мин ВНИЗ (разворот): EMA9 > EMA21, обе вверх, откат к {zone_txt} + бычья свеча."
    elif (ema9_now < ema21_now) and ema9_down and ema21_down and pullback_to_ema and bear_candle:
        signal = "BUY"
        zone_txt = "EMA9/EMA21" if (touch_ema9 and touch_ema21) else ("EMA9" if touch_ema9 else "EMA21")
        confidence = min(
            95,
            int(86 + (4 if touch_ema9 and touch_ema21 else 2) + min(abs(price - ema9_now) / max(price, 1e-9) * 1000, 5)),
        )
        reason = f"EMA 9 / EMA 21 ({tf_label}) → CALL {exp_min} мин ВВЕРХ (разворот): EMA9 < EMA21, обе вниз, откат к {zone_txt} + медвежья свеча."

    dist_pct = abs(price - ema9_now) / max(ema9_now, 1e-9) * 100

    return {
        "trend": trend_label,
        "metric": round(dist_pct, 3),
        "adx": adx_now,
        "rsi": rsi,
        "stoch": stoch,
        "smc_zone": "EMA 9 / EMA 21",
        "smc_sweep": "ДА" if pullback_to_ema else "НЕТ",
        "tf_sec": tf_sec,
        "exp": exp_min,
        "signal": signal,
        "confidence": confidence,
        "reason": reason,
    }


def analyze_smart_money(candles, tf_sec: int, tf_label: str):
    exp_min = TF_TO_EXP.get(tf_sec, 3)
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

    smc_zone = (
        "FVG + OB"
        if (bullish_fvg or bearish_fvg) and (bull_ob_hit or bear_ob_hit)
        else (
            "SWEEP"
            if (sweep_high or sweep_low)
            else (
                "ORDER BLOCK"
                if (bull_ob_hit or bear_ob_hit)
                else ("FVG GAP" if (bullish_fvg or bearish_fvg) else "ДИАПАЗОН")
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
        "reason": reason,
    }


def analyze_strategy(candles, tf_sec: int, strategy: str):
    exp_min = (3 if tf_sec in (30, 60) else 5) if strategy == "scalp" else TF_TO_EXP.get(tf_sec, 3)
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
            "reason": f"ТФ {tf_label}: накопление свечей ({len(candles)}/26) для точного расчёта.",
        }

    if strategy == "scalp":
        return analyze_scalp_ema(candles, tf_sec, tf_label)

    if strategy == "smc":
        return analyze_smart_money(candles, tf_sec, tf_label)

    if strategy == "extremes":
        return analyze_extremes(candles, tf_sec, tf_label)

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

    rsi = calc_rsi_at(closes, len(closes) - 1, 7)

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

    if (
        (ema9_now > ema21_now)
        and adx_rising
        and macd_up_ok
        and stoch_up_ok
        and bb_expanding
        and clean_candle
        and (price > prev_c["high"])
    ):
        signal = "BUY"
        exp_pct = round(((bb_w_now / bb_w_prev) - 1) * 100, 1) if bb_w_prev > 0 else 5.0
        confidence = min(96, int(89 + min(exp_pct, 7)))
        reason = f"ТРЕНД ТФ {tf_label} → Вход {exp_min} мин ВВЕРХ: ADX({adx_now}) растёт, Stoch вверх, MACD>0, BB расширен (+{exp_pct}%)."
    elif (
        (ema9_now < ema21_now)
        and adx_rising
        and macd_down_ok
        and stoch_down_ok
        and bb_expanding
        and clean_candle
        and (price < prev_c["low"])
    ):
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
        "reason": reason,
    }


@app.get("/")
async def root():
    ensure_background_worker()
    ping_res = redis_cmd("PING") if _redis_enabled() else None
    tick_age = round(time.monotonic() - last_tick_monotonic, 1)
    return {
        "status": "online",
        "connected": _is_socket_connected(),
        "last_tick_age_sec": tick_age,
        "redis_enabled": _redis_enabled(),
        "redis_ping": ping_res,
    }


@app.get("/api/scan")
async def scan_best(
    tf: int = 30,
    strategy: str = "trend",
    _uid: int = Depends(require_activated_user),
):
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
                "reason": res["reason"],
            })
    opportunities.sort(key=lambda x: x["confidence"], reverse=True)
    return {"signals": opportunities}


@app.get("/api/market")
async def get_market(
    symbol: str = "EUR/USD-OTC",
    tf: int = 30,
    strategy: str = "trend",
    _uid: int = Depends(require_activated_user),
):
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
        "indicators": indicators,
    }


if __name__ == "__main__":
    ensure_background_worker()
    uvicorn.run(app, host="0.0.0.0", port=8000)
