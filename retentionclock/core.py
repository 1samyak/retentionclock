"""Pure, bounded retention-policy preview with auditable decision reasons."""
from datetime import datetime, timedelta
import re

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
MAX_ROWS = 10_000


def shape(value, fields):
    if type(value) is not dict or set(value) != set(fields.split()):
        raise ValueError("unexpected object fields")
    return value


def token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("invalid opaque identifier")
    return value


def instant(value):
    # Canonical UTC, seconds precision: no local-time/DST assumptions.
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        raise ValueError("timestamp must be UTC YYYY-MM-DDTHH:MM:SSZ")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise ValueError("invalid UTC timestamp") from None


def fmt(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def rows(value):
    if type(value) is not list or len(value) > MAX_ROWS:
        raise ValueError("invalid or oversized row array")
    return value


def interval(start, end):
    start = instant(start)
    end = None if end is None else instant(end)
    if end is not None and end <= start:
        raise ValueError("invalid half-open interval")
    return start, end


def evaluate(snapshot):
    """Return ordered decisions for caller-attested, immutable snapshot inputs.

    An eligible_preview is only a time-and-hold check in the supplied snapshot.
    """
    shape(snapshot, "as_of records policies holds hold_coverage")
    now = instant(snapshot["as_of"])
    policies = {}
    rule_ids = set()
    for raw in rows(snapshot["policies"]):
        p = shape(raw, "category rule_id version effective_from effective_until retention_days")
        cat, rid, ver = (token(p[k]) for k in ("category", "rule_id", "version"))
        ident = (rid, ver)
        if ident in rule_ids:
            raise ValueError("duplicate rule/version")
        rule_ids.add(ident)
        start, end = interval(p["effective_from"], p["effective_until"])
        days = p["retention_days"]
        if type(days) is not int or not 0 <= days <= 365_250:
            raise ValueError("retention_days must be an integer within bounds")
        policies.setdefault(cat, []).append((start, end, rid, ver, days))
    for group in policies.values():
        group.sort(key=lambda p: p[0])
        for left, right in zip(group, group[1:]):
            if left[1] is None or right[0] < left[1]:
                raise ValueError("overlapping category policies")

    records = {}
    for raw in rows(snapshot["records"]):
        r = shape(raw, "record_id category anchor_at")
        rid, cat = token(r["record_id"]), token(r["category"])
        if rid in records:
            raise ValueError("duplicate record")
        anchor = None if r["anchor_at"] is None else instant(r["anchor_at"])
        records[rid] = (cat, anchor)
    known = {}
    for raw in rows(snapshot["hold_coverage"]):
        c = shape(raw, "record_id snapshot_at complete")
        rid = token(c["record_id"])
        if rid not in records or rid in known or type(c["complete"]) is not bool:
            raise ValueError("invalid hold coverage")
        at = instant(c["snapshot_at"])
        if at > now:
            raise ValueError("future hold coverage")
        known[rid] = c["complete"] and at == now
    holds, hold_ids = {}, set()
    for raw in rows(snapshot["holds"]):
        h = shape(raw, "hold_id record_id effective_from effective_until")
        hid, rid = token(h["hold_id"]), token(h["record_id"])
        if hid in hold_ids or rid not in records:
            raise ValueError("invalid hold reference or duplicate hold")
        hold_ids.add(hid)
        start, end = interval(h["effective_from"], h["effective_until"])
        if start <= now and (end is None or now < end):
            holds.setdefault(rid, []).append(hid)

    active_rules = {cat: next((p for p in group if p[0] <= now and
                              (p[1] is None or now < p[1])), None)
                    for cat, group in policies.items()}
    decisions = []
    for rid, (cat, anchor) in records.items():
        rule = active_rules.get(cat)
        ids = sorted(holds.get(rid, []))
        out = {"record_id": rid, "category": cat,
               "active_hold_ids": ids, "hold_snapshot_complete": known.get(rid, False),
               "rule_id": None, "version": None, "retention_days": None,
               "anchor_at": fmt(anchor) if anchor is not None else None,
               "cutoff_at": None}
        if rule is not None:
            _, _, rule_id, ver, days = rule
            out.update(rule_id=rule_id, version=ver, retention_days=days)
        if rule is not None and anchor is not None and anchor <= now:
            try:
                cutoff = anchor + timedelta(days=days)
                out["cutoff_at"] = fmt(cutoff)
            except OverflowError:
                cutoff = None
        else:
            cutoff = None
        if ids:
            status, reason = "held", "active_hold"
        elif not known.get(rid, False):
            status, reason = "unknown", "missing_stale_or_incomplete_hold_snapshot"
        elif rule is None:
            status, reason = "unknown", "no_effective_policy"
        elif anchor is None:
            status, reason = "unknown", "missing_anchor"
        elif anchor > now:
            status, reason = "unknown", "future_anchor"
        elif cutoff is None:
            status, reason = "unknown", "cutoff_out_of_range"
        elif now < cutoff:
            status, reason = "retain", "before_cutoff"
        else:
            status, reason = "eligible_preview", "cutoff_reached_no_active_hold"
        out.update(status=status, reason=reason)
        decisions.append(out)
    return {"as_of": fmt(now), "mode": "dry_run_only", "deletion_authorized": False,
            "decisions": decisions}
