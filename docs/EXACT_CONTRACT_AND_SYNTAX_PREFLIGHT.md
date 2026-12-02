# Pinned contract dependencies and Node syntax precommit guard

Incident: Dark Channel Studio PR #11, candidate
`136ce2f70ab17f0bd8a5c6fdbb85218327c11a50`, native CI
[46773293784](https://github.com/leandrosilveiradepaula/dark-channel-studio/actions/runs/46773293784).
Direct work units completed and integrated malformed JavaScript (duplicate
declarations/closures) and an invalid candidate SQL function. The following
HTTP unit blocked because its exact SQL interface was not in its context.
The operator preserved the original run and reordered the already approved
pending work; no release or hosted migration was authorized.

## Runtime change

For a durable planned task with a genuine contract dependency, add one
literal line to its description per required read-only source, for example:

    Factory-Read-Only-Source: supabase/migrations/20261201133400_studio_generation_contract.sql

A maximum of four safe, existing contract paths under the permitted repository
namespaces is accepted. They are fetched at the exact bound work-unit SHA,
reserved before optional ranked context, must be complete within the existing
byte/file bounds, and cannot overlap exact or wildcard writes. Missing,
secret-bearing, truncated, malformed or incompatible declarations stop
before generation. Neither a declaration, a comment nor a model response
changes permissions, source refs or the repository. The worker includes
the actual contract text and explicit read-only constraint in its existing
durable context/provenance receipt.

The Change Set builder independently checks materialized Node source before
commit/completion: .cjs, .mjs and .js known from its pinned/current content
to use strict CommonJS. It does not interpret arbitrary JSX/TypeScript as
plain Node or claim SQL validation. The trusted Node binary parses stdin
using --check in an empty temporary directory, with no inherited secrets,
NODE_OPTIONS, generated package install, import resolution or code
execution. Invalid syntax or unavailable parser blocks; diagnostics contain
only path and optional line, not generated source. The same known-source
parser availability is checked before provider invocation. The hosted
Direct and validate jobs reuse the pinned existing Node setup action
and Node 22; Codex already has it. Native workers must have a trusted Node
binary on PATH for these applicable files; missing parser is a precise
technical prerequisite, never permission to silently skip. No new
dependency purchase, service, permissions or migration.

This is an early bounded syntax guard, not a replacement for native CI,
real PostgreSQL isolated migration/rollback tests, independent specialist
lanes, real browser, functional acceptance or human production merge.
It intentionally does not execute untrusted SQL or code on a
credential-bearing worker. The current pilot's native SQL/HTTP CI failures
remain unresolved until a new exact-SHA candidate passes them. It does not
rewrite old evidence or claim any missing certification criterion.
