# Skill: Market Risk Sentinel
id: market_risk_sentinel
version: 0.2.0
scope: pre-trade / global-gate
assets: [BTC, ETH]

---

## 1. Purpose

This skill acts as a **mandatory pre-trade risk gate** for all BTC and ETH trading actions.
Its objective is to **protect realized profits** by detecting abnormal market conditions
(manipulation, volatility shocks, news-like regimes, liquidity degradation, data issues)
and dynamically restricting or disabling trading activity.

The skill prioritizes **capital preservation over trade frequency**, while preserving
edge via a controlled **A+ only mode** during uncertain regimes.

---

## 2. Core Responsibilities

- Classify market state into discrete **Risk States**
- Enforce **trade permission**, **risk scaling**, and **execution policies**
- Apply **cooldowns and hysteresis** to prevent state flapping
- Provide **typed reason codes** for downstream logic and post-analysis
- Act as a **single source of truth** for “should we trade now?”

---

## 3. Inputs

### 3.1 Market Data (per asset)
Required (1m base resolution):
- OHLCV (>= 300 candles)
- best_bid, best_ask
- last_price

Optional:
- order book depth
- open interest
- funding rate
- CVD

### 3.2 Account State
- equity_current
- equity_peak_today
- open_positions (per asset)
- intraday_pnl
- trades_last_15m

### 3.3 Derived Rolling Statistics
Maintained internally (rolling window, default 7–30 days):
- ATRpct distribution
- realized volatility distribution
- spread distribution
- return distribution

---

## 4. Derived Metrics

### 4.1 Volatility & Shock
- ATRpct_1m = ATR(14) / price
- RV_5m = stdev(returns_1m, 5)
- RV_60m = stdev(returns_1m, 60)
- VOL_RATIO = RV_5m / max(RV_60m, eps)

### 4.2 Returns
- RET_1m = |close/open - 1|
- RET_5m = |close_now / close_5m_ago - 1|

### 4.3 Microstructure
- SPREADpct = (ask - bid) / mid
- SPREAD_Z = robust_zscore(SPREADpct, window=60m)
- GAP_FLAG = |open_now - close_prev| / close_prev

### 4.4 Wick / Stop-Hunt Proxy
- WICK_RATIO_1m = (high - low) / max(|close - open|, tick)
- WICK_CLUSTER_15m = count(WICK_RATIO_1m > P95_wick)

### 4.5 Account Risk
- DD_DAY = (equity_peak_today - equity_current) / equity_peak_today
- TRADE_RATE_15m

---

## 5. Data Quality Gate (Hard Stop)

If ANY of the following is true, trigger `FREEZE` immediately:

- bid >= ask
- timestamps out of order
- missing candles
- spread > rolling P99.9
- feed latency above tolerance
- repeated exchange errors

This gate **overrides all other logic**.

---

## 6. Risk States

Ordered by severity (highest wins):

1. FREEZE
2. EVENT
3. RISK_OFF
4. CAUTION
5. NORMAL

State transitions require **hysteresis + persistence**.

---

## 7. Adaptive Thresholds (Percentile-Based)

All thresholds use rolling distributions unless stated otherwise.

### 7.1 Spread
- CAUTION: SPREADpct > P95 OR SPREAD_Z > 3
- RISK_OFF: SPREADpct > P99 OR SPREAD_Z > 5
- EVENT: SPREAD_Z > 6 AND shock present

### 7.2 Volatility / Shock
- CAUTION: VOL_RATIO > P90
- RISK_OFF: VOL_RATIO > P97
- EVENT: RET_5m > P99 AND (SPREAD_Z > 3 OR GAP_FLAG > P99)

### 7.3 Wick Manipulation
- CAUTION: WICK_CLUSTER_15m >= 4
- RISK_OFF: WICK_CLUSTER_15m >= 7
- EVENT: WICK_CLUSTER + spread anomaly

### 7.4 Account Path Risk
- CAUTION: DD_DAY >= 2%
- RISK_OFF: DD_DAY >= 4% AND loss acceleration present
- FREEZE: DD_DAY >= 6%

---

## 8. News vs Trend Disambiguation

EVENT is **NOT** triggered by large returns alone.

EVENT requires:
- return or volatility extreme
- microstructure degradation (spread, gaps, wick chaos)

If:
- returns large
- spread stable
- candles directional with low wick ratio

→ classify as **CAUTION**, not EVENT.

---

## 9. Hysteresis & Persistence Rules

- State escalation: immediate when threshold crossed
- State de-escalation:
  - requires N consecutive checks (default 5)
  - AND cooldown elapsed

Cooldowns:
- RISK_OFF → lower: 15 minutes
- EVENT → lower: 45–90 minutes
- FREEZE → lower: data quality restored for 10 checks

---

## 10. Cross-Asset Contagion (BTC → ETH)

Reason codes are typed:
- MARKET_WIDE
- VENUE_LOCAL
- ACCOUNT

Rules:
- BTC EVENT or FREEZE → ETH inherits same state
- BTC RISK_OFF (MARKET_WIDE) → ETH RISK_OFF
- BTC RISK_OFF (VENUE_LOCAL) → ETH CAUTION only

---

## 11. Outputs (Contract)

```json
{
  "risk_state": "NORMAL | CAUTION | RISK_OFF | EVENT | FREEZE",
  "trade_allowed": true | false,
  "risk_multiplier": float,
  "order_policy": {
    "new_entries": true | false,
    "reduce_only": true | false,
    "limit_only": true | false,
    "market_allowed": true | false
  },
  "mode": "NORMAL | A_PLUS_ONLY",
  "cooldown_until": "timestamp | null",
  "reason_codes": [
    {
      "code": "EVENT_VOL_SHOCK",
      "type": "MARKET_WIDE"
    }
  ]
}
```

---

## 12. State Policies

### NORMAL
- trade_allowed: true
- risk_multiplier: 1.0
- market orders allowed

### CAUTION
- trade_allowed: true
- risk_multiplier: 0.25–0.5
- limit-only
- mode: A_PLUS_ONLY

### RISK_OFF
- trade_allowed: false (new entries)
- reduce-only allowed
- risk_multiplier: 0.0

### EVENT
- same as RISK_OFF
- extended cooldown

### FREEZE
- cancel all
- reduce-only
- manual or automatic recovery only

---

## 13. Design Invariants

- Never downgrade risk state without persistence + cooldown
- EVENT requires ≥2 independent anomaly dimensions
- FREEZE bypasses all strategy logic
- ETH never trades aggressively when BTC is unstable
- Protection > frequency

---

## 14. Expected Impact

- Reduced max drawdown
- Lower left-tail risk
- Slight reduction in trade count
- Higher real (post-slippage, post-news) winrate

---

End of Skill

