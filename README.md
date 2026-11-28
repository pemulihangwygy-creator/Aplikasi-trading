# AetherQuant Terminal

Full-stack **Algorithmic Trading Platform & Autonomous Multi-Exchange Bot Engine** built with **FastAPI + AsyncIO + CCXT + SQLAlchemy + NumPy/Pandas** on the backend and **React 19 + TypeScript + Tailwind CSS v4 + TradingView Lightweight Charts v5** on the frontend.

---

## Core Architecture & Modules

### 1. Real Multi-Exchange Gateway (`backend/app/engines/ccxt_gateway.py`)
- Unified **CCXT Async (`ccxt.async_support`)** integration supporting **Binance, Bybit, OKX, KuCoin, Kraken, Coinbase Advanced, Gate.io, and Bitget**.
- Supports both **Exchange Testnet / Sandbox Mode** (`set_sandbox_mode(True)`) and **Live Real Execution**, plus live balance verification and public ticker/OHLCV ingestion.
- **Hybrid Market Feed (`market_feed.py`)**: Automatically connects to real exchange public feeds when outbound network access is available (`MARKET_FEED_MODE=auto`) and falls back transparently to a regime-switching microstructure simulator in offline/sandboxed environments.

### 2. Encrypted API Key Vault & Auth (`backend/app/core/security.py`)
- **Fernet (AES-128-CBC + HMAC-SHA256)** encryption at rest for exchange API keys, secrets, passphrases, and webhook URLs.
- Raw secrets are never returned over HTTP (`mask_secret`).
- PBKDF2-HMAC-SHA256 password hashing + JWT bearer authentication (`PyJWT`).

### 3. Quantitative Indicator & Strategy Engine (`backend/app/quant/`)
- **Vectorized Technical Indicators (`indicators.py`)**: EMA (9/20/50/200), SMA, Wilder RMA, RSI, Stochastic RSI, MACD, Bollinger Bands, ATR, ADX/+DI/-DI, SuperTrend, Rolling VWAP, Z-Score, Volume Ratio, and Market Regime Classifier (`TRENDING_UP`, `TRENDING_DOWN`, `RANGING`, `HIGH_VOLATILITY`).
- **6 Autonomous Algorithmic Strategies (`strategies.py`)**:
  1. `ema_supertrend` — EMA 20/50 + SuperTrend breakout + ADX trend filter + ATR stops
  2. `rsi_bollinger` — Statistical Mean Reversion (RSI + Bollinger Band + Z-Score)
  3. `macd_vwap` — Institutional Momentum Breakout (MACD histogram + VWAP + volume confirmation)
  4. `grid_trading` — Dynamic Arithmetic Range Grid Bot tracking layered buy/sell levels
  5. `smart_dca` — Smart Dollar-Cost Averaging with exponentially scaled safety orders & target profit
  6. `multi_factor_ensemble` — Multi-Factor Alpha Ensemble scoring `-100..+100` across Trend, Momentum, Mean Reversion & Volume

### 4. Quantitative Backtest Lab (`backend/app/quant/backtester.py`)
- Zero-lookahead bar-by-bar simulator with intra-bar Stop-Loss, Take-Profit, Trailing Stop-Loss, commission (`bps`), and slippage (`bps`).
- Outputs **Sharpe Ratio, Sortino Ratio, Calmar Ratio, Max Drawdown ($ & %), Profit Factor, Win Rate, Expectancy**, Equity Curve, and Trade Ledger with 1-click **Deploy to Live Bot**.

### 5. Paper Matching Engine & Autonomous Bot Scheduler (`paper_exchange.py` & `bot_manager.py`)
- Real AsyncIO bot runtime evaluating strategy signals per configured interval.
- Paper Matching Engine supporting `MARKET`, `LIMIT`, and `STOP_MARKET` orders, L2 orderbook simulation, maker/taker fees, slippage, weighted-average position scaling, and automated Stop-Loss / Take-Profit / Trailing Stop exits.

### 6. Institutional Risk Guardrails & Emergency Kill Switch (`risk_guard.py`)
- Pre-trade validation on every manual and bot order:
  - **ATR / Fixed-Fractional Position Sizing** calculator
  - **Max Risk per Trade (%)**, **Max Position Size (% Equity)**, **Max Open Positions**
  - **Daily Loss Circuit Breaker** & **Max Total Drawdown Kill Switch**
  - **Live Trading Safety Lock** — live exchange orders are locked until explicitly armed with `"ARM LIVE"`
  - **1-Click Emergency Kill Switch** — pauses all bots, cancels all open orders, closes all open positions

### 7. Real-Time WebSocket Terminal & Alerts (`ws_hub.py` & `notifier.py`)
- Real-time `/ws/stream` broadcasting market ticks, bot signal evaluations, order fills, and risk alerts.
- Async alert dispatcher for **Telegram Bots, Discord Webhooks, and custom HTTP Webhooks**.

---

## Quick Start

### Option A: Local Development
```bash
cp .env.example .env
make install
make dev
```
- **Trading Terminal UI**: `http://localhost:5173`
- **FastAPI Swagger / OpenAPI Docs**: `http://localhost:8000/docs`

### Option B: Docker Compose (Production)
```bash
docker compose up --build -d
```
- **Web Terminal**: `http://localhost:3000`
- **Backend API**: `http://localhost:8000/docs`

### Testing & Quality Checks
```bash
make lint
make test
```

---

## Risk Disclaimer
Algorithmic trading involves substantial risk of financial loss. Always validate strategies in the **Backtest Lab**, **Paper Simulator**, and **Exchange Testnet** before arming live exchange execution with real capital.
