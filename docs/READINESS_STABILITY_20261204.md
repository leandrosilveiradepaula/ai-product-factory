# Stabilize exact-source readiness proof — 04 December 2026

## Evidence and scope

Main `9bec84d54cd5…` and the native worker are synchronized. PR #1680's broker and migrations were separately authorized and are already deployed. QA TLS and authority are live. Do not reinstall, replay migrations, start or edit a pilot, enable visual egress or invoke paid models.

The last persisted 19/19 certificate is on `a18f41c116ff…`; there is no certificate for current main. Compare independent read-only receipts on main: run 47361345535 attempt 1 (artifact 15854422017, 12/19), attempt 2 (15856530102, 7/19); scheduled fresh observer 47388045603 (15868658270, 14/19). The latter recovered scheduler/operations and first-attempt-only proofs. All persistence attempts failed closed. These are not scores of product quality.

### Three diagnosed defects

1. The human-merged #1680 scanner changed exactly three reviewed fixture pin lines: the PEM format header moved from line 142 to 143, and two test UUID findings share a new file blob. The verifier still pinned the old complete-tree scanner and old finding line. The other four scanner/workflow blobs are byte-identical. Actual scanner receipt 15852421120: eight known findings, zero unreviewed findings, archive digest independently verified, full committed tree 1419 files; dependency audit 47354772193 passed. This is not evidence of a real private key exposure. Pin the exact reviewed file blobs, not a future merge SHA (self-referential), and require CI to match scanner bytes, fixture file blobs and both receipt inventories **before** any future merge. Do not accept arbitrary scanner source or fixtures.
2. B4 old greenfield witness 44088733294/source `b773d0869354…` remains an ancestor: GitHub exact compare to old main has ahead=232, to current main ahead=304, behind=0, base and merge-base equal the witness in both. The arbitrary 300 commit age limit rejected an otherwise valid historical proof. Bound API pagination and require exact base, merge base, ahead/behind and total-count agreement instead. Keep all existing product-specific non-runtime file comparison, original recovery, exact candidate quality, human release and operations proofs. An incomplete retired Service Desk candidate must not obscure the precise ancestry diagnostic. No historical database row changed.
3. Existing source-verifiers require observer run_attempt=1. Repeating the failed job produced 7/19, not a newly eligible observer. Both CLI entrypoints now reject retries up front with a fixed diagnostic; a fresh independently admitted scheduled event is required. No relaxation of first-attempt requirements, no fake evidence or PASS.

## Acceptance

Native exact-candidate CI must pass, including the scanner/fixture byte contract and regressions for 304/10000 commit ancestry, wrong merge base, diverged histories, count mismatch, and early retry denial. No Console change, so Preview not applicable. Merge only by owner. Revalidate the exact merged SHA using the existing fresh post-CI / attested scheduler path and check all nineteen persisted independent claims. The target is recovering five still missing/partial criteria (security chain and both B4 criteria); **not** claiming that they pass before live re-verification. Do not restart the existing Dark Planner journey or broaden its scope. UX/UI real QA adapter and egress approval remain separate.
