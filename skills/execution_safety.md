# Skill: Execution Safety
id: execution_safety
version: 0.1.0
scope: execution-layer / post-signal
assets: [BTC, ETH]

---

## 1. Purpose

This skill governs **how orders are executed**, independent of strategy logic.
Its objective is to **minimize slippage, prevent execution-related losses**, and ensure
safe behavior during volatile, illiquid, or degraded market conditions.

This skill consumes the output of `market_risk_sentinel` and enforces
**order-type constraints, slippage caps, retries, and idempotent execution**.

---

## 2. Core Responsibilities

- Enforce execution rules based on current risk state
- Prevent duplicate or inconsistent orders
- Protect against slippage, spread widening, and partial fills
- Handle retries, timeouts, and exchange-side uncertainty
- Ensure positions are always reconcilable with exchange state

---

## 3. Inputs

### 3.1 From Market Risk Sentinel
- risk_state
- risk_multiplier
- order_policy
- mode
- reason_codes

### 3.2 Strategy Intent
- symbol
- side (long / short)
- desired_size (risk-adjusted)
- entry_type (entry / exit / reduce / hedge)
- urgency (normal / high)

### 3.3 Exchange State
- open_orders
- current_position
- best_bid / best_ask
- order_book_snapshot (optional)
- exchange_latency
- rate_limit_status

---

## 4. Execution Constraints

### 4.1 Order Type Policy

Derived strictly from `order_policy`:

- market_allowed = false → market orders forbidden
- limit_only = true → only limit or IOC allowed
- reduce_only = true → order size capped to current position
- new_entries = false → reject entry intents

---

## 5. Slippage & Spread Protection

### 5.1 Spread Checks (Pre-Trade)

Reject execution if:
- spread > rolling P99
- spread > MAX_SPREAD_BY_STATE

Default caps:
- NORMAL: 8 bps
- CAUTION: 4 bps
- RISK_OFF / EVENT: entry forbidden

### 5.2 Slippage Estimation

Estimate slippage as:
- |limit_price - mid| / mid

Reject if estimated slippage > MAX_SLIPPAGE_BY_STATE

---

## 6. Order Placement Logic

### 6.1 Preferred Order Types

- NORMAL:
  - limit preferred
  - market allowed only if urgency=high and slippage OK

- CAUTION:
  - limit-only
  - IOC allowed
  - no market orders

- RISK_OFF / EVENT:
  - reduce-only
  - limit-only

- FREEZE:
  - cancel all open orders
  - no new orders

---

## 7. Retry & Timeout Policy

- Each order has a unique `client_order_id`
- On timeout or unknown status:
  - query exchange for order state
  - retry only if idempotency confirmed

Retry limits:
- NORMAL: up to 3 retries
- CAUTION: up to 1 retry
- RISK_OFF+: no retries, manual reconciliation only

Backoff:
- exponential, capped

---

## 8. Partial Fills Handling

- Track filled_qty continuously
- If partial fill and market deteriorates:
  - cancel remainder
  - re-evaluate intent under new risk_state

Never "chase" fills in CAUTION or worse.

---

## 9. Position Reconciliation

On every execution cycle:
- reconcile local position vs exchange position
- reconcile open orders

If mismatch detected:
- halt new executions
- enter FREEZE via sentinel feedback

---

## 10. Failure Modes & Safeguards

Immediate FREEZE if:
- repeated order rejections
- exchange returns inconsistent state
- latency spikes beyond tolerance

All failures must emit structured logs.

---

## 11. Outputs

```json
{
  "execution_status": "ACCEPTED | REJECTED | PARTIAL | FILLED | CANCELLED",
  "filled_size": float,
  "avg_fill_price": float,
  "rejected_reason": "string | null",
  "client_order_id": "string"
}
```

---

## 12. Design Invariants

- Execution never overrides Sentinel permissions
- No duplicate or ambiguous orders
- Slippage is always bounded
- Reduce-only truly reduces exposure
- Safety > fill completeness

---

## 13. Expected Impact

- Lower effective slippage
- Fewer execution-induced losses
- Cleaner live vs backtest parity
- Safer behavior during spikes and outages

---

End of Skill

