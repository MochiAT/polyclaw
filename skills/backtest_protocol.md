# Skill: Backtest Protocol
id: backtest_protocol
version: 0.1.0
scope: research / validation / governance
assets: [BTC, ETH]

---

## 1. Purpose

This document defines a **strict backtesting and validation protocol** for the trading system.

Its goal is to ensure that every skill:
- contributes measurable edge,
- does not introduce hidden bias,
- behaves consistently between backtest and live trading.

This protocol exists to **prevent false confidence** and overfitting.

---

## 2. Core Principles

- No monolithic backtests
- Each skill must justify its existence
- Blocked trades are as important as executed trades
- Stability > peak performance
- Live parity is mandatory

---

## 3. Backtest Modes

### 3.1 Baseline Strategy Test

Purpose:
- Measure raw strategy expectancy without protections

Configuration:
- Disable all skills except execution primitives
- Fixed risk per trade
- Full signal execution

Metrics:
- Winrate
- Expectancy
- Max Drawdown
- Trade count

---

### 3.2 Incremental Skill Injection

Purpose:
- Measure marginal contribution of each skill

Procedure:
1. Baseline
2. + Market Risk Sentinel
3. + Execution Safety
4. + Regime Classifier
5. + Portfolio Guardrails
6. + Strategy Orchestrator

Only one skill added per iteration.

Metrics (delta vs previous):
- Δ Max Drawdown
- Δ Sharpe / Sortino
- Δ Winrate
- Δ Trade Count

---

## 4. Blocked Trade Analysis

For every rejected trade:
- record hypothetical PnL
- compute MAE / MFE
- include slippage-adjusted estimates

Aggregate by:
- blocking skill
- reason code
- regime

Objective:
- identify rules with negative net contribution

---

## 5. Counterfactual Testing

For each major rule:
- soften threshold (+10%, +20%)
- harden threshold (-10%, -20%)

Observe:
- sensitivity of drawdown
- sensitivity of winrate

Rules with high sensitivity are flagged as fragile.

---

## 6. Walk-Forward Validation

Procedure:
- Split data into rolling windows
- Calibrate thresholds only on past window
- Test on next unseen window

Mandatory for:
- percentile-based thresholds
- volatility filters

---

## 7. Regime Coverage Tests

Ensure backtest includes:
- trending periods
- ranging markets
- high volatility events
- low liquidity hours

Report performance by regime.

---

## 8. Live Parity Checklist

Before deployment, confirm:
- Same data resolution
- Same execution constraints
- Same slippage model
- Same cooldown logic
- Same ordering of skill precedence

Any mismatch invalidates results.

---

## 9. Governance Rules

- No rule may be added without a backtest delta
- No rule may be kept if net contribution < 0
- All changes must be logged and reproducible

---

## 10. Expected Outcomes

- Fewer but more reliable strategies
- Stable equity curves
- Faster iteration cycles
- Confidence grounded in data

---

End of Skill

