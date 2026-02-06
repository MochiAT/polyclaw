# Skill: Audit & Replay
id: audit_replay
version: 0.1.0
scope: observability / post-trade / diagnostics
assets: [BTC, ETH]

---

## 1. Purpose

This skill provides **full observability, auditability, and replayability** of all
trading decisions made by the system.

It answers critical questions:
- Why was a trade taken or rejected?
- Which skill blocked it?
- Did the block improve or hurt performance?
- What would have happened if a rule was disabled?

This skill is **non-trading** and never affects live execution.

---

## 2. Core Responsibilities

- Persist structured decision logs
- Reconstruct full decision chains (replay)
- Attribute outcomes to rules and skills
- Enable counterfactual analysis (what-if)
- Support systematic pruning of low-value rules

---

## 3. Inputs

### 3.1 Decision Events
Captured at every decision point:
- timestamp
- symbol
- strategy_id
- raw_signal (if any)
- orchestrator_decision (ACCEPT / REJECT)
- decision_trace

### 3.2 Skill Outputs (Snapshot)
- market_risk_sentinel output
- regime_classifier output
- portfolio_guardrails output
- execution_safety constraints

### 3.3 Trade Outcomes (Post-Factum)
- entry_price
- exit_price
- realized_pnl
- max_adverse_excursion (MAE)
- max_favorable_excursion (MFE)
- duration

---

## 4. Audit Record Schema

Each decision generates a single immutable record:

```json
{
  "timestamp": "2026-02-05T12:01:00Z",
  "symbol": "BTC",
  "strategy_id": "trend_v1",
  "decision": "REJECT",
  "blocked_by": "market_risk_sentinel",
  "risk_state": "EVENT",
  "regime": "TRANSITION",
  "portfolio_state": "REDUCE_RISK",
  "reason_codes": ["EVENT_VOL_SHOCK", "SPREAD_Z_EXTREME"],
  "raw_signal_strength": 0.82
}
```

Records must be **append-only**.

---

## 5. Replay Engine

The replay engine reprocesses historical market data through:
- Market Risk Sentinel
- Regime Classifier
- Portfolio Guardrails
- Strategy Orchestrator

Using **identical logic** but with configurable rule toggles.

Capabilities:
- Full deterministic replay
- Step-by-step inspection
- Rule enable/disable
- Threshold modification

---

## 6. Counterfactual Analysis

For each rejected trade, compute:
- PnL if executed
- MAE / MFE
- Slippage-adjusted outcome

Aggregate by:
- blocking rule
- risk_state
- regime
- time of day

This identifies:
- rules that save capital
- rules that block profitable trades

---

## 7. Rule Contribution Metrics

For each rule / reason code:

- Trades Blocked
- Avg Blocked Trade PnL
- Tail Loss Prevented (95th percentile)
- Opportunity Cost (missed profit)
- Net Contribution = prevented_loss - missed_profit

Rules with negative net contribution are candidates for removal or softening.

---

## 8. Visual Diagnostics (Optional)

Recommended outputs:
- Equity curve with blocks annotated
- Histogram of blocked vs taken trades
- Heatmap of blocks by hour/day
- Waterfall of rule contributions

---

## 9. Design Invariants

- Audit logic never mutates trading behavior
- Replay uses exact same decision logic
- All decisions are explainable post-hoc
- No silent blocks allowed

---

## 10. Expected Impact

- Evidence-based rule tuning
- Removal of superstition and overfitting
- Faster iteration cycles
- Higher real-world winrate

---

End of Skill

