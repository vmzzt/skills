# The capacity and cost model file

One YAML file in the repository that holds every input with its source; the formulas of `SKILL.md`
Steps 2 and 3 run on it in the review. Full example: `example.yaml` (its prices are placeholders).

| Block | Field | Required | Meaning |
|---|---|---|---|
| top | `currency` | no (USD) | label only; never converted |
| top | `period_hours` | no (730) | hours in a month |
| `prices.<name>` | `price` | yes | number in the currency, per `unit` |
| | `unit` | yes | `hour`, `GB`, `GB-month`, `IOPS-month`, `month`; a unit with "hour" is multiplied by the hours |
| | `source` | yes | the official page or calculator export where the number was read |
| | `as_of` | yes | date the price was read (YYYY-MM-DD) |
| `workload` | `peak_rps`, `average_rps` | yes | peak hour and monthly average request rate |
| | `growth_percent` | no (0) | growth in the planning horizon, applied to the peak |
| | `cpu_ms_per_request`, `latency_ms` | yes | CPU time per request; p95 latency at the target load |
| | `memory_mb_per_inflight`, `memory_mb_base` | no (0) | memory per in-flight request and per instance |
| | `response_kb` | no (0) | mean response size weighted by traffic (total bytes sent / requests in the window), for network and egress; never the median |
| | `db_iops_per_request` | no (0) | storage operations per request |
| | `target_cpu_utilization`, `target_memory_utilization` | no (0.6, 0.75) | fractions between 0 and 1 |
| | `redundancy` | no (1) | extra instances above the need (N+1) |
| | `units` | no | `{users: n, tenants: n}` for unit cost |
| `instance` | `price`, `vcpu`, `memory_gb` | yes | price key and the shape of one instance |
| | `network_mbps` | no | bandwidth of one instance, for the 70% check |
| `environments.<env>` | `min_instances` | no (production 2, other 1) | floor |
| | `share_of_production` | no (0) | non-production size as a share of production |
| | `hours` | no (period) | hours the environment runs per month |
| `storage[]` | `name`, `price`, `gb` | yes | volume and its price key |
| | `iops`, `iops_included`, `iops_price` | no | provisioned IOPS, free IOPS, price key of the rest |
| | `environments` | no ([production]) | where the volume exists |
| `fixed[]` | `name`, `price`, `quantity`, `environments` | price yes | managed services and fixed fees |
| `egress` | `price`, `free_gb` | price yes | internet egress from the response size |
| `logs` | `gb_per_million_requests`, `ingest_price` | yes | ingest volume and price |
| | `retention_days`, `storage_price` | no | retained volume = monthly GB x days / 30 |
| `budget` | `monthly`, `alert_thresholds` | monthly yes | forecast against budget, thresholds in % |
| `observed` | `instances`, `cpu_utilization_p95`, `memory_utilization_p95` | no | rightsizing |
| `commitment` | `price`, `coverage_percent`, `term` | no | committed price for a share of the minimum instances |

No script reads this file: do the math in the review and show each formula with its numbers. Report findings
by name: `memory`, `network`, `iops`, `budget`, `price-age`, `commitment`. A missing required field, a price
key that does not exist, or a price without `source` or `as_of` stops the calculation.

## Load model: every number with its source

| Input | Where it comes from | Never |
|---|---|---|
| Peak rate | busiest hour of the last 30 days (metrics), or the launch plan with a stated assumption | the average used as peak |
| Growth | the owner's plan for the horizon (6 or 12 months) | "it will be fine" |
| CPU time per request | profiling or a load test at the target concurrency | the framework's benchmark |
| Latency | p95 at the target load (for in-flight requests, Little's law) | the idle p50 |
| Memory | base per instance plus per in-flight request, from a soak test | the instance size of another service |
| Payload | mean response size from logs: total response bytes / requests over the last 30 days (99 responses of 1 KB and one of 10,001 KB is 101 KB, not 1 KB); the network check uses the bytes per second of the busiest hour when measured | the median (p50) or the empty response |

Design load = peak x (1 + growth). Each input enters the YAML with a comment naming its source.
