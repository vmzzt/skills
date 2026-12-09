# Sources: performance

- Brendan Gregg, *Systems Performance: Enterprise and the Cloud*, 2nd ed., Addison-Wesley, 2020.
  Methodologies (USE, workload characterization, drill-down), profiling, flame graphs, benchmarking
  pitfalls ("active benchmarking").
- Brendan Gregg, "The USE Method". https://www.brendangregg.com/usemethod.html .
- Brendan Gregg, "Flame Graphs". https://www.brendangregg.com/flamegraphs.html .
- Donald E. Knuth, "Structured Programming with go to Statements", ACM Computing Surveys 6(4), 1974.
  "Premature optimization" in context: measure to find the critical 3%.
- Jeffrey Dean, Luiz André Barroso, "The Tail at Scale", Communications of the ACM 56(2), 2013.
  Why percentiles and tail latency matter at fan-out.
- Gil Tene, HdrHistogram documentation and "How NOT to Measure Latency" (coordinated omission).
  https://github.com/HdrHistogram/HdrHistogram . Open versus closed load models.
- Bianca Schroeder, Adam Wierman, Mor Harchol-Balter, "Open Versus Closed: A Cautionary Tale",
  NSDI 2006. Choice of load model changes results.
- John D. C. Little, "A Proof for the Queuing Formula: L = λW", Operations Research 9(3), 1961.
  Concurrency = throughput x latency, for sizing load tests.
- Grafana k6 documentation, "Thresholds" and "Scenarios" (arrival-rate executors).
  https://grafana.com/docs/k6/latest/using-k6/thresholds/ .
- web.dev, "Web Vitals" and "Performance budgets 101". https://web.dev/articles/vitals ,
  https://web.dev/articles/performance-budgets-101 . LCP, INP, CLS thresholds at p75.
- Google, *Site Reliability Engineering*, 2016, ch. 6 (latency distributions, not averages).

Field lessons, kept as principles: measure exactly what the user saw, in the state they saw
it; check machine load before heavy runs; tests with external effects run isolated or dry-run.
