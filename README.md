# MDCA-Alert — Modified Dollar-Cost Averaging Calculator & ETF Dip Alerts

**Live Interactive Calculator & Free Email Alerts:** [https://maxschwarzer8.github.io/MDCA-Alert/](https://maxschwarzer8.github.io/MDCA-Alert/)

MDCA-Alert is an open, rule-based **Modified Dollar-Cost Averaging ("Dip & Fill")** sizing engine and automated email alert service for ASX and global ETFs (`GHHF.AX`, `DHHF.AX`, `BGBL.AX`, `VAS.AX`, `VGS.AX`, `IVV.AX`, `NDQ.AX`, `SPY`, etc.).

Instead of buying the exact same dollar parcel every week regardless of market pullbacks—or using Value Averaging (which forces sales on green weeks and triggers Capital Gains Tax)—MDCA keeps a **buy-only floor at `1.0x`** and scales order size up during trailing 21-trading-day pullbacks, moderated by a **200-day Simple Moving Average (SMA) regime filter**.

---

## Sizing Formula

```text
multiplier = clamp(1.0 - A * r_21d, 1.0, 6.0)
order_size = min(max_cap, round(base_order * multiplier, 2))
