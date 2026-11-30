<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>AURELIA AI</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {
      --bg: #070b14;
      --card: #0e1626;
      --card-2: #131e33;
      --border: rgba(255, 255, 255, 0.08);
      --text: #eef3ff;
      --muted: #8a99b8;
      --accent: #f5b727;
      --accent-2: #ffcf54;
      --green: #16c784;
      --red: #ea3943;
      --teal: #11a37f;
    }

    * {
      box-sizing: border-box;
      -webkit-tap-highlight-color: transparent;
    }

    body {
      margin: 0;
      padding: clamp(8px, 1.5vh, 14px) clamp(10px, 3vw, 16px);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top, #111c33 0%, var(--bg) 58%);
      color: var(--text);
      min-height: 100dvh;
      display: flex;
      flex-direction: column;
    }

    .app {
      width: 100%;
      max-width: 520px;
      margin: 0 auto;
      flex: 1;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: clamp(6px, 1.1vh, 11px);
    }

    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 9px;
      min-width: 0;
    }

    .logo {
      width: clamp(32px, 4.4vh, 38px);
      height: clamp(32px, 4.4vh, 38px);
      flex-shrink: 0;
      border-radius: 11px;
      background: linear-gradient(135deg, #2b2109, #151b2b);
      border: 1px solid rgba(245, 183, 39, 0.35);
      display: grid;
      place-items: center;
      font-size: clamp(16px, 2.2vh, 19px);
      color: var(--accent);
      box-shadow: 0 0 16px rgba(245, 183, 39, 0.15);
    }

    .title {
      font-size: clamp(14px, 2vh, 16.5px);
      font-weight: 800;
      letter-spacing: 0.3px;
      line-height: 1.15;
    }

    .subtitle {
      font-size: clamp(10.5px, 1.4vh, 12px);
      color: var(--muted);
      line-height: 1.2;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .live-badge {
      background: rgba(22, 199, 132, 0.12);
      color: var(--green);
      border: 1px solid rgba(22, 199, 132, 0.3);
      padding: 5px 10px;
      border-radius: 999px;
      font-size: clamp(10.5px, 1.4vh, 11.5px);
      font-weight: 700;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .strategies {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: clamp(6px, 1vh, 8px);
    }

    .strat-btn {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: clamp(7px, 1vh, 10px) clamp(9px, 2.2vw, 12px);
      color: var(--text);
      text-align: left;
      cursor: pointer;
      transition: transform 0.14s ease, border-color 0.18s ease, background 0.18s ease, box-shadow 0.18s ease;
    }

    .strat-btn:active {
      transform: scale(0.97);
    }

    .strat-btn.active {
      background: linear-gradient(180deg, rgba(245, 183, 39, 0.14), rgba(14, 22, 38, 0.95));
      border-color: var(--accent);
      box-shadow: 0 0 0 1px rgba(245, 183, 39, 0.25);
    }

    .strat-name {
      font-size: clamp(11px, 1.55vh, 12.5px);
      font-weight: 800;
      display: block;
      line-height: 1.2;
    }

    .strat-sub {
      font-size: clamp(9.5px, 1.3vh, 10.5px);
      color: var(--muted);
      display: block;
      margin-top: 2px;
      line-height: 1.15;
    }

    .scanner-btn {
      width: 100%;
      padding: clamp(8px, 1.1vh, 11px) 12px;
      border-radius: 12px;
      border: 1px solid rgba(22, 199, 132, 0.3);
      background: linear-gradient(90deg, rgba(17, 163, 127, 0.22), rgba(22, 199, 132, 0.14));
      color: #c9fff0;
      font-weight: 700;
      font-size: clamp(11.5px, 1.55vh, 13px);
      cursor: pointer;
      transition: transform 0.14s ease, filter 0.15s ease;
    }

    .scanner-btn:active {
      transform: scale(0.98);
      filter: brightness(1.1);
    }

    .pair-row {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 13px;
      padding: clamp(7px, 0.9vh, 10px) clamp(9px, 2.2vw, 12px);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }

    select.pair-select {
      background: var(--card-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: clamp(6px, 0.8vh, 8px) 10px;
      font-size: clamp(12px, 1.6vh, 13px);
      font-weight: 700;
      flex: 1;
      min-width: 0;
      outline: none;
    }

    .price-box {
      text-align: right;
      flex-shrink: 0;
    }

    .price-val {
      font-size: clamp(13.5px, 1.9vh, 16px);
      font-weight: 800;
      line-height: 1.15;
    }

    .price-delta {
      font-size: clamp(10px, 1.3vh, 11px);
      color: var(--muted);
      line-height: 1.15;
    }

    .chart-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: clamp(7px, 0.9vh, 10px);
      flex: 1 1 auto;
      min-height: 118px;
      max-height: 220px;
      display: flex;
      flex-direction: column;
    }

    .chart-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: clamp(10.5px, 1.4vh, 11.5px);
      color: var(--muted);
      margin-bottom: 6px;
      gap: 6px;
      flex-wrap: wrap;
    }

    .ema-legend {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: clamp(10px, 1.3vh, 11px);
      font-weight: 700;
    }

    .ema9-dot {
      color: #ffcf54;
    }

    .ema21-dot {
      color: #4da3ff;
    }

    canvas#chart {
      width: 100%;
      height: 100%;
      min-height: 92px;
      flex: 1;
      display: block;
      border-radius: 10px;
      background: #080d18;
    }

    .metrics {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: clamp(6px, 1vw, 8px);
    }

    .metric-box {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: clamp(6px, 0.85vh, 9px) clamp(8px, 1.8vw, 10px);
      min-width: 0;
    }

    .metric-label {
      font-size: clamp(9px, 1.15vh, 10px);
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.3px;
      line-height: 1.15;
    }

    .metric-val {
      font-size: clamp(13px, 1.8vh, 15.5px);
      font-weight: 800;
      margin-top: 2px;
      line-height: 1.15;
    }

    .metric-tag {
      font-size: clamp(8.5px, 1.1vh, 9.5px);
      font-weight: 700;
      margin-top: 3px;
      display: inline-block;
      padding: 2px 6px;
      border-radius: 6px;
      background: rgba(255, 255, 255, 0.06);
      color: var(--muted);
      line-height: 1.15;
      max-width: 100%;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .tf-title {
      font-size: clamp(10px, 1.3vh, 11px);
      color: var(--muted);
      line-height: 1.25;
    }

    .tf-row {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 6px;
    }

    .tf-btn {
      padding: clamp(6px, 0.85vh, 8px) 4px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--text);
      font-size: clamp(10.5px, 1.4vh, 11.5px);
      font-weight: 700;
      cursor: pointer;
      transition: transform 0.12s ease, border-color 0.16s ease, background 0.16s ease, opacity 0.16s ease;
    }

    .tf-btn:active:not(:disabled) {
      transform: scale(0.96);
    }

    .tf-btn.active {
      border-color: var(--accent);
      color: var(--accent-2);
      background: rgba(245, 183, 39, 0.12);
    }

    .tf-btn:disabled {
      opacity: 0.38;
      cursor: not-allowed;
    }

    @keyframes pulseCheck {
      0% {
        transform: scale(0.97);
        box-shadow: 0 0 0 0 rgba(245, 183, 39, 0.55);
      }
      50% {
        transform: scale(0.985);
        box-shadow: 0 0 0 8px rgba(245, 183, 39, 0);
      }
      100% {
        transform: scale(0.97);
        box-shadow: 0 0 0 0 rgba(245, 183, 39, 0);
      }
    }

    @keyframes spinIcon {
      from { transform: rotate(0deg); }
      to { transform: rotate(360deg); }
    }

    .check-btn {
      width: 100%;
      padding: clamp(10px, 1.4vh, 14px) 14px;
      border: none;
      border-radius: 13px;
      background: linear-gradient(135deg, var(--accent-2), var(--accent));
      color: #161004;
      font-size: clamp(12.5px, 1.7vh, 14px);
      font-weight: 900;
      letter-spacing: 0.3px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      box-shadow: 0 6px 18px rgba(245, 183, 39, 0.22);
      transition: transform 0.12s ease, filter 0.15s ease, box-shadow 0.2s ease, background 0.2s ease, color 0.2s ease;
    }

    .check-btn.buy-mode {
      background: linear-gradient(135deg, #28e099, #0fa96e);
      color: #04170f;
      box-shadow: 0 8px 24px rgba(22, 199, 132, 0.42);
    }

    .check-btn.sell-mode {
      background: linear-gradient(135deg, #ff5c66, #d62833);
      color: #ffffff;
      box-shadow: 0 8px 24px rgba(234, 57, 67, 0.45);
    }

    .check-btn:hover {
      filter: brightness(1.05);
    }

    .check-btn:active {
      transform: scale(0.97);
      filter: brightness(0.92);
    }

    .check-btn.loading {
      animation: pulseCheck 0.9s infinite;
      filter: brightness(0.96);
    }

    .check-btn.loading .btn-bolt {
      display: inline-block;
      animation: spinIcon 0.8s linear infinite;
    }

    .status-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: clamp(8px, 1.1vh, 11px) clamp(10px, 2.2vw, 12px);
      transition: border-color 0.2s ease, transform 0.15s ease, box-shadow 0.2s ease, background 0.2s ease;
    }

    .status-card.buy-card {
      border-color: rgba(22, 199, 132, 0.75);
      background: linear-gradient(180deg, rgba(22, 199, 132, 0.14), var(--card));
      box-shadow: 0 0 22px rgba(22, 199, 132, 0.22);
    }

    .status-card.sell-card {
      border-color: rgba(234, 57, 67, 0.8);
      background: linear-gradient(180deg, rgba(234, 57, 67, 0.16), var(--card));
      box-shadow: 0 0 22px rgba(234, 57, 67, 0.25);
    }

    .status-card.flash {
      border-color: var(--accent);
      transform: translateY(-1px);
    }

    .status-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-weight: 800;
      font-size: clamp(12.5px, 1.65vh, 13.5px);
    }

    .signal-pill {
      padding: 5px 13px;
      border-radius: 999px;
      font-size: clamp(12px, 1.55vh, 13.5px);
      font-weight: 900;
      letter-spacing: 0.5px;
      background: rgba(255, 255, 255, 0.08);
      color: var(--muted);
    }

    .signal-pill.buy {
      background: #16c784;
      color: #04170f;
      box-shadow: 0 0 14px rgba(22, 199, 132, 0.65);
    }

    .signal-pill.sell {
      background: #ff4752;
      color: #ffffff;
      box-shadow: 0 0 14px rgba(234, 57, 67, 0.7);
    }

    .status-sub {
      font-size: clamp(10.5px, 1.35vh, 11.5px);
      color: var(--muted);
      margin-top: 2px;
    }

    .reason-box {
      margin-top: 7px;
      background: #090f1c;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: clamp(7px, 0.9vh, 9px) 10px;
      font-size: clamp(11px, 1.45vh, 12px);
      line-height: 1.38;
      color: var(--text);
    }
  </style>
</head>
<body>
  <div class="app">
    <div class="header">
      <div class="brand">
        <div class="logo">⚡</div>
        <div>
          <div class="title">AURELIA AI</div>
          <div class="subtitle" id="subTitle">Scalp 1M + ADX + SMC</div>
        </div>
      </div>
      <div class="live-badge" id="liveBadge">● LIVE 1М</div>
    </div>

    <div class="strategies">
      <button class="strat-btn" data-strategy="trend">
        <span class="strat-name">📈 ТРЕНД + ADX</span>
        <span class="strat-sub">Stoch+MACD+BB</span>
      </button>
      <button class="strat-btn" data-strategy="extremes">
        <span class="strat-name">🎯 ВЕРХИ/НИЗЫ</span>
        <span class="strat-sub">RSI+Stoch+MACD</span>
      </button>
      <button class="strat-btn" data-strategy="smc">
        <span class="strat-name">🏛 SMART MONEY</span>
        <span class="strat-sub">Sweep / OB / FVG</span>
      </button>
      <button class="strat-btn active" data-strategy="scalp">
        <span class="strat-name">⚡ СКАЛЬП 1М</span>
        <span class="strat-sub">Только 1М • вход 1м</span>
      </button>
    </div>

    <button class="scanner-btn" id="scannerBtn">🔍 Сканер пар • ТФ 1М (вход 1М)</button>

    <div class="pair-row">
      <select class="pair-select" id="pairSelect">
        <optgroup label="OTC пары">
          <option value="EUR/USD-OTC">EUR/USD (OTC)</option>
          <option value="GBP/USD-OTC">GBP/USD (OTC)</option>
          <option value="AUD/USD-OTC">AUD/USD (OTC)</option>
          <option value="GBP/JPY-OTC">GBP/JPY (OTC)</option>
          <option value="USD/CHF-OTC">USD/CHF (OTC)</option>
          <option value="BTC-OTC">BTC (OTC)</option>
          <option value="ETH-OTC">ETH (OTC)</option>
        </optgroup>
        <optgroup label="Валютные пары">
          <option value="EUR/CAD">EUR/CAD</option>
          <option value="GBP/CAD">GBP/CAD</option>
          <option value="NZD/USD">NZD/USD</option>
          <option value="EUR/GBP">EUR/GBP</option>
          <option value="EUR/CHF">EUR/CHF</option>
          <option value="AUD/CAD">AUD/CAD</option>
          <option value="AUD/USD">AUD/USD</option>
          <option value="GBP/JPY">GBP/JPY</option>
          <option value="CAD/JPY">CAD/JPY</option>
          <option value="EUR/JPY">EUR/JPY</option>
          <option value="GBP/AUD">GBP/AUD</option>
          <option value="EUR/AUD">EUR/AUD</option>
          <option value="GBP/CHF">GBP/CHF</option>
          <option value="CHF/JPY">CHF/JPY</option>
          <option value="USD/CHF">USD/CHF</option>
        </optgroup>
      </select>
      <div class="price-box">
        <div class="price-val" id="priceVal">—</div>
        <div class="price-delta" id="priceDelta">ожидание тика</div>
      </div>
    </div>

    <div class="chart-card">
      <div class="chart-top">
        <span id="chartInfo">ТФ 1М • Свечей: 0</span>
        <div class="ema-legend">
          <span class="ema9-dot">— EMA9</span>
          <span class="ema21-dot">— EMA21</span>
          <span id="expInfo">Вход: 1 мин</span>
        </div>
      </div>
      <canvas id="chart"></canvas>
    </div>

    <div class="metrics">
      <div class="metric-box">
        <div class="metric-label">ADX (14)</div>
        <div class="metric-val" id="adxVal">0.0</div>
        <div class="metric-tag" id="adxTag">СЛАБЫЙ / ФЛЭТ</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">STOCH (5)</div>
        <div class="metric-val" id="stochVal">50%</div>
        <div class="metric-tag" id="stochTag">НЕЙТРАЛЬНО</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">ВХОД НА</div>
        <div class="metric-val" id="expVal">1 МИН</div>
        <div class="metric-tag" id="modeTag">СКАЛЬП 1М</div>
      </div>
    </div>

    <div class="tf-title" id="tfTitle">Таймфрейм анализа и время отработки (для СКАЛЬП 1М фиксирован 1М):</div>
    <div class="tf-row">
      <button class="tf-btn" data-tf="30" disabled>30 СЕК 2М</button>
      <button class="tf-btn active" data-tf="60">1М 1М</button>
      <button class="tf-btn" data-tf="120" disabled>2М 5М</button>
      <button class="tf-btn" data-tf="300" disabled>5М 15М</button>
    </div>

    <button class="check-btn" id="checkBtn">
      <span class="btn-bolt">⚡</span>
      <span id="checkBtnText">ПРОВЕРИТЬ ВХОД НА 1 МИН</span>
    </button>

    <div class="status-card" id="statusCard">
      <div class="status-head">
        <span id="statusTitle">СКАЛЬП ТФ 1М</span>
        <span class="signal-pill" id="signalPill">WAIT</span>
      </div>
      <div class="status-sub" id="statusSub">Нажмите кнопку проверки входа</div>
      <div class="reason-box" id="reasonBox">Ожидание данных с сервера...</div>
    </div>
  </div>

  <script>
    const API_BASE = "https://binodex-api.onrender.com";
    let currentStrategy = "scalp";
    let currentTf = 60;
    let currentSymbol = document.getElementById("pairSelect").value;
    let firstPrice = null;

    if (window.Telegram && window.Telegram.WebApp) {
      window.Telegram.WebApp.ready();
      window.Telegram.WebApp.expand();
    }

    function syncTfButtons() {
      const isScalp = currentStrategy === "scalp";
      if (isScalp) {
        currentTf = 60;
      }
      document.querySelectorAll(".tf-btn").forEach((btn) => {
        const tf = Number(btn.dataset.tf);
        if (tf === 60) {
          btn.textContent = isScalp ? "1М 1М" : "1М 3М";
        }
        btn.disabled = isScalp && tf !== 60;
        btn.classList.toggle("active", tf === currentTf);
      });
      const tfLabel = { 30: "30С", 60: "1М", 120: "2М", 300: "5М" }[currentTf] || "1М";
      const expMin = isScalp && currentTf === 60 ? 1 : ({ 30: 2, 60: 3, 120: 5, 300: 15 }[currentTf] || 1);
      document.getElementById("liveBadge").textContent = `● LIVE ${tfLabel}`;
      document.getElementById("expInfo").textContent = `Вход: ${expMin} мин`;
      document.getElementById("expVal").textContent = `${expMin} МИН`;
      document.getElementById("modeTag").textContent = isScalp ? "СКАЛЬП 1М" : currentStrategy.toUpperCase();
      document.getElementById("checkBtnText").textContent = `ПРОВЕРИТЬ ВХОД НА ${expMin} МИН`;
    }

    document.querySelectorAll(".strat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".strat-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        currentStrategy = btn.dataset.strategy;
        syncTfButtons();
        fetchMarket(true);
      });
    });

    document.querySelectorAll(".tf-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.disabled) return;
        currentTf = Number(btn.dataset.tf);
        syncTfButtons();
        fetchMarket(true);
      });
    });

    document.getElementById("pairSelect").addEventListener("change", (e) => {
      currentSymbol = e.target.value;
      firstPrice = null;
      fetchMarket(true);
    });

    function calcEmaJs(values, period) {
      if (!values || !values.length) return [];
      const k = 2 / (period + 1);
      const out = [values[0]];
      for (let i = 1; i < values.length; i++) {
        out.push(values[i] * k + out[i - 1] * (1 - k));
      }
      return out;
    }

    function drawCandles(candles) {
      const canvas = document.getElementById("chart");
      const ctx = canvas.getContext("2d");
      const dpr = window.devicePixelRatio || 1;
      const rectW = canvas.clientWidth || 440;
      const rectH = canvas.clientHeight || 136;
      if (canvas.width !== Math.round(rectW * dpr) || canvas.height !== Math.round(rectH * dpr)) {
        canvas.width = Math.round(rectW * dpr);
        canvas.height = Math.round(rectH * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const w = rectW;
      const h = rectH;
      ctx.clearRect(0, 0, w, h);

      ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";
      ctx.lineWidth = 1;
      for (let i = 1; i <= 3; i++) {
        const yGrid = (h / 4) * i;
        ctx.beginPath();
        ctx.moveTo(0, yGrid);
        ctx.lineTo(w, yGrid);
        ctx.stroke();
      }

      if (!candles || candles.length === 0) {
        ctx.fillStyle = "#8a99b8";
        ctx.font = "12px sans-serif";
        ctx.fillText("Ожидание свечей...", 14, h / 2);
        return;
      }

      const allCloses = candles.map((c) => c.close);
      const ema9All = calcEmaJs(allCloses, 9);
      const ema21All = calcEmaJs(allCloses, 21);

      const maxSlots = 32;
      const visibleCount = Math.min(maxSlots, candles.length);
      const startIdx = candles.length - visibleCount;
      const slice = candles.slice(startIdx);
      const ema9Slice = ema9All.slice(startIdx);
      const ema21Slice = ema21All.slice(startIdx);

      const minL = Math.min(...slice.map((c) => c.low), ...ema9Slice, ...ema21Slice);
      const maxH = Math.max(...slice.map((c) => c.high), ...ema9Slice, ...ema21Slice);
      const rawSpan = Math.max(maxH - minL, 1e-6);
      const minPadded = minL - rawSpan * 0.12;
      const maxPadded = maxH + rawSpan * 0.12;
      const span = maxPadded - minPadded;

      const rightPad = 54;
      const leftPad = 8;
      const topPad = 10;
      const plotH = h - topPad * 2;
      const plotW = Math.max(40, w - leftPad - rightPad);

      const stepX = plotW / maxSlots;
      const candleW = Math.max(4, Math.min(8, stepX * 0.62));

      const toX = (idx) => leftPad + idx * stepX + stepX / 2;
      const toY = (val) => topPad + (1 - (val - minPadded) / span) * plotH;

      slice.forEach((c, idx) => {
        const x = toX(idx);
        const isUp = c.close >= c.open;
        const color = isUp ? "#16c784" : "#ea3943";

        ctx.strokeStyle = color;
        ctx.lineWidth = 1.25;
        ctx.beginPath();
        ctx.moveTo(x, toY(c.high));
        ctx.lineTo(x, toY(c.low));
        ctx.stroke();

        const yOpen = toY(c.open);
        const yClose = toY(c.close);
        const top = Math.min(yOpen, yClose);
        const height = Math.max(2, Math.abs(yClose - yOpen));

        ctx.fillStyle = color;
        ctx.fillRect(x - candleW / 2, top, candleW, height);
      });

      if (ema9Slice.length > 1) {
        ctx.strokeStyle = "#ffcf54";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ema9Slice.forEach((val, idx) => {
          const x = toX(idx);
          const y = toY(val);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();
      }

      if (ema21Slice.length > 1) {
        ctx.strokeStyle = "#4da3ff";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ema21Slice.forEach((val, idx) => {
          const x = toX(idx);
          const y = toY(val);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();
      }

      const lastClose = slice[slice.length - 1].close;
      const yLast = toY(lastClose);
      ctx.strokeStyle = "rgba(245, 183, 39, 0.35)";
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(leftPad, yLast);
      ctx.lineTo(w - rightPad, yLast);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.fillStyle = "#f5b727";
      ctx.fillRect(w - rightPad + 2, yLast - 8, rightPad - 4, 16);
      ctx.fillStyle = "#120d02";
      ctx.font = "bold 9.5px sans-serif";
      ctx.fillText(Number(lastClose).toFixed(5), w - rightPad + 4, yLast + 3);
    }

    async function fetchMarket(animateButton = false) {
      const checkBtn = document.getElementById("checkBtn");
      const btnText = document.getElementById("checkBtnText");
      const statusCard = document.getElementById("statusCard");
      const expMin = currentStrategy === "scalp" && currentTf === 60 ? 1 : ({ 30: 2, 60: 3, 120: 5, 300: 15 }[currentTf] || 1);

      if (animateButton) {
        checkBtn.classList.add("loading");
        btnText.textContent = "ПРОВЕРЯЮ СИГНАЛ...";
      }

      try {
        const url = `${API_BASE}/api/market?symbol=${encodeURIComponent(currentSymbol)}&tf=${currentTf}&strategy=${encodeURIComponent(currentStrategy)}`;
        const res = await fetch(url);
        const data = await res.json();

        const price = data.price;
        if (price !== null && price !== undefined) {
          if (firstPrice === null) firstPrice = price;
          const pct = firstPrice ? (((price - firstPrice) / firstPrice) * 100).toFixed(2) : "0.00";
          document.getElementById("priceVal").textContent = Number(price).toFixed(5);
          document.getElementById("priceDelta").textContent = `${pct >= 0 ? "+" : ""}${pct}%`;
        } else {
          document.getElementById("priceVal").textContent = "—";
          document.getElementById("priceDelta").textContent = "нет тиков";
        }

        const candles = data.candles || [];
        const tfLabel = { 30: "30С", 60: "1М", 120: "2М", 300: "5М" }[currentTf] || "1М";
        document.getElementById("chartInfo").textContent = `ТФ ${tfLabel} • Свечей: ${candles.length}`;
        drawCandles(candles);

        const ind = data.indicators || {};
        const adx = ind.adx ?? 0;
        const stoch = ind.stoch ?? 50;
        const sig = ind.signal || "WAIT";
        const realExp = (currentStrategy === "scalp" && currentTf === 60) ? 1 : (ind.exp || expMin);

        document.getElementById("adxVal").textContent = Number(adx).toFixed(1);
        document.getElementById("adxTag").textContent = adx >= 18 ? "ИМПУЛЬС" : "СЛАБЫЙ / ФЛЭТ";
        document.getElementById("stochVal").textContent = `${Math.round(stoch)}%`;
        document.getElementById("stochTag").textContent = stoch >= 60 ? "ВЕРХ" : (stoch <= 40 ? "НИЗ" : "ЗОНА");
        document.getElementById("expVal").textContent = `${realExp} МИН`;
        document.getElementById("expInfo").textContent = `Вход: ${realExp} мин`;

        const pill = document.getElementById("signalPill");
        pill.textContent = sig === "BUY" ? "▲ BUY" : (sig === "SELL" ? "▼ SELL" : sig);
        pill.className = "signal-pill" + (sig === "BUY" ? " buy" : sig === "SELL" ? " sell" : "");

        statusCard.classList.remove("buy-card", "sell-card");
        checkBtn.classList.remove("buy-mode", "sell-mode");
        if (sig === "BUY") {
          statusCard.classList.add("buy-card");
          checkBtn.classList.add("buy-mode");
        } else if (sig === "SELL") {
          statusCard.classList.add("sell-card");
          checkBtn.classList.add("sell-mode");
        }

        document.getElementById("statusTitle").textContent =
          currentStrategy === "scalp" ? `СКАЛЬП ТФ ${tfLabel}` : `${currentStrategy.toUpperCase()} ТФ ${tfLabel}`;
        document.getElementById("statusSub").textContent = `${currentSymbol} • Уверенность: ${ind.confidence || 0}%`;
        document.getElementById("reasonBox").textContent = ind.reason || "Ожидание сигнала...";

        if (animateButton) {
          statusCard.classList.add("flash");
          setTimeout(() => statusCard.classList.remove("flash"), 450);
        }
      } catch (err) {
        document.getElementById("reasonBox").textContent = "Ошибка связи с сервером API.";
      } finally {
        checkBtn.classList.remove("loading");
        btnText.textContent = `ПРОВЕРИТЬ ВХОД НА ${expMin} МИН`;
      }
    }

    document.getElementById("checkBtn").addEventListener("click", () => {
      if (window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.HapticFeedback) {
        window.Telegram.WebApp.HapticFeedback.impactOccurred("medium");
      }
      fetchMarket(true);
    });

    document.getElementById("scannerBtn").addEventListener("click", async () => {
      const btn = document.getElementById("scannerBtn");
      const prev = btn.textContent;
      btn.textContent = "⏳ Сканирую пары...";
      try {
        const res = await fetch(`${API_BASE}/api/scan?tf=${currentTf}&strategy=${encodeURIComponent(currentStrategy)}`);
        const data = await res.json();
        const list = data.signals || [];
        if (!list.length) {
          document.getElementById("reasonBox").textContent =
            `Сканер (${currentStrategy.toUpperCase()}, ТФ 1М): активных входов пока нет.`;
        } else {
          document.getElementById("reasonBox").textContent =
            "Найдены сигналы: " + list.slice(0, 4).map((s) => `${s.symbol} → ${s.signal} (${s.confidence}%)`).join(" | ");
        }
      } catch (_) {
        document.getElementById("reasonBox").textContent = "Ошибка сканера.";
      } finally {
        btn.textContent = prev;
      }
    });

    window.addEventListener("resize", () => fetchMarket(false));

    syncTfButtons();
    fetchMarket(false);
    setInterval(() => fetchMarket(false), 15000);
  </script>
</body>
</html>
