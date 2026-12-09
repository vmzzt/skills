# Cold review of a spec or a process document

A reader with no memory of the conversation finds what the author cannot see: the sentence that
only makes sense with context, the step nobody can start, the two rules that contradict each other.
Used by `spec-bdd` step 5 (size M and L) and by `review` when the artifact is a document, not code.

## Readers (each one isolated, read-only, no subagents)

Each reader gets only the files (matrix, spec, plan, and the files they cite) and its persona. Never
the author's summary, never the chat history.

| Reader | Persona | Asks |
|---|---|---|
| Comprehension | a newcomer who reads it once | What does this propose? Retell it in 5 lines. Where did I have to guess? |
| Implementation readiness | the engineer who starts tomorrow | Can I start? Which file, which command, which value is missing? What do I do when step N fails? |
| Scenario simulation | an agent that executes it on 2 or 3 concrete cases | Walk real cases through it; mark every point where it GUESSES (rule missing), REPEATS (same work twice) or CONTRADICTS (two rules disagree) |
| Design critic | a senior architect | Is this the simplest design that meets the goal? What breaks at 10x? What is irreversible? |
| Zoom out | the owner's view | Does the whole thing serve the goal? What can be cut? What is missing from the request? |

Size M: comprehension plus implementation readiness, in one reader. Size L: all five.

## Finding format

```
[Blocker|Important|Optional] <title>
Where: <file and section or line>
Finding: <what is wrong, quoting the text>
Missing sentence: <the exact sentence that would fix it, ready to paste>
```

A finding without the missing sentence is half a finding: the synthesizer asks for it or drops it.

## Synthesis (the conductor)

1. Merge duplicates across readers; keep the strongest wording and all locations.
2. Rank: Blocker (cannot start, or contradicts the request), Important (will cause rework), Optional.
3. For each contradiction, write which rule wins and remove or reword the other. Two thresholds for
   the same thing (30% and 50%) is always a Blocker.
4. Terms with more than one meaning in the document: pick one word per meaning and apply it
   everywhere (glossary, `decision-record/references/glossary.md`).
5. Apply the missing sentences; list each finding as `applied`, `rejected: reason` or `question to
   the owner`.
6. A Blocker with no answer stops the owner OK of the spec.

## Done

Every Blocker applied or answered; every Important applied or rejected with a reason; the readers'
files saved next to the spec; the summary table in the matrix.
