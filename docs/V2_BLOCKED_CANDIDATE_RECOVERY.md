# V2 blocked release candidate recovery

The Studio journey was preview_verified on 2e4d5e42 while PR 8 advanced to fef6a8f9, and main advanced via human-merged PR 9. Existing recovery rejects factory/journey-*; reusing old approval would be incorrect.

This change admits only a still-open main-target PR, same journey/run/change-set, no release gate or merge receipt, unchanged running epoch and policy digest, GitHub ancestry from the prior candidate and current main, and native exact-SHA CI. The privileged transaction verifies original PR issuance and prior reconciliation, preserves historical evidence, clears only the obsolete current journey candidate binding, returns the same run to ci_pending and appends an audit event. No Start, model, merge, deploy or production release. Fresh browser proof is candidate-bound even if a Vercel URL is reused. CI, specialists, DoD and browser evidence must be collected on the new candidate.

The proposed SQL is staged under supabase/candidates until the official CLI generates the versioned migration filename. Never execute against a hosted database before human migration approval and isolated QA. No Studio ref is moved by this change.
