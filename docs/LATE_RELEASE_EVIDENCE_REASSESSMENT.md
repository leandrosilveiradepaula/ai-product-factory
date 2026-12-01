# Same-candidate late delivery evidence reassessment

Observed 2026-12-01, Dark Channel Studio journey 793436a9, run
cf2b1272, PR #11 SHA 4bcd7eb0. Preview passed, but release policy blocked
on missing migration_validation and rollback_analysis. The exact native
PR CI run 46706491449/job 142853949887 had already executed isolated
PostgreSQL 17 migration, tenant RLS, forced failure and forward recovery.
The operator-directed recovery recorded both real proofs and requeued only
the original Preview followup using the existing delivery RPC. Original
report and failure history were preserved. The normal worker then reached
awaiting_release, with product_complete=false / not_assessed. No merge,
hosted migration or model invocation was authorized.

## Permanent code-only correction

The schedule probe and Preview queue share one bounded read-only selector
for V2 release_policy_blocked with the exact observed late evidence
contract. It requires the latest proof of every missing technical check,
newer than the blocked report, matching the original run, DoD, candidate,
repository, PR and isolated-PG workflow/job evidence reference. It refuses
other blocker classes, unknown costs, stale proofs, changed policy/epoch,
paused projects, leased or superseded work, changed candidate/receipt,
non-main target, missing original browser or provider evidence, and
existing human gates. Initial supported evidence is
github_actions_exact_sha_isolated_postgresql with explicit false
production_migration_applied and release_authorized.

The standard trusted Preview worker selects the same run without directly
changing a blocked status or creating a new candidate. It rechecks the
open PR, native CI, branch and already existing journey Preview ref. No
ref creation or advancement, direct Vercel deployment, new Start or paid
model. It repeats normal browser verification on the same origin, then
rechecks the prior report and proof identity. Policy is evaluated using
the current authoritative facts, unchanged DoD version and real cost
inventory. A durable audit preserves the old report before replacement.
The regular finalizer alone moves to awaiting_release; human merge remains
the only production path. If it blocks again, the report timestamp stops
reusing older proofs. A new browser failure remains durable and prevents
automatic repeated late-evidence recovery. No unsupported route is enabled.

Operational health now recognizes the actual release_policy_blocked state
without misclassifying it as worker failure or weakening unknown-state
validation. No database schema, RPC, ACL, broker, production environment,
product requirement, model budget or pilot code change.

## Acceptance and limits

Run the complete native CI at the candidate SHA. Tests exercise late proof
identity, failure/expiry, epoch and lineage fences, pinned recheck, read-only
ref validation and shared scheduler wake. After human merge, inspect trusted
main normal scheduler and alert evidence. Do not manufacture a blocked
production run just to test this path. This does not automatically attest
unregistered CI jobs or certify the whole product. Automatic collection of
proofs for other CI contracts still needs an explicitly trusted evidence
contract; until then, missing checks remain blocked.
