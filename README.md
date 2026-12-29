# Retentionclock

A small offline retention-policy evaluator for governance developers. Given an opaque record inventory, dated policy versions, hold intervals and an independently supplied hold snapshot, it explains which records are still within their retention period and which might be candidates for human review. It has no delete command.

A hold wins, even when the retention clock expired. A missing or stale hold snapshot is not evidence that a record is unheld.

## Try it

Python 3.11+; no runtime dependencies.

```sh
python -m retentionclock examples/fictional-records.json
python -m unittest discover -s tests -v
```

Optional local installation: `python -m pip install .`, then `retentionclock examples/fictional-records.json`.

The fixture is entirely fictional. At 2027-01-01 00:00 UTC the new 30-day rule replaces the old 365-day rule. R1 reaches the cutoff exactly; R2 reaches it but is held; R3 has one second remaining; R4 has no current hold-coverage evidence.

| Record | Status | Why |
|---|---|---|
| R1 | eligible_preview | cutoff reached and complete snapshot shows no active hold |
| R2 | held | active H1 |
| R3 | retain | before cutoff |
| R4 | unknown | no complete current hold snapshot |

## Input contract

The example is the complete JSON schema. Everything must be supplied by the caller; there is no lookup service.

- `as_of`: exact UTC instant, YYYY-MM-DDTHH:MM:SSZ.
- `records`: unique opaque record ID, category, authoritative anchor instant (or null if unknown).
- `policies`: category, unique rule-ID/version pair, half-open effective interval, integer elapsed retention days. Null effective end means unbounded. Versions may not overlap within a category. Gaps yield unknown.
- `holds`: unique hold ID, existing record reference and half-open effective interval. Null effective end means no known release. Multiple active holds are allowed.
- `hold_coverage`: at most one row per record, exact snapshot timestamp and boolean completeness assertion. Only complete coverage at as-of qualifies. Future coverage is invalid. Known active holds take precedence even without complete coverage.

The one supported policy convention is **the version effective at the evaluation instant**, applied to an explicitly supplied anchor, not automatic grandfathering. One day means exactly 86,400 seconds; no calendar-year, local-date, business-day or end-of-month semantics. The cutoff equals anchor + elapsed days; eligibility begins at equality. The evaluator does not pick the legally appropriate anchor or resolve conflicting obligations.

Returns an ordered decision array with status, reason, rule ID/version, anchor, cutoff, hold IDs and completeness. Invalid input (including duplicate keys, unknown fields, overlapping schedules, orphan holds, invalid timestamps) stops the entire CLI invocation with exit 2 and no decision JSON. Exit 0 indicates valid evaluation, not eligibility. Use `retentionclock.evaluate(snapshot)` from Python if desired; invalid input raises ValueError.

## Boundaries

This is a v0.1 technical preview, not legal advice, a retention system, or compliance certification. All outputs carry `deletion_authorized: false`. No file removal, cloud adapter, database update, personal data, automatic hold discovery, clock reading, or regulatory rules. A caller must independently authenticate policy and hold evidence, verify exact scope, freshness and completeness, resolve other preservation obligations, and require human approval plus an atomic recheck before any separate destructive operation. A false completeness assertion can produce a misleading candidate. Do not treat absent data as proof. Avoid customer identifiers in examples; output repeats opaque IDs.

Apache-2.0 license.
