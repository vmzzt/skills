# Laws of UX: checklist for the usability panel and the audit

Read on demand from `design-first` step 4 (usability panel) and `frontend-craft` step 6 (audit).
Twenty laws, each with an id (the value of `heuristic` or `law` in the panel JSON), what it says,
the typical symptom of a violation on a screen, and how to test it on a prototype or a render. A
selection, not a canon: 17 from the Laws of UX collection (Yablonski), two Gestalt principles that
collection leaves out (`continuity`, `closure`) and Weber's law from psychophysics, chosen because
each one has a symptom a screenshot can show. Laws not listed (Zeigarnik, Parkinson, Prägnanz and
others) are cited by name in `why` with `law: none` only when no listed law fits.
Every usability finding cites one id; a finding with no law (a pure contrast or label failure) says
`none` and cites its WCAG criterion instead. The examples are generic.

## Perception and grouping (Gestalt)

| Id | What it says | Symptom on a screen | How to test |
|---|---|---|---|
| `proximity` | Things close together are read as a group | a label nearer to the next field than to its own; equal gaps everywhere | measure the gap label to own field against label to next field; own must be clearly smaller |
| `similarity` | Things that look alike are read as the same kind | a link styled like body text; two button styles for the same action | list every control of one action and compare their computed styles |
| `common-region` | Things inside one boundary are read as a group | related fields split across two cards; unrelated actions in one bordered box | draw the boxes on the screenshot; each box holds one task |
| `continuity` | The eye follows lines, aligned paths and the direction of motion | a form whose fields zigzag between columns; a menu that slides away with no edge or handle left on the path where it went | trace the reading path on the screenshot, it must not jump back; collapse every panel and check something stays on the path to bring it back (with `user-control`) |
| `closure` | People see an incomplete shape as a whole, finished one | a row cut at the fold that reads as the end of the list; a partial progress ring read as done; an icon whose gap reads as another symbol | look at each edge of the screen and each partial shape: does it read as finished when it is not, or as another thing? |

## Choice, memory and effort

| Id | What it says | Symptom on a screen | How to test |
|---|---|---|---|
| `fitts` | Time to hit a target grows with distance and shrinks with size | a 24 px primary button far from the field it submits; destructive action next to save | measure target sizes (44x44 px floor) and distance from the last field to the primary action |
| `hick` | Decision time grows with the number and complexity of choices | seven filters in the first fold; a menu of 20 flat items | count the options visible at the decision point; more than about 7 needs grouping or a default |
| `miller` | Working memory holds a few chunks | a code of 16 digits shown in one block; a step that asks to remember a value from a previous step | find every value the user must hold between steps; chunk or carry it forward |
| `tesler` | Complexity that cannot be removed should be absorbed by the system | the user types the city when the postal code already gives it; manual time zone pick | list each input the system could infer and ask why the user provides it |
| `postel` | Be liberal in what you accept, strict in what you produce | a phone field that rejects spaces or dashes; a date that accepts only one format | feed the field the common variants (spaces, dashes, case, leading zeros, paste with blanks) and check it normalizes |
| `occam` | Among equal solutions, the one with fewer parts wins | two settings that do the same; a wizard step with one field | remove each element in turn; if no task fails, it was not needed |
| `pareto` | A few features carry most of the use | the action used in most sessions buried in a submenu; rare options as large as the main one | rank actions by expected or measured use; the top ones are the most visible |

## Expectation, time and attention

| Id | What it says | Symptom on a screen | How to test |
|---|---|---|---|
| `jakob` | Users expect your product to work like the ones they already know | a search that submits on a separate page with no field; logo that does not go home | compare each pattern with the platform convention source (`platform` heuristic) |
| `doherty` | Productivity holds when the system answers in under about 400 ms | a click with no feedback until the request ends | measure time to first visible feedback on the render; above 400 ms needs an immediate state |
| `von-restorff` | The item that differs is the one remembered | 50 identical warnings so the one critical error does not stand out; every button primary | count elements with emphasis; only the one that matters most differs |
| `serial-position` | The first and last items of a list are remembered best | the key action in the middle of a long menu; the main field in the middle of a form | check where the most important items sit in each list; they go first or last |
| `weber` | A change is noticed only above a fraction of the original (just noticeable difference) | a selected tab 2 percent darker than the others; a price change shown only by a slightly bolder weight | compare the selected and default states; the difference must be clear in both themes, not only by color |
| `peak-end` | An experience is judged by its peak and its end | a journey that ends on a raw technical error ("Error 500: null reference"); success with no confirmation | walk each journey to its last screen, success and failure; the end says what happened and what to do next in user language |
| `goal-gradient` | Effort rises as the goal gets closer and visible | a first use with no sign of progress; a long form with no step count | check that multi-step tasks show progress from the first step, ideally with some progress already made |
| `aesthetic-usability` | Users perceive a polished design as easier to use and forgive more | visual noise or misalignment that makes a working flow look broken; polish hiding a real problem | review alignment and spacing on the render; do not let polish lower the severity of a real failure |

## Writing a finding with the law

```
element: "status filter" | state: default | heuristic: hick | law: hick | severity: 3
fails: the user does not find "overdue" among seven filters in the first fold
why: seven equal options with no grouping or default (screenshot default-1280.png)
alternative: group as "active / overdue / other", overdue first
```

A Nielsen or WCAG finding that also breaks a law keeps both: `heuristic: error-recovery`,
`law: peak-end` for the raw error at the end of a payment journey.

## Sources

- Jon Yablonski, *Laws of UX*, 2nd ed., O'Reilly, 2024, and the companion site of the same name.
- Paul M. Fitts, 1954; William E. Hick, 1952; George A. Miller, "The Magical Number Seven, Plus or
  Minus Two", 1956; Hedwig von Restorff, 1933; Daniel Kahneman and others on the peak-end rule, 1993;
  Walter Doherty and Ahrvind Thadani, 1982; Clark Hull on the goal-gradient effect, 1932;
  Jon Postel, RFC 761, 1980 (robustness principle); the Gestalt principles of grouping.
