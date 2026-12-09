# Sources: capacity-and-cost

Read on 2026-12-08. A source without a URL is cited by title because its host is not on the public
list of the repository (`tools/public-domains.txt`); the title is enough to find it.

| Source | Used for |
|---|---|
| FinOps Foundation, FinOps Framework (2025 edition): phases Inform, Optimize, Operate; capabilities allocation, budgeting, forecasting, unit economics, rate and workload optimization, https://www.finops.org/framework/ | structure of steps 3 to 6 |
| FinOps Open Cost and Usage Specification 1.x, the open billing export schema of the FinOps Foundation | common columns of billing exports across providers |
| AWS Well-Architected Framework, Cost Optimization Pillar, https://docs.aws.amazon.com/wellarchitected/latest/cost-optimization-pillar/welcome.html | waste, rightsizing, commitments, data transfer |
| Google Cloud Architecture Framework, cost optimization, https://cloud.google.com/architecture/framework/cost-optimization | tagging, budgets and alerts, rightsizing recommendations |
| Microsoft Azure Well-Architected Framework, cost optimization, https://learn.microsoft.com/en-us/azure/well-architected/cost-optimization/ | budgets, reservations, spot |
| Google SRE Book, chapter "Software Engineering in SRE" and "Handling Overload", https://sre.google/sre-book/table-of-contents/ | capacity planning with N+1 redundancy, load shedding |
| John D. C. Little, "A Proof for the Queuing Formula L = lambda W", Operations Research 9(3), 1961 | in-flight requests = rate x latency |
| Brendan Gregg, USE method, https://www.brendangregg.com/usemethod.html | utilization and saturation of each resource |

Rules kept from practice (no names): a price quoted from memory was wrong by the time the bill
came; non-production environments left on all month cost as much as production; a commitment sized
on the peak paid for idle machines for a year.
