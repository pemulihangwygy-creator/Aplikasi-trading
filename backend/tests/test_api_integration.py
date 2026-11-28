import pytest


@pytest.mark.asyncio
async def test_health_and_market_endpoints(client):
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"

    tickers_res = await client.get("/api/v1/market/tickers")
    assert tickers_res.status_code == 200
    tickers = tickers_res.json()["tickers"]
    assert len(tickers) >= 6
    assert any(t["symbol"] == "BTC/USDT" for t in tickers)

    ohlcv_res = await client.get("/api/v1/market/ohlcv?symbol=BTC/USDT&timeframe=5m&limit=100")
    assert ohlcv_res.status_code == 200
    body = ohlcv_res.json()
    assert len(body["candles"]) == 100
    assert len(body["overlays"]["ema_20"]) == 100
    assert "rsi" in body["latest_indicators"]

    ob_res = await client.get("/api/v1/market/orderbook?symbol=BTC/USDT")
    assert ob_res.status_code == 200
    assert len(ob_res.json()["bids"]) == 12


@pytest.mark.asyncio
async def test_manual_trading_and_position_lifecycle(client):
    # Reset paper account for clean test baseline
    reset = await client.post("/api/v1/auth/reset-paper-account")
    assert reset.status_code == 200

    # Place Market BUY on BTC/USDT
    buy_res = await client.post(
        "/api/v1/trading/orders",
        json={
            "symbol": "BTC/USDT",
            "side": "BUY",
            "order_type": "MARKET",
            "quantity": 0.1,
            "leverage": 1.0,
            "execution_mode": "paper",
        },
    )
    assert buy_res.status_code == 200, buy_res.text
    order = buy_res.json()["order"]
    assert order["status"] == "FILLED"
    assert order["fee_usd"] > 0

    pos_res = await client.get("/api/v1/trading/positions?status=OPEN")
    assert pos_res.status_code == 200
    positions = pos_res.json()["positions"]
    assert len(positions) == 1
    pos_id = positions[0]["id"]
    assert positions[0]["side"] == "LONG"

    # Place far-below LIMIT order and verify OPEN + Cancel
    limit_res = await client.post(
        "/api/v1/trading/orders",
        json={
            "symbol": "ETH/USDT",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 0.5,
            "price": 100.0,
            "execution_mode": "paper",
        },
    )
    assert limit_res.status_code == 200
    limit_id = limit_res.json()["order"]["id"]
    assert limit_res.json()["order"]["status"] == "OPEN"

    cancel_res = await client.delete(f"/api/v1/trading/orders/{limit_id}")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["order"]["status"] == "CANCELED"

    # Close BTC position with 1-click endpoint
    close_res = await client.post(f"/api/v1/trading/positions/{pos_id}/close")
    assert close_res.status_code == 200
    assert close_res.json()["order"]["status"] == "FILLED"

    pos_after = await client.get("/api/v1/trading/positions?status=OPEN")
    assert len(pos_after.json()["positions"]) == 0


@pytest.mark.asyncio
async def test_bot_lifecycle_and_backtest_and_vault_and_risk(client):
    # 1. Create and control an autonomous bot
    create_bot = await client.post(
        "/api/v1/bots",
        json={
            "name": "Test Ensemble Bot",
            "symbol": "SOL/USDT",
            "timeframe": "5m",
            "strategy_id": "multi_factor_ensemble",
            "allocation_usd": 3000.0,
            "stop_loss_pct": 2.0,
            "take_profit_pct": 4.0,
            "poll_interval_sec": 5,
        },
    )
    assert create_bot.status_code == 201
    bot_id = create_bot.json()["bot"]["id"]

    start_bot = await client.post(f"/api/v1/bots/{bot_id}/start")
    assert start_bot.status_code == 200
    assert start_bot.json()["bot"]["status"] == "RUNNING"
    assert "action" in start_bot.json()["evaluation"]

    tick_bot = await client.post(f"/api/v1/bots/{bot_id}/tick")
    assert tick_bot.status_code == 200

    pause_bot = await client.post(f"/api/v1/bots/{bot_id}/pause")
    assert pause_bot.status_code == 200
    assert pause_bot.json()["bot"]["status"] == "PAUSED"

    del_bot = await client.delete(f"/api/v1/bots/{bot_id}")
    assert del_bot.status_code == 200

    # 2. Run a quantitative backtest
    bt_res = await client.post(
        "/api/v1/backtest/run",
        json={
            "symbol": "BTC/USDT",
            "timeframe": "15m",
            "strategy_id": "rsi_bollinger",
            "candle_limit": 200,
            "initial_capital_usd": 10000.0,
        },
    )
    assert bt_res.status_code == 200
    bt_data = bt_res.json()
    assert bt_data["final_equity_usd"] > 0
    assert len(bt_data["equity_curve"]) > 100

    hist_res = await client.get("/api/v1/backtest/history")
    assert hist_res.status_code == 200
    assert len(hist_res.json()["runs"]) >= 1

    # 3. Encrypted Exchange Vault masking check
    vault_res = await client.post(
        "/api/v1/exchanges/accounts",
        json={
            "label": "Binance Testnet Key",
            "exchange_id": "binance",
            "api_key": "bn_test_secret_key_99887766",
            "api_secret": "bn_super_secret_val_11223344",
            "is_testnet": True,
        },
    )
    assert vault_res.status_code == 201
    acct = vault_res.json()["account"]
    assert "99887766" not in acct["api_key_masked"]
    assert "api_secret" not in acct
    await client.delete(f"/api/v1/exchanges/accounts/{acct['id']}")

    # 4. Risk Guardrails: Live Lock & Kill Switch
    bad_arm = await client.post(
        "/api/v1/risk/arm-live",
        json={"armed": True, "confirmation_phrase": "wrong"},
    )
    assert bad_arm.status_code == 400

    ks = await client.post("/api/v1/risk/kill-switch/activate")
    assert ks.status_code == 200
    assert ks.json()["risk"]["kill_switch_active"] is True

    # Orders blocked while kill switch is active
    blocked = await client.post(
        "/api/v1/trading/orders",
        json={"symbol": "BTC/USDT", "side": "BUY", "order_type": "MARKET", "quantity": 0.05},
    )
    assert blocked.status_code == 400

    # Reset kill switch
    ks_reset = await client.post("/api/v1/risk/kill-switch/reset")
    assert ks_reset.status_code == 200
    assert ks_reset.json()["risk"]["kill_switch_active"] is False
