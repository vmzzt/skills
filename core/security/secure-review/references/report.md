# Technical and security report

For a deliverable that someone reads and decides on: security review of a product, internal audit,
pentest of our own system, incident analysis. Findings in a PR use the short format of the skill;
this is the long form.

## Structure

1. **Executive summary.** Bottom line first: the most severe finding and what it allows, not the
   story of how it was found. Why it matters in one paragraph. Verdict box: count per severity,
   blockers, what must happen before release.
2. **Scope and method.** What was tested, what was out of scope and why, tools with versions,
   period, accounts and environments used (by role, never credentials).
3. **Findings**, one block each:
   - descriptive title (what it is, not an id);
   - **nominal severity** (scoring system when one applies) and **effective severity** (reachable
     exploitation, real impact in this product); when they differ, one sentence why;
   - evidence: real screenshots, raw request and response, command and output;
   - reproduction: numbered steps someone else can repeat;
   - recommendation: concrete change, with ready code or configuration when it helps, and the test
     that proves the fix.
   After the findings, three short sections: **Needs validation** (lead, the missing fact, who can
   supply it; no severity), **Rejected** (`claim -> refutation (file:line)`, saved for the next round,
   see `finding-gates.md`) and **Boundaries reviewed without a finding** (boundary, guard `file:line`,
   test that exercises it).
4. **Summary table**: severity, component, finding, status.
5. **Annexes**: full evidence, logs, raw requests (secrets redacted as `<REDACTED>`).

## Evidence rules

- Evidence is a real capture: real terminal, real browser (headless automation of a real browser
  counts). A rendered imitation of a terminal or screen is never evidence.
- Keep the chain in `evidence/`: screenshots, exact commands, raw requests and responses.
- Open and look at every image before sending; a pixel count is not a check.
- A value that a conclusion rests on (from a capture or a log) is confirmed with two different tools.
- A bug reported with a screenshot closes only when the check measures that exact pair of elements,
  in that exact state, plus 2 neighbor states.

## Diagrams of findings

- Architecture or threat diagrams numbered **per board**: 1, 2, 3 without gaps, most severe first;
  never the id of a global catalog. A component with several flaws gets several numbers.
- Mark the flawed component and the correct one visually; legend at the bottom ordered by severity
  with number, severity, finding, component.
- Render the final image and look at it before sending: cut text, overlaps and items off the board
  are the common defects.

## Before marking it final

A structural check (sections present, table exists, no em dash) finds only form defects. Re-read the
whole document end to end and check:

- every claim against what was actually proven;
- the summary against the body and the table (same counts, same severities, same status);
- a statement corrected in one place is not repeated uncorrected in another.

## Next rounds

Report the delta, not only the final state: what closed (one evidence line each), what is new (with
severity, never hidden mid-text), what stays open by severity, and the totals with how many changed.

## Double audit (for a release and for R3)

Two audits of the same scope, run by two different agents (or two sessions), in this order:

1. Audit A runs and writes its list of findings.
2. Audit B starts from the same scope and the same inputs and does NOT read A until B has written its own
   closed list. A brief that shows B the first report ends the independence: restart B.
3. A third reader, who has seen both lists, writes the reconciliation:

| Finding | Only in A | Only in B | In both | Verdict |
|---|---|---|---|---|
| `<title>, <file:line>` | x | | | confirmed by the reader / refuted (reason) |

- A Critical or Important finding found by both independently is the strongest signal of the report.
- Each finding found by only one audit is re-checked against the code by the reader, not accepted on trust.
- A **false negative** is a real finding that one audit missed: record it with the cause (scope, a tool that
  did not run, attention), so the next round changes something.
- The report states the numbers: findings in A, in B, in both, confirmed false negatives.
