# Skill: Portfolio Guardrails
id: portfolio_guardrails
version: 0.1.0
scope: portfolio-risk / capital-protection
assets: [BTC, ETH]

---

## 1. Purpose

This skill enforces **portfolio-level risk limits** that override individual strategies.
Its objective is to **prevent ruin, control drawdowns**, and stop the system from
self-destructing during bad streaks, regime misclassification, or correlated losses.

This skill is the **last defensive layer** before capital loss becomes irrecoverable.

---

## 2. Core Responsibilities

- Enforce daily and rolling drawdown limits
- Cap aggregate exposure across BTC and ETH
- Control risk per trade at portfolio level
- Trigger system-wide cooldowns and kill switches
- Provide clear stop / resume conditions

---

## 3. Inputs

### 3.1 Account State
- equity_current
- equity_peak_all_time
- equity_peak_today
- realized_pnl_today
- unrealized_pnl

### 3.2 Exposure State
- open_positions (per asset)
- notional_exposure (per asset)
- risk_exposure (per asset, ATR-based)

### 3.3 Context
- risk_state (from market_risk_sentinel)
- regime (from regime_classifier)
- execution_status (recent)

---

## 4. Derived Metrics

### 4.1 Drawdowns
- DD_DAY = (equity_peak_today - equity_current) / equity_peak_today
- DD_AT = (equity_peak_all_time - equity_current) / equity_peak_all_time

### 4.2 Exposure
- TOTAL_NOTIONAL = sum(|position_notional|)
- TOTAL_RISK = sum(position_risk_units)
- CORRELATED_EXPOSURE = BTC_risk + ETH_risk

### 4.3 Loss Velocity
- LOSS_RATE = realized_loss_last_N_trades / N
- LOSS_TIME = realized_loss_last_X_minutes / X

---

## 5. Guardrail Levels

Guardrails escalate by severity. Highest severity always wins.

Levels:
1. FREEZE_PORTFOLIO
2. STOP_TRADING
3. REDUCE_RISK
4. NORMAL

---

## 6. Guardrail Triggers

### 6.1 Daily Drawdown
- REDUCE_RISK: DD_DAY >= 2%
- STOP_TRADING: DD_DAY >= 4%
- FREEZE_PORTFOLIO: DD_DAY >= 6%

### 6.2 All-Time Drawdown
- STOP_TRADING: DD_AT >= 12%
- FREEZE_PORTFOLIO: DD_AT >= 18%

### 6.3 Correlated Exposure
- REDUCE_RISK: CORRELATED_EXPOSURE >= 1.5x baseline
- STOP_TRADING: CORRELATED_EXPOSURE >= 2.0x baseline

### 6.4 Loss Velocity
- REDUCE_RISK: LOSS_RATE exceeds rolling P90
- STOP_TRADING: LOSS_RATE exceeds rolling P97

---

## 7. Actions by Level

### NORMAL
- Trading allowed
- Portfolio risk multiplier = 1.0

### REDUCE_RISK
- Trading allowed
- Portfolio risk multiplier = 0.5
- New positions capped

### STOP_TRADING
- No new entries
- Reduce-only allowed
- Mandatory cooldown

### FREEZE_PORTFOLIO
- Cancel all open orders
- Reduce-only
- Manual or rule-based recovery only

---

## 8. Cooldowns & Recovery

- STOP_TRADING cooldown: 24 hours OR new trading day
- FREEZE_PORTFOLIO recovery:
  - equity stabilizes for N checks
  - DD metrics below REDUCE_RISK thresholds

No immediate re-entry allowed after freeze.

---

## 9. Cross-Skill Precedence

Priority order:
1. Data Quality / Execution FREEZE
2. Market Risk Sentinel
3. Portfolio Guardrails
4. Regime Classifier
5. Strategy Logic

Guardrails may override strategy even if market conditions look favorable.

---

## 10. Outputs

```json
{
  "portfolio_state": "NORMAL | REDUCE_RISK | STOP_TRADING | FREEZE_PORTFOLIO",
  "portfolio_risk_multiplier": float,
  "new_entries_allowed": true | false,
  "reduce_only": true | false,
  "cooldown_until": "timestamp | null",
  "reason_codes": ["DD_DAY", "CORRELATED_EXPOSURE"]
}
```

---

## 11. Design Invariants

- Portfolio safety overrides individual strategies
- Drawdown protection is non-negotiable
- Correlated losses treated as single risk
- Recovery is slower than shutdown

---

## 12. Expected Impact

- Survival through long losing streaks
- Controlled equity curves
- Lower probability of ruin

---

End of Skill
