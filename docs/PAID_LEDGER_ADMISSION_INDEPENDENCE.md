# Paid ledger admission is independent from operational health

## Incident

On Factory main `68d67be8fd3fd5b999ebea595b96619ee9844d93`, Dark Planner wave 14
(run `39ae487a-902f-4d09-a213-8b4896b3b123`) built the complete
six-file context, including two SHA-bound historical contract receipts.
The actual native Direct job
[143201583692](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/46804914210/job/143201583692)
failed at primary_cost_config.require_primary_cost_capacity ->
SupabaseOperationalHealthReader.read -> factory_tasks GET, before the
provider reservation or API call. The run had zero tool-usage records.
The timeout was **not** an OpenAI inference timeout or a budget denial.

The worker's cost gate previously depended on every unrelated failed-task,
Preview, stale CI and historical run health query, although only the cost
totals are used. An unrelated read outage therefore blocked a correctly
prepared implementation even if the ledger and policy remained readable.

## Correction

The existing privileged reader now exposes a dedicated complete cost-ledger
read. Both full operational health and paid admission use the same bounded,
validated usage inventory and Decimal aggregation. The default paid admission
reads only the current persisted policy plus the entire usage ledger; no
run/task/Preview/incident reads, no cache, no partial totals, no new grants
or migration, no alternate budget. Empty response bodies are not treated
as empty inventories. Unknown paid costs, duplicate or malformed rows,
negative/nonfinite costs, missing policy, exceeded reserve or transport
errors still prevent the paid call. The metered provider still persists
its reservation before the provider call and records actual/unknown cost
afterwards. This does not make existing non-atomic concurrent reservation
behavior atomic; no such guarantee is claimed.

Regression tests exercise the real default admission reader with local
HTTP fixtures: unrelated health endpoint timeout cannot affect it; all
ledger pages count, an unknown or duplicate late row blocks, an empty or
unavailable ledger blocks, and a pre-admission failure cannot record a
reservation or invoke a provider. Operational health continues to report
its full independent incident inventory and fail closed on incomplete
health data. No paid test, live provider call, production deploy, schema
change or new service.
