# V2 Preview provider witness — December 1, 2026

Observed incident: Dark Channel Studio PR #11 at `4bcd7eb0c118f6c31dad0c289305143907de05fb`.
The original release run `cf2b1272-44d9-4f19-9a5f-a513e205b1fd` failed its page-load browser check with HTTP 503.
The correctly scoped Preview environment was repaired and deployment `dpl_5Si1VoAiXpFTdNn2SAPXzu4SB1A4` became READY at the same SHA.
The independent browser snapshot `45e4fa8c-be81-43b7-a3a6-e25619055530` is a failure with `vercel_preview=not_resolved`.
GitHub's current Vercel success status and authenticated Vercel bot comment reference the same deployment.
The fallback resolver rejected `factory/journey-<UUID>` before inspecting those witnesses.

This change accepts V2 only with the unique active project, immutable request/journey binding,
current policy and execution generation, matching PR base, exact active Change Set receipt and release run,
and exact candidate SHA. The Vercel inspector project must agree with the persisted Preview policy.
Legacy branch and provider checks remain unchanged. The workflow still must run real first-party browser validation
and persist its independently correlated outcome.

No production deployment, database mutation, new Start, paid model call, auto-merge, or permission grant is authorized.
READY is not browser PASS. A page-load HTTP 503 is not the legacy /api/session backend incident and is not
external Vercel feedback noise or an OIDC-origin mismatch. Do not relabel the old evidence, directly update statuses,
or call an unrelated recovery RPC. A same-SHA recovery for this failure class still needs a reviewed,
bounded, one-shot transition that checks the fresh independent browser snapshot and preserves the original failure.
Existing authorized recovery gates remain unchanged. In particular, the cross-repo workflow can persist a successful
browser snapshot while its recovery step correctly refuses this currently unsupported failure class.
Dark Studio functional obligations from issue #10 remain outstanding; CI and the Preview alone cannot accept them.
