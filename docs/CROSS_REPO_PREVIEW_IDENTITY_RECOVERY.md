# Cross-repo Preview identity and root-page HTTP 503 recovery

Observed 2026-12-01: Factory merge 4fce4349, cross-repo run 46735915943,
child 46735964576. The V2 resolver found the provider-owned Preview
for Dark Channel Studio PR #11, candidate 4bcd7eb0. The first-party
browser received HTTP 200 and title Dark Channel Studio, with page_load,
http_status and body_visible checks. It failed because the shared child
still expected AI Product Factory. This is neither a browser PASS nor
authorization to recover or release the original delivery.

The parent derives the required title from the same unique active Control
Plane project as the heading, not from caller text, passes it to the
correlated child, and revalidates title policy before persisting success.
The child retains the fixed Console title on Console hosts and requires
explicit title and correlation on the existing owner's Preview namespace.
No OIDC permissions, cross-repo credentials, or header scope are broadened.
A direct child invocation cannot persist a candidate snapshot or release.

A successful independent browser check is separate from the original
run's recovery. The terminal root page-load HTTP 503 is outside existing
session, OIDC-origin and feedback recovery RPCs. The dispatcher reports
this precise blocked reason, without relabeling evidence. After verified
same-SHA browser proof, explicitly authorized bounded original-run recovery
must verify active V2 binding, current generation, exact PR, CI,
specialists, newer independent browser witness and original
deployment/failure; preserve previous evaluations and only resume normal
delivery. Do not directly set browser_verified, awaiting_release or
completed. No new Start or production migration is made. Studio
functional obligations in original issue #10 remain blocking release.

Unit tests check title policy, forbidden Console override, origin scope,
malformed inputs and correlation. Existing V2 provider/epoch tests remain
mandatory. After human merge, run the actual trusted cross-repo browser
verifier and inspect the durable snapshot.


## Bounded operator recovery, without a schema change

The candidate includes scripts/recover_v2_preview_page_load_503.sql and its
actual disposable PostgreSQL QA. The transaction is not installed as an RPC
and cannot be called by the scheduler. It admits only the original failed
V2 run, with exact original failure, current active binding, PR, SHA, epoch,
specialists and CI plus a fresh independent browser snapshot carrying the
verified V2 delivery and provider lineage. The browser proof must be newer
than the original failure, no more than 30 minutes old, and the external
GitHub/Vercel witness must have been checked in the last ten minutes.

Operator procedure after human merge and QA success:
1. Verify actual current PR, GitHub native CI, Vercel provider target and
   independent trusted workflow/child job and snapshot. No fabricated
   receipts, provider status-only evidence, or release inference.
2. Build a request with mode=preflight, project_id, journey_id,
   change_set_id, run_id, candidate_commit, pr_number, preview_url,
   execution_generation, snapshot_id, verifier_factory_commit, and
   verified_github {repository, head_sha, head_ref, base_ref, pr_number,
   pr_state, draft, merged, vercel_state, provider_target_url, checked_at}.
3. Execute the reviewed SQL body inside one transaction with the existing
   service_role, using SELECT set_config('factory.preview_503.request',
   request_json, true) before it and SELECT
   current_setting('factory.preview_503.receipt')::jsonb after it.
   Preflight must report eligible and writes=0.
4. Obtain specific human authorization for this original-run recovery and
   record a real durable approval comment on the Factory incident issue.
   Reverify the live provider/PR, proof freshness and same lineage. Repeat
   the exact transaction in mode=execute with the real approval_ref.
   A reference is an audit pointer, not a substitute for authentic approval.
5. Require receipt preview_ready, writes=3, release_authorized=false and
   read back original failed evaluation, unchanged Change Set, original
   task/run, and single audit event. Then normal Preview worker revalidates.
   Do not Start, replay Product Stage, create a new candidate or merge.

If no independent V2 lineage was recorded (for example, legacy check-only
provider resolution), recovery fails closed. The new operator path is
intentionally limited to the exact authenticated bot+status V2 witness.
No hosted migration, role grant, model call or production change is
performed by this PR. Remaining product requirements are still not accepted.
