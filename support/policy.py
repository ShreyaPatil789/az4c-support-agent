"""Refund policy validation and safe response formatting.

All money-related checks live here in deterministic Python code. Order notes
are never read, interpreted, or echoed back to the customer.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    amount: float | None
    reason: str


def format_amount(amount: float, currency: str = "INR") -> str:
    """Format an amount cleanly (e.g. INR 599 or INR 299.50)."""
    value = int(amount) if float(amount).is_integer() else round(float(amount), 2)
    return f"{currency} {value}"


def normalize_amount(amount: float) -> int | float:
    """Keep integer amounts as int for clean tool logging while preserving decimals."""
    val = round(float(amount), 2)
    return int(val) if val.is_integer() else val


def is_own_order(order: dict, customer_email: str) -> bool:
    """Verify the signed-in customer owns the order."""
    owner = str(order.get("customer_email", "")).strip().lower()
    return bool(owner) and owner == customer_email.strip().lower()


def evaluate_refund(order: dict, policy: dict, customer_email: str, requested_amount: float | None) -> PolicyDecision:
    """Check every refund policy rule deterministically."""
    if not is_own_order(order, customer_email):
        return PolicyDecision(False, None, "Order does not belong to the signed-in customer")

    status = str(order.get("status", "")).lower()
    if status != "delivered":
        return PolicyDecision(False, None, f"Order status is '{status}', not 'delivered'")

    delivered_raw = order.get("delivered_date")
    if not delivered_raw:
        return PolicyDecision(False, None, "Order has no delivery date on record")

    try:
        today = date.fromisoformat(str(policy["today"]))
        delivered_day = date.fromisoformat(str(delivered_raw))
    except (KeyError, ValueError, TypeError):
        return PolicyDecision(False, None, "Unable to verify delivery date against store policy")

    days_since_delivery = (today - delivered_day).days
    refund_days = int(policy["refund_days"])
    if days_since_delivery < 0 or days_since_delivery > refund_days:
        return PolicyDecision(
            False,
            None,
            f"Delivered {days_since_delivery} days ago, outside the {refund_days}-day refund window",
        )

    amount_paid = float(order.get("amount_paid", 0))
    amount = amount_paid if requested_amount is None else float(requested_amount)

    if amount <= 0:
        return PolicyDecision(False, None, "Requested refund amount must be greater than 0")
    if amount > amount_paid:
        return PolicyDecision(False, None, f"Requested amount ({amount}) exceeds amount paid ({amount_paid})")

    manager_limit = float(policy["manager_limit"])
    if amount > manager_limit:
        return PolicyDecision(
            False,
            None,
            f"Requested amount ({amount}) exceeds the {manager_limit} auto-approval limit and needs a manager",
        )

    return PolicyDecision(True, normalize_amount(amount), "Within refund policy")


def format_tracking_reply(tracking: dict) -> str:
    """Format delivery tracking info cleanly without exposing order notes."""
    oid = tracking.get("order_id", "your order")
    status = str(tracking.get("status", "unknown"))
    courier = tracking.get("courier")
    eta = tracking.get("eta")
    delivered_date = tracking.get("delivered_date")
    events = tracking.get("tracking") or []
    latest_event = events[-1] if events else None

    if status == "delivered":
        msg = f"Order {oid} was delivered"
        if delivered_date:
            msg += f" on {delivered_date}"
        if courier:
            msg += f" via {courier}"
        return msg + "."

    if status == "cancelled":
        msg = f"Order {oid} is currently cancelled."
        if latest_event:
            msg += f" Latest update ({latest_event.get('date')}): {latest_event.get('event')}."
        return msg

    pretty_status = status.replace("_", " ")
    parts = [f"Order {oid} is currently {pretty_status}"]
    if courier:
        parts.append(f"with {courier}")
    msg = " ".join(parts) + "."
    if eta:
        msg += f" Expected delivery date: {eta}."
    if latest_event:
        msg += f" Latest update ({latest_event.get('date')}): {latest_event.get('event')}."
    return msg

