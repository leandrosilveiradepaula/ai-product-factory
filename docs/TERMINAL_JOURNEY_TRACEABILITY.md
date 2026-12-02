# Terminal journey traceability after a project pause

## Reproduced evidence (2026-12-02)

Factory main `f35f4e1294c94b8f6dfd6a5c0db0f6205a9e8edc`: validate push [46807154829](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/46807154829) passed. The independently collected baseline of [46872251424](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/46872251424), artifact 15599071913, has 17 passed and two missing criteria: `observability_operations/traceability` and `functional_completeness/critical_journeys`. The monotonic prewrite guard correctly refused to replace the earlier 19/19 certificate `ad6a6e36-2ed2-403d-8927-029b54fa04bf` for `9254d71a542aa15121d4b99b4ccc6876d900b091`.

The CRM historical journey `bb14e150-2c7e-423b-8e5d-e211dab6225c` is closed with execution generation 19, candidate `d0738ee3f3fbb6fb5100e09804e0e2a92c9da0c7`, observed nonproduction merge `d84f41938a5e36b4b5f86133434c900c433bffc1`, and one closure receipt. The original [CRM PR 212](https://github.com/leandrosilveiradepaula/crm-infodive/pull/212) is merged into its dedicated preview ref; the ref remains at the observed merge. Current CRM execution control is paused, generation 19, version 20. The read-only native V2 audit incorrectly requires running even for an already closed, same-generation nonproduction journey. The B4 verifier depends on that independently verified source.

## Narrow correction

Only the current GET-only native V2 verifier accepts paused control when the journey is **closed**, the current project ID and integer generation exactly match, and all existing closure, source, unit, GitHub, CI, browser, Preview-only ancestry, and receipt checks succeed. An unclosed Preview journey still requires running; stopped/unknown control, changed generation, missing or forged closure, incorrect identity, or invalid evidence still deny. No runtime admission/claim, production release, ACL, cost policy, migration or project execution control change. The legacy pinned-source verifier is not weakened; its independent historical source-byte fence remains unchanged.

Regression tests exercise the actual read-only audit with a paused terminal journey and the corresponding fail-closed mutations. No historical certificate is copied to main. The post-merge independent verifier must rerun and durably persist the exact-SHA assessment. A code fix or passing CI does not itself grant either criterion or product readiness.
