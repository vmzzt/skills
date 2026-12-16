# Sources: test-strategy

Read on 2026-12-08. A source without a URL is cited by title because its host is not on the public
list of the repository (`tools/public-domains.txt`); the title is enough to find it.

| Source | Used for |
|---|---|
| ISTQB Certified Tester Foundation Level syllabus v4.0 (2023), https://www.istqb.org/ | test levels and types, risk-based testing, test techniques, exploratory testing |
| IEEE Computer Society, SWEBOK Guide v4.0 (2024), Software Testing knowledge area | test levels, objectives, measures |
| ISO/IEC 25010:2023, product quality model, https://www.iso.org/standard/78176.html | quality characteristics that a risk row names |
| Martin Fowler, "The Practical Test Pyramid" (Ham Vocke), https://martinfowler.com/articles/practical-test-pyramid.html | pyramid shape, contract tests, test placement |
| Kent C. Dodds, "The Testing Trophy and Testing Classifications" (2021) | trophy shape for integration-heavy components |
| Pact documentation, https://docs.pact.io/ | consumer-driven contracts, can-i-deploy |
| Testcontainers documentation, https://testcontainers.com/ | real dependencies in containers started by the test |
| Grafana k6 documentation, thresholds and scenarios, https://grafana.com/docs/k6/latest/ | load profiles, arrival-rate executors, thresholds as pass criteria |
| Locust documentation, https://docs.locust.io/, event hooks and load shapes | exit code on criteria, custom load shapes |
| Deque axe-core, https://github.com/dequelabs/axe-core | automated accessibility rules and impact levels |
| W3C, WCAG 2.2, https://www.w3.org/TR/WCAG22/ | success criteria of the manual pass |
| Principles of Chaos Engineering, https://principlesofchaos.org/ | hypothesis on steady state, minimize blast radius, run in production only with care |
| Google SRE Workbook, https://sre.google/workbook/table-of-contents/ | SLO as the criterion, load and capacity |
| OWASP MASVS and MASTG, https://mas.owasp.org/ | mobile security checks |
| James Bach and Michael Bolton, session-based test management and charters | exploratory charters, notes, coverage left |
| Gil Tene, "How NOT to Measure Latency" (talk, 2015) | coordinated omission |
| Google Testing Blog, "Flaky Tests at Google and How We Mitigate Them" (2016) | flaky rate on large suites, quarantine with ownership |
| Zhao, Zhou and Cohen, "Do Coverage and Mutation Scores of LLM-Generated Test Suites Correlate with Their Effectiveness? (Replicability Study)", ISSTA 2026, arXiv 2607.22880; data https://github.com/drixs2050/Cov_mut_bug_detect_correlation | branch over line coverage, raw over normalized mutation score, no test count target, expected values from the source of truth; limits: Java and Defects4J, one prompt, 13 configurations |

Field lessons kept as principles (no names): a proof that leaves files or root-owned folders breaks
the next gate; a test that grows memory without limit takes the whole agent session down; a
migration tested on a clean volume missed the failure that only data from the old version shows; a
failure called "pre-existing" counts as ours until it is reproduced on a pristine copy of the base.
