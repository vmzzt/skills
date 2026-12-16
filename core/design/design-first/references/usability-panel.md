# Usability panel: three cheap evaluators before code

A usability problem found in a prototype costs one HTML edit; found in QA it costs a build, a review
round and a deploy. Three independent evaluators catch more than one (heuristic evaluation finds
more problems as evaluators are added; three to five is the usual range). They are cheap roles,
because the work is checking a list against a screen, not inventing.

## Who

- Three evaluators, role `mechanical` or `standard`, run in parallel, read-only, no subagents.
- Different models when available: the role table (`_roles.yaml`) of the tool, or a second agent tool
  the profile lists. Different models disagree in useful ways; the same model three times mostly
  repeats itself.
- Only one model available: keep three runs, each with a different set of criteria (A: Nielsen ten, B: WCAG 2.2
  AA, C: laws of UX and platform conventions), so the overlap is real agreement.

## What each evaluator receives (nothing else)

1. The prototype file and its digest (`panel.py --digest <file>`: the HTML, the local files it loads
   and every other file of its folder except other pages; a page alone in its folder is its plain sha256).
2. One screenshot per row of the state table, per viewport width of the profile.
3. The accepted scenarios of the screen (what the user must accomplish).
4. The target platform (web desktop, web mobile, native) and its convention source.
5. The heuristic list below, the law checklist (`references/ux-laws.md`) and the JSON format.

Never the other evaluators' output, the author's reasoning, or "the owner already likes it".

## Heuristics (public sources)

| Family | Values for `heuristic` |
|---|---|
| Nielsen, 10 usability heuristics | `visibility-of-status`, `match-real-world`, `user-control`, `consistency`, `error-prevention`, `recognition-over-recall`, `flexibility`, `minimalist-design`, `error-recovery`, `help-and-docs` |
| WCAG 2.2 AA success criteria | `wcag-<n.n.n>`, for example `wcag-1.4.3` (contrast), `wcag-2.4.7` (focus visible), `wcag-2.5.8` (target size), `wcag-3.3.1` (error identification) |
| Laws of UX (20; what each says, symptom and test: `references/ux-laws.md`) | `fitts`, `hick`, `jakob`, `miller`, `tesler`, `postel` (accept input variants), `weber` (noticeable difference), `doherty`, `von-restorff` (the one that differs), `aesthetic-usability`, `peak-end` (judged by peak and end), `serial-position`, `goal-gradient` (visible progress), `pareto`, `occam`, `proximity`, `similarity`, `common-region`, `continuity`, `closure` |
| Platform | `platform`: a convention of the target (web form patterns, iOS Human Interface Guidelines, Material); name the guideline in `why` |

## Prompt (send as is, filled)

```
You evaluate the usability of a prototype before it is built. Read the screenshots per state and the
prototype file (sha256 <hash>). The user must accomplish: <scenarios>. Platform: <platform>.
For each problem, return one JSON issue: screen, element (as the user sees it), state, heuristic
(from the list), law (the law of UX it violates, from the 20 of the checklist, or "none" with the
WCAG criterion in why), severity (0 not a problem, 1 cosmetic, 2 minor, 3 major, 4 blocks the task),
fails (what the user will fail to do, one sentence), why (the cause in the prototype and the
screenshot that shows it), alternative (the concrete change). Walk every law of the checklist with
its "how to test" before you answer. Report only what a user would hit in these scenarios; no
taste, no praise.
Output only: {"evaluator": "<id>", "role": "<role>", "model": "<model or family>",
"prototype": "<path>", "prototype_sha256": "<hash>", "issues": [...]}
```

## Reading the consolidated panel

`scripts/panel.py` refuses an issue without a state or a law (or `none`) and a law outside the 20,
and groups issues by screen, element, state and law (the heuristic when the law is `none`). The law
is what the problem violates; the heuristic is the lens that found it, so two heuristics that name
the same law agree, and the same law in two states is two problems. Each row shows both:

| Group | Rule | Action |
|---|---|---|
| agreed | 2 or more evaluators, severities within 1 point | severity 3 or 4: fix in the prototype before approval; 1 or 2: approval notes |
| divergent | one evaluator at severity 3 or more, or severities 2 or more points apart | question to the owner, with each evaluator's reason and alternative |
| minor | one evaluator, severity 2 or less | approval notes, no action required |

Exit 1 means the prototype must change or the owner must answer. The owner's answer to each
divergent question is written in the approval record; "keep as is" is a valid answer.

## Limits

- The panel checks a prototype against known heuristics. It does not replace a test with real
  users when the profile requires one, nor the contrast and target measurements on the render.
- Evaluators see static states. Timing problems (`doherty`) are judged from the design, then
  measured on the app.

## Sources

- Jakob Nielsen, "10 Usability Heuristics for User Interface Design", Nielsen Norman Group, 1994,
  updated 2020; severity scale from "Severity Ratings for Usability Problems".
- W3C, Web Content Accessibility Guidelines (WCAG) 2.2, Recommendation, 2023.
- Jon Yablonski, *Laws of UX* (book and site); the full list with sources in `references/ux-laws.md`.
- Paul M. Fitts, 1954; William E. Hick, 1952 (the original studies behind the two laws).

## Usability panel (before any screen code)

Three evaluators review the picked prototype independently, in parallel. Method, prompt and output
format: `references/usability-panel.md`.

1. Evaluators: role `mechanical` or `standard`, read-only, no subagents. Use a different model for
   each when the role table of the tool (`../_roles.yaml`) or a second tool offers one; otherwise the
   same model with a different set of heuristics each (A: Nielsen ten, B: WCAG 2.2, C: laws of UX and
   platform conventions).
2. Each receives only: the prototype file and its sha256, the screenshots per state, the scenarios,
   the heuristic list. Never another evaluator's output, never the author's opinion.
3. Each returns JSON: per issue the screen, element, state, heuristic, the law of UX it violates (or
   `none`), severity 0 to 4, what the user will fail to do, why, and the alternative.
4. Consolidate: `"$SKILLS_DIR/design-first/scripts/panel.py" --prototype <file> e1.json e2.json e3.json --out panel.md`.
   An edit after the review changes the sha256 and the script refuses the old evaluations (exit 2):
   each evaluator re-reviews only the changed rows on the new file and reissues its JSON with the
   new sha256, keeping its other issues.
5. Act on the verdict: every agreed issue of severity 3 or 4 is fixed in the prototype (new sha256,
   panel rerun only for those rows); every divergent group becomes a question to the owner with each
   evaluator's reason; minor issues go to the approval notes.
