# Skill: Regime Classifier
id: regime_classifier
version: 0.1.0
scope: market-structure / strategy-gating
assets: [BTC, ETH]

---

## 1. Purpose

This skill classifies the **current market regime** to prevent strategies from
operating outside their statistical edge.

It does **not generate signals**. It decides **which strategy families are allowed**
(trend-following, mean-reversion, breakout, no-trade) based on market structure.

The goal is to avoid:
- trend strategies bleeding in chop
- mean reversion strategies getting run over in expansion
- trading during squeeze or transition chaos

---

## 2. Core Responsibilities

- Classify regime using simple, interpretable metrics
- Detect transitions and unstable regimes
- Gate strategy families accordingly
- Provide regime confidence and stability flags

---

## 3. Inputs

### 3.1 Market Data (per asset)
- OHLCV (1m base, >= 500 candles)

Optional:
- order book imbalance
- CVD
- open interest

### 3.2 Context
- current risk_state (from market_risk_sentinel)
- active positions

---

## 4. Derived Metrics

### 4.1 Trend Strength
- MA_FAST = EMA(20)
- MA_SLOW = EMA(100)
- MA_SLOPE = slope(MA_SLOW, window=20)
- ADX_14

### 4.2 Range / Chop Detection
- RANGE_RATIO = ATR(14) / |MA_FAST - MA_SLOW|
- CHOP_INDEX = normalized range compression

### 4.3 Expansion / Squeeze
- BB_WIDTH = BollingerBandWidth(20)
- BB_EXPANSION = BB_WIDTH / median(BB_WIDTH_120)

### 4.4 Volatility Stability
- VOL_STABILITY = stdev(returns_1m, 20) / stdev(returns_1m, 120)

---

## 5. Regime States

1. TREND
2. RANGE
3. SQUEEZE
4. TRANSITION
5. UNSTABLE

Only one regime may be active at a time.

---

## 6. Classification Logic

### 6.1 TREND
Conditions:
- ADX_14 > 25
- |MA_FAST - MA_SLOW| increasing
- MA_SLOPE aligned with price direction

### 6.2 RANGE
Conditions:
- ADX_14 < 18
- RANGE_RATIO high
- BB_WIDTH below median

### 6.3 SQUEEZE
Conditions:
- BB_EXPANSION < 0.6
- volatility contracting

### 6.4 TRANSITION
Conditions:
- recent regime flip detected
- metrics disagree
- volatility expansion after squeeze

### 6.5 UNSTABLE
Conditions:
- risk_state >= CAUTION
- conflicting signals across timeframes

---

## 7. Hysteresis & Stability

- Regime must persist N bars (default 10) to be confirmed
- Regime flip allowed only after confirmation
- UNSTABLE overrides other regimes

---

## 8. Strategy Gating Rules

| Regime      | Allowed Strategies                  |
|------------|-------------------------------------|
| TREND      | Trend-following, Breakout            |
| RANGE      | Mean-reversion, Range scalping       |
| SQUEEZE    | No-trade (or small breakout probes)  |
| TRANSITION | A+ only, reduced size                |
| UNSTABLE   | No new entries                       |

---

## 9. Outputs

```json
{
  "regime": "TREND | RANGE | SQUEEZE | TRANSITION | UNSTABLE",
  "confidence": 0.0,
  "stable": true | false,
  "allowed_strategies": ["trend", "mean_reversion"],
  "reason_codes": ["ADX_LOW", "BB_COMPRESSION"]
}
```

---

## 10. Design Invariants

- Regime never overrides Sentinel risk_state
- UNSTABLE always blocks aggressive strategies
- Regime logic is interpretable (no black-box ML)
- Fewer regimes > overfitting

---

## 11. Expected Impact

- Higher strategy-level winrate
- Reduced whipsaw losses
- Cleaner separation of edges

---

End of Skill
