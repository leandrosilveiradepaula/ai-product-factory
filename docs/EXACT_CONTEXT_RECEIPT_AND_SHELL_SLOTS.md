# Exact context receipt and shell-slot regression

## Real failure

Studio PR #11, candidate 527a4d83a5698ce6195bee909af17b0d472a8fc8,
wave14 run 541a8341-6566-44b5-8dde-6f7fdc5ec98e.
[Native worker 46799621676/job 143182812058](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/46799621676/job/143182812058)
checked out Factory 67cf42e49bbe41ef79078e514c8e4c3dbb305105.
It blocked with "exact-anchor edit is missing, ambiguous or unchanged".
No output commit. Ledger recorded USD 0.141906.

The durable packet cf28842b-6bf1-430c-9504-7c1fe1d18c4a had four
exact writable paths, but scripts/verify_migration_forward_recovery.sh
was missing. This is explained by the exact-target selection suffix
allowlist: .sh was excluded even for an explicitly named existing file.
Because the file was neither in the snapshot nor a verified new path,
the producer could not use its existing pinned file-slot contract and
instead selected text-anchor edits. The two declared historical migration
dependencies were also recorded as incomplete excerpts despite the exact
objective having the declarations. We do not attribute that divergence
to an old checkout or assert a cause that has not been proven.

## Correction and acceptance

Include existing explicitly scoped shell files in required context, without
expanding optional discovery, write permissions or executing the file.
Read declarations from both persisted description and effective
implementation_description. Independently enforce the declaration at the
final context packet boundary, with exact base and SHA-256/byte-count
receipts for complete, disjoint, non-redacted sources. The paid producer
rechecks the receipt against the original durable packet and rejects
incomplete contract/shell lanes rather than silently choosing text anchors.
The original snapshot is not edited. No extra model attempt, new service,
schema, broader credentials or production action.

Regression tests reproduce the four actual write paths and both historical
read-only dependencies with synthetic representative content. They require
a complete packet, exact slot schema, deterministic edit of the recovery
script, and no model invocation if any contract, shell, receipt or exact
slot is absent, changed or incomplete. Full native CI remains required.

After human merge, the same original work unit may be resumed only after
the current Factory revision and the actual full-context receipt are
verified. The pilot PostgreSQL and JavaScript native failures remain
unresolved until a new candidate passes native CI. Do not fabricate a
candidate, apply hosted migration or advance HTTP past its existing hold.
