# Glossary

The terms the skills use without explaining them every time. A skill cites this glossary by text at
the first use of a term. One line each; the skill that owns the method has the detail.

Single source: `docs/GLOSSARY.md` in the skills repository. Installed copy:
`deliver-task/references/glossary.md`, kept byte for byte identical by the lint and by
`tools/check-twins.py`. Edit `docs/GLOSSARY.md`, then copy it over the installed copy.

## owner
The human who approves at the points listed in `human_ok` of the profile (spec, push, PR, tracker
write, merge of R3, production deploy, destructive action). An agent never answers for the owner.

## conductor
The agent that runs `deliver-task` and keeps the final judgment. It sizes the task, picks the gates,
calls one skill per gate, and keeps only the findings it can reproduce. It does not write the code of
a task it reviews.

## cold review
A read by an agent or person with no context of the task: only the files, no chat, no summary from
the author. It finds what the author can no longer see. Method: `spec-bdd/references/cold-review.md`.

## positive control
A known-bad case the check must catch (a build that must fail the journey, a mutant the tests must
kill). A check that has never failed on purpose proves nothing. Method: `finish-line`.

## Spec axis
The review dimensions that ask "does the code do what was asked": requirements covered, scenarios
proven, contract and consumers intact. Owned by the Spec reviewer. List: `review/references/dimensions.md`.

## Guard axis
The review dimensions that ask "can this hurt": security, data, failure paths, performance, clean
code, the rules of the house. Owned by the Guard reviewer, adversarial at R3. List:
`review/references/dimensions.md`.

## STRIDE
A checklist of six threat kinds applied to each trust boundary: Spoofing, Tampering, Repudiation,
Information disclosure, Denial of service, Elevation of privilege. Method: `threat-model`.

## MADR
Markdown Architectural Decision Records: a short file per decision with context, options, the choice,
consequences and a status. Method: `decision-record`.

## SLO
Service level objective: a target for a user-visible measure over a window (for example 99.9 percent
of requests succeed over 30 days). The error budget is what remains below 100 percent. Method:
`observability`.

## ASVS
OWASP Application Security Verification Standard: a numbered list of verifiable security controls in
three levels (1 baseline, 2 standard, 3 high assurance). The skill names the level and keeps one test
or check per control it claims. Method: `secure-coding`.

## BOLA and BFLA
Broken Object Level Authorization: a caller reads or changes an object that is not theirs by changing
an id. Broken Function Level Authorization: a caller reaches an action their role must not reach.
Both are fixed by a server side check per object and per function, and proven by a test with two
accounts. Method: `api-security-testing`.

## SLSA
Supply-chain Levels for Software Artifacts: levels of proof that an artifact came from the declared
source and build. Used to state how much a build is trusted (signed, provenance recorded, build not
editable by one person). Method: `supply-chain`.

## SBOM
Software bill of materials: the list of every component inside a build, with versions, so a new
vulnerability can be matched to what is shipped. Method: `supply-chain`.

## SAST and DAST
Static analysis reads the code without running it. Dynamic analysis attacks the running system. A
finding from either is a lead, not a verdict, until someone reproduces it. Methods: `secure-review`,
`api-security-testing`.

## SSRF
Server-side request forgery: the server fetches an address the attacker chose and reaches internal
systems. Controls: allow list of destinations, no redirects, no private ranges. Method: `secure-coding`.

## RBAC
Role based access control: permission comes from the roles of the caller, checked on the server for
every action. Method: `cloud-security`, `secure-coding`.

## idempotency key
A value the client sends with a write so that a repeat of the same call returns the first result and
does not run twice. Method: `distributed-systems`, `api-contract`.

## error budget
The share of failures an SLO allows over its window (99.9 percent over 30 days allows about 43
minutes). The error budget policy says in numbers what happens as it burns: when it is spent,
reliability and security work come before new features; an incident that burns more than 20 percent
gets a postmortem. Method: `observability` (SLO step).

## ADR
Architecture decision record. The format used here is MADR. Method: `decision-record`.

## ratchet
A rule that a metric may only stay equal or improve against a stored baseline; the baseline only
tightens. Method: `quality-gate`.

## mutation testing
Change the code on purpose (a mutant) and run the tests: a test suite that still passes has a gap. A
surviving mutant needs a stronger assertion, a justified "equivalent" note, or dead code removal.
Method: `tdd`.

## characterization test
A test that records what the code does today, before a refactor, so that any change of behavior shows
as a red test. It does not judge whether the behavior is right. Method: `implement`.

## ASD-STE100 (Simplified Technical English)
A controlled language from aircraft maintenance documents: short sentences, one instruction per
sentence, active voice, one meaning per word. The skills use house rules adapted from it, in their
own words, for every text a person reads. Method: `clear-writing`.

## Smart Brevity
A newsroom method for short messages: the point first, why it matters, details the reader may skip,
an optional deeper layer. The order of every message and status. Method: `clear-writing` (sentences)
and `work-communication` (molds per artifact).

## CIEM (cloud infrastructure entitlement management)
Review of who and what can act in a cloud account: permissions granted but unused, standing admin,
old keys, humans with keys, trust from other accounts. Unused grants are removed after one disable
cycle. Method: `cloud-security` (entitlement review step, with the provider access analyzer).

## entitlement
One permission an identity holds on a resource, whether it uses it or not. CIEM compares the
entitlements with the use.

## EPSS
Exploit Prediction Scoring System (FIRST): the probability that a CVE is exploited in the next 30
days. It orders findings of the same severity. Method: `vulnerability-management`.

## KEV
The Known Exploited Vulnerabilities catalog (CISA): CVEs with proof of exploitation in the wild. A KEV
entry goes to the top tier whatever its CVSS. Method: `vulnerability-management`.

## reachability
Whether the code calls the vulnerable function of a dependency. A finding that is not reachable keeps
its tier only with the proof written in the exception. Method: `vulnerability-management`.

## tier (vulnerability)
The order of fixing: `now`, `next`, `planned`, `watch`, each with an SLA in days from the policy file of the profile.
Set from KEV, EPSS, CVSS and reachability by the tier table of `vulnerability-management`.

## FAIR
Factor Analysis of Information Risk: risk as a range of loss per year, frequency times impact. The
skills use a simplified range, with every premise written, to compare the cost of fixing with the
cost of not fixing. Method: `vulnerability-management`.

## FinOps
The practice of making cloud cost visible, owned and optimized (FinOps Foundation phases: Inform,
Optimize, Operate). Method: `capacity-and-cost` (tags, unit cost, budget, rightsizing, commitments).

## unit cost
Monthly cost divided by a business unit (request, active user, tenant). It shows whether cost grows
faster than use. Method: `capacity-and-cost`.

## chaos experiment
A controlled failure (a dependency down, latency, a killed instance) with a written hypothesis, a
small blast radius and an abort condition. It proves the system degrades as designed. Method:
`test-strategy`.

## soak test
A load test at the normal rate for hours, to find what only time shows: memory growth, connection
leaks, queues that never drain. Spike and stress tests change the rate instead. Method:
`test-strategy` (performance tests reference).

## quarantine (test)
A flaky test moved out of the blocking suite with an owner, a cause ticket and an expiry date; an
expired entry fails the check. Method: `test-strategy` (`flaky_report.py check`).

## stage policy
The table `install/stages.yaml` (installed as `_stages.yaml`): for each stage of the work (triage,
spec, test-author, implement, review, security-review) and each risk R0 to R3, the role that does it,
the review seats, the other-family rule and the levels a person merges. `ship-wave` checks it.

## other model family
A reviewer whose model comes from a family other than the author's model (another vendor, or a local
model of another lineage). Required at R3: two models of one family tend to miss the same mistakes.

## wave
A set of tickets dispatched together, each with its own agent, worktree and files, gated PR by PR and
merged into the integration branch. `ship-wave` runs waves; `plan-and-execute` sizes them.

## defect escape
A bug found in production, traced to the PR that introduced it. The escape rate per risk level and
review type (`incident-response` Step 7) shows where agent-only review is enough and where a person
must stay.
