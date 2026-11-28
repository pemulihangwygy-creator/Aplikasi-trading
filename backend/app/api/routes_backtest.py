import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.engines.market_feed import market_feed
from app.models.entities import BacktestRun, User
from app.quant.backtester import BacktestConfig, run_backtest
from app.quant.strategies import STRATEGY_CATALOG
from app.schemas.trading import BacktestRequest

router = APIRouter(prefix="/backtest", tags=["Quantitative Backtest Lab"])


@router.post("/run")
async def execute_backtest(
    req: BacktestRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    valid_strategies = {s["id"] for s in STRATEGY_CATALOG}
    if req.strategy_id not in valid_strategies:
        raise HTTPException(status_code=400, detail=f"Unknown strategy '{req.strategy_id}'")

    try:
        df = market_feed.get_ohlcv_df(req.symbol, req.timeframe, limit=req.candle_limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    default_params = next(s["default_params"] for s in STRATEGY_CATALOG if s["id"] == req.strategy_id)
    merged_params = {**default_params, **req.params}

    cfg = BacktestConfig(
        symbol=req.symbol,
        timeframe=req.timeframe,
        strategy_id=req.strategy_id,
        params=merged_params,
        initial_capital_usd=req.initial_capital_usd,
        position_size_pct=req.position_size_pct,
        leverage=req.leverage,
        stop_loss_pct=req.stop_loss_pct,
        take_profit_pct=req.take_profit_pct,
        trailing_stop_pct=req.trailing_stop_pct,
        fee_bps=req.fee_bps,
        slippage_bps=req.slippage_bps,
        allow_short=req.allow_short,
    )

    try:
        res = run_backtest(df, cfg)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    metrics = {
        "total_pnl_usd": res.total_pnl_usd,
        "max_drawdown_usd": res.max_drawdown_usd,
        "expectancy_usd": res.expectancy_usd,
        "avg_win_usd": res.avg_win_usd,
        "avg_loss_usd": res.avg_loss_usd,
        "max_consecutive_losses": res.max_consecutive_losses,
        "winning_trades": res.winning_trades,
        "losing_trades": res.losing_trades,
        "total_fees_usd": res.total_fees_usd,
    }

    run_row = BacktestRun(
        user_id=user.id,
        symbol=req.symbol,
        timeframe=req.timeframe,
        strategy_id=req.strategy_id,
        params_json=json.dumps(merged_params),
        initial_capital_usd=res.initial_capital_usd,
        final_equity_usd=res.final_equity_usd,
        total_return_pct=res.total_return_pct,
        max_drawdown_pct=res.max_drawdown_pct,
        sharpe_ratio=res.sharpe_ratio,
        sortino_ratio=res.sortino_ratio,
        calmar_ratio=res.calmar_ratio,
        win_rate_pct=res.win_rate_pct,
        profit_factor=res.profit_factor,
        total_trades=res.total_trades,
        metrics_json=json.dumps(metrics),
        equity_curve_json=json.dumps(res.equity_curve),
        trades_json=json.dumps(res.trades),
    )
    db.add(run_row)
    await db.commit()
    await db.refresh(run_row)

    return {
        "id": run_row.id,
        "symbol": run_row.symbol,
        "timeframe": run_row.timeframe,
        "strategy_id": run_row.strategy_id,
        "params": merged_params,
        "initial_capital_usd": res.initial_capital_usd,
        "final_equity_usd": res.final_equity_usd,
        "total_return_pct": res.total_return_pct,
        "max_drawdown_pct": res.max_drawdown_pct,
        "sharpe_ratio": res.sharpe_ratio,
        "sortino_ratio": res.sortino_ratio,
        "calmar_ratio": res.calmar_ratio,
        "win_rate_pct": res.win_rate_pct,
        "profit_factor": res.profit_factor,
        "total_trades": res.total_trades,
        "metrics": metrics,
        "equity_curve": res.equity_curve,
        "trades": res.trades,
        "created_at": run_row.created_at,
    }


@router.get("/history")
async def list_backtests(
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(BacktestRun)
            .where(BacktestRun.user_id == user.id)
            .order_by(desc(BacktestRun.created_at))
            .limit(limit)
        )
    ).scalars().all()
    return {
        "runs": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "timeframe": r.timeframe,
                "strategy_id": r.strategy_id,
                "params": json.loads(r.params_json or "{}"),
                "initial_capital_usd": r.initial_capital_usd,
                "final_equity_usd": r.final_equity_usd,
                "total_return_pct": r.total_return_pct,
                "max_drawdown_pct": r.max_drawdown_pct,
                "sharpe_ratio": r.sharpe_ratio,
                "sortino_ratio": r.sortino_ratio,
                "calmar_ratio": r.calmar_ratio,
                "win_rate_pct": r.win_rate_pct,
                "profit_factor": r.profit_factor,
                "total_trades": r.total_trades,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.get("/{run_id}")
async def get_backtest_detail(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = (
        await db.execute(
            select(BacktestRun).where(BacktestRun.id == run_id, BacktestRun.user_id == user.id)
        )
    ).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Backtest run not found")
    return {
        "id": r.id,
        "symbol": r.symbol,
        "timeframe": r.timeframe,
        "strategy_id": r.strategy_id,
        "params": json.loads(r.params_json or "{}"),
        "initial_capital_usd": r.initial_capital_usd,
        "final_equity_usd": r.final_equity_usd,
        "total_return_pct": r.total_return_pct,
        "max_drawdown_pct": r.max_drawdown_pct,
        "sharpe_ratio": r.sharpe_ratio,
        "sortino_ratio": r.sortino_ratio,
        "calmar_ratio": r.calmar_ratio,
        "win_rate_pct": r.win_rate_pct,
        "profit_factor": r.profit_factor,
        "total_trades": r.total_trades,
        "metrics": json.loads(r.metrics_json or "{}"),
        "equity_curve": json.loads(r.equity_curve_json or "[]"),
        "trades": json.loads(r.trades_json or "[]"),
        "created_at": r.created_at,
    }
