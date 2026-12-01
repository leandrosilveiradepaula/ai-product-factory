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
