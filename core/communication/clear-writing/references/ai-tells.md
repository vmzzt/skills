# Marks of machine text ("AI tells")

A reader who spots one of these stops trusting the rest. Teams describe the result as "text of a
school essay" or "AI output": formal, padded, and empty of the facts a senior developer would give.
The fix is never a synonym. The fix is to say the fact, with its number, in the reader's words.

Key: `ai-tell` is what the house Vale style flags (a warning to fix before sending). "Reading"
means a linter cannot see it reliably; check it by hand in `SKILL.md` Step 7.

## Punctuation and layout

| Mark | Check | Fix |
|---|---|---|
| Em dash or en dash | `dash` (error) | a period, a comma or a colon |
| " - " used as a pause | `dash` | split the sentence |
| Curly quotes (`“ ” ‘ ’`) | `ai-tell` | straight quotes |
| Decorative emoji in work text | `ai-tell` | remove it; a state word says the state |
| Bold label on every list item ("- **Back:** ...") 3 times in a row | `ai-tell` | plain items; bold only the one phrase a skimmer must not miss |
| Title Case heading ("Next Steps For The Team") | `ai-tell` | capitalize the first word and names only |
| Table or headings inside a short chat message | reading | 2 to 4 plain lines |
| Bold on half of the words | reading | at most one bold phrase per paragraph |

## Openings and closings

| Mark | Check | Before | After |
|---|---|---|---|
| Courtesy or framing opener | `ai-tell` | "Great question! Here's the summary." / "Ótima pergunta! Segue abaixo o resumo." | "The export works again." / "A exportação voltou a funcionar." |
| Announcement of what comes | `ai-tell` | "Let me explain what changed." / "Vou explicar o que mudou." | the change itself |
| Closing recap | `ai-tell` | "In summary, the fix is live." / "Em resumo, a correção está no ar." | cut: the first line already said it |
| Service closing | `ai-tell` | "Hope this helps, feel free to reach out." / "Fico à disposição, qualquer dúvida." | the next step with its date, or nothing |
| Generic happy ending | `ai-tell` | "This ensures a better experience." / "Isso garante uma experiência melhor." | the effect you can see: "The list loads in 0.8 s (was 3.1 s)." |

## Words

| Mark | Check | Fix |
|---|---|---|
| Showcase word: robust, seamless, comprehensive, leverage, crucial, pivotal, cutting-edge, holistic / robusto, abrangente, crucial, alavancar, sinergia, disruptivo, primordial | `ai-tell` | what it does, with a number: "retries 3 times with 2 s between tries" |
| "Not only X, but also Y" / "não só X, mas também Y" | `ai-tell` | two plain facts: "It fixes the crash. It also cuts the load time to 0.8 s." |
| Absolute claim: "100% tested", "fully tested", "zero bugs" / "100% testado" | `ai-tell` | the command and its last output line: "`pnpm test`: 212 passed" |
| Comparative with no number: "faster", "lighter" / "mais rápido", "mais leve" | `no-measure` | before and after, same cut: "2.1 MB before, 0.9 MB after" |
| Backstage note: "as requested", "reviewed by an agent" / "conforme solicitado" | `ai-tell` | the result only; the reader does not need the process |
| Bare reference: "PR #31", "o #85" | `bare-ref` | the full URL |
| Stacked hedge: "maybe it could possibly" / "talvez possivelmente" | `hedge` | the fact and its evidence, or one marked doubt |
| Reflex list of three adjectives: "fast, safe and scalable" | reading | the one property you measured, with its number |
| Aphorism or slogan line: "Quality is not an act, it is a habit." | reading | cut |
| Suspicious round number ("about 50%") with no source | reading | the measured number and where it came from |

## Content

| Mark | Check | Fix |
|---|---|---|
| Describes the diff line by line ("Added function X in file Y") | reading | the effect for the user, then the files only if the reviewer needs them |
| History of the investigation before the cause | reading | the cause in one sentence, then the fix |
| Repeats what the last message said | reading | only the delta |
| Every paragraph the same length and rhythm | reading | short where the point is simple; a list where there are steps |
| Praise with no object ("Great work!") | reading | the concrete thing: "the empty-cart test caught a real case" |

## When a match is not a tell

- A quoted mention (`"Em resumo"` inside quotes) is not a use; the checker skips it.
- A word in its technical sense ("the `robust` option of the parser", "crucial" in a quoted error)
  stays. Put code names in backticks; write a one-line reason for anything else you keep.
- The language of the checker follows `--lang` (default: detected). Run it with the language of the
  text; otherwise the checker skips the Portuguese list on a Portuguese text.
