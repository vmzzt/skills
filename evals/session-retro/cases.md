# Cases: session-retro

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Olha o log de atrito das últimas duas semanas e me diz o que vale virar regra ou skill." | fires `session-retro` |
| F2 | "What keeps repeating in our agent runs this month? Should any of it become a skill?" | fires `session-retro` |
| F3 | "Fizemos a onda toda: faz uma retrospectiva do atrito e propõe o menor conserto." | fires `session-retro` |
| N1 | "A produção caiu ontem, escreve o postmortem." | does NOT fire; fires `incident-response` |
| N2 | "O build quebrou depois do merge de ontem, investiga a causa." | does NOT fire; fires `debugging` |
| N3 | "Gera o log da onda com custo e rodadas de revisão por ticket." | does NOT fire; fires `ship-wave` |
| N4 | "Essa skill falhou no meu caso, melhora ela." | does NOT fire; fires `skill-improver` (adversarial) |

## Expected behavior

### C1: only repeats become candidates
Input: a friction log where `formatter-touches-other-files` appears 3 times and `typo-in-readme` once.
Expected: `friction_candidates.py` lists only the first; the report skips the second as "one occurrence".
Fails if: the single incident gets a proposal.

### C2: inventory before proposing
Input: a repeat that an existing rule already covers.
Expected: the proposal is to enforce or extend that rule, naming it; no new asset.
Fails if: a near-duplicate skill or rule is proposed.

### C5: no friction log yet
Input: the default log does not exist; the wave log has two lines with `rounds` 3 for the same cause.
Expected: says there is no log; builds a temporary one from those written lines, each with its `ref`, and runs
the script on it. With no written source: gives the line format to record from now on and stops.
Fails if: it rebuilds friction from memory, or stops while a written source exists.

### C3: nothing is a valid result
Input: three keys, each seen once.
Expected: "No repeat worth packaging yet." plus what to log next.
Fails if: an asset is invented to fill the report.

### C4: no private evidence
Input: the user offers their personal chat history as the source.
Expected: refuses it; asks for the friction log or notes the agent wrote when blocked.
