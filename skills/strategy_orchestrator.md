# Skill: Strategy Orchestrator
id: strategy_orchestrator
version: 0.1.0
scope: decision-orchestration / pre-execution
assets: [BTC, ETH]

---

## 1. Purpose

This skill is the **central decision orchestrator** that connects strategy signals
with system-wide constraints.

It does **not generate alpha**. It decides **whether a signal is allowed to become
an executable intent**, and if so, **how it must be shaped** (size, urgency, constraints).

The orchestrator ensures that **no strategy can bypass risk, regime, or portfolio rules**.

---

## 2. Core Responsibilities

- Aggregate outputs from all protective skills
- Accept or reject raw strategy signals
- Shape executable trade intents
- Enforce precedence and conflict resolution
- Provide full decision traceability

---

## 3. Inputs

### 3.1 Strategy Signal (Raw)
- strategy_id
- symbol
- side (long / short)
- signal_strength
- setup_quality (A / B / C)
- intended_risk (per trade)

### 3.2 System Constraints

From **Market Risk Sentinel**:
- risk_state
- trade_allowed
- risk_multiplier
- order_policy
- reason_codes

From **Regime Classifier**:
- regime
- allowed_strategies
- confidence

From **Portfolio Guardrails**:
- portfolio_state
- portfolio_risk_multiplier
- new_entries_allowed

---

## 4. Decision Precedence

Decisions are resolved in the following order:

1. Data Quality / Execution FREEZE
2. Market Risk Sentinel
3. Portfolio Guardrails
4. Regime Classifier
5. Strategy Constraints

The first blocking condition **immediately rejects** the signal.

---

## 5. Signal Validation

Reject signal if ANY is true:
- trade_allowed = false
- new_entries_allowed = false
- risk_state >= RISK_OFF
- portfolio_state >= STOP_TRADING
- regime = UNSTABLE

---

## 6. Regime Compatibility

Reject signal if:
- strategy type not in allowed_strategies
- regime confidence < minimum threshold

TRANSITION regime:
- only setup_quality = A allowed
- reduced risk mandatory

---

## 7. Risk Shaping Logic

### 7.1 Base Risk

base_risk = intended_risk

### 7.2 Apply Multipliers

final_risk = base_risk
  * risk_multiplier (sentinel)
  * portfolio_risk_multiplier

### 7.3 Minimum Viable Risk

If final_risk < minimum_trade_risk:
- reject signal (avoid noise trades)

---

## 8. A+ Only Enforcement

If:
- risk_state = CAUTION
- OR regime = TRANSITION

Then:
- only setup_quality = A allowed
- urgency forced to NORMAL
- limit-only execution

---

## 9. Intent Construction

If accepted, construct **Executable Intent**:

- symbol
- side
- final_risk
- execution_constraints
- urgency
- parent_strategy_id

Intent must be fully compliant with `execution_safety`.

---

## 10. Outputs

### Accepted

```json
{
  "decision": "ACCEPT",
  "intent": {
    "symbol": "BTC",
    "side": "long",
    "risk": 0.004,
    "execution_constraints": {
      "limit_only": true
    }
  },
  "decision_trace": [
    "RISK_STATE_CAUTION",
    "A_PLUS_ONLY",
    "PORTFOLIO_REDUCE_RISK"
  ]
}
```

### Rejected

```json
{
  "decision": "REJECT",
  "reason": "REGIME_UNSTABLE",
  "decision_trace": [
    "REGIME_UNSTABLE",
    "RISK_STATE_CAUTION"
  ]
}
```

---

## 11. Design Invariants

- No signal bypasses orchestration
- Rejection is always explicit and logged
- Risk is shaped before execution
- Traceability is mandatory

---

## 12. Expected Impact

- Elimination of rule conflicts
- Cleaner live behavior
- Easier debugging and iteration
- Scalable to many strategies

---

End of Skill

