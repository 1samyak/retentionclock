# Security

Retentionclock is a local dry-run library and CLI, not a trusted deletion control. Feed it only synthetic or opaque identifiers. It limits CLI input to 4 MB and each row array to 10,000 records, rejects unknown object fields and duplicate keys, and avoids echoing invalid inputs in error messages. Decision output contains record and hold IDs, so handle it accordingly.

There is no authentication, integrity signature verification, network adapter, storage or atomic recheck. Caller-supplied coverage is an assertion, not independently verified evidence. Never wire an eligible_preview directly to deletion.

For a suspected vulnerability, use the repository's private vulnerability reporting feature if enabled. Do not post private records or credentials in public issue reports.
