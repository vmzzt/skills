# Human checklist: method and examples

Our wording of principles from a classic book on dealing with people (`sources.md`). They are not
tricks: a check passes only when it is true. Praise you do not mean, interest you do not have, or a
question that is really an order breaks the method and the trust.

## 1. Name

People notice their name and their work. Use the name once, at the start of a message to one person.
Name their work by its title or URL, not "your thing".

- Before: "Hey, saw the PR." After: "<name>, I read the PR on the coupon rule (link)."

## 2. Their interest

People act on what matters to them. Say in sentence 1 or 2 what the message gives, asks or costs the
reader. "This unblocks your QA run" beats "I need this merged".

## 3. Honest, specific praise

Praise only what you can point to: a file, a test, a decision, a result. Specific praise teaches what
to repeat; generic praise teaches nothing and sounds automatic.

- Before: "Great job!" After: "The test for the empty cart in `cart.spec.ts` caught a real case."
- No reason to praise: write none. A review needs no padding.

## 4. Criticism of the fact, not the person

Describe what the code does and what it causes. The subject of the sentence is the code, the query,
the step, never "you".

- Before: "You didn't think about pagination." After: "This query reads every row; with 2 million
  rows it times out. A limit with a cursor fixes it."

## 5. No "but" after praise

"Good test, but..." erases the praise. Write the praise as its own sentence, and the problem as the
next one, or join them with "and".

## 6. Own your mistake first

When we caused the problem, say it in the first 2 lines, plainly, with what we do about it. An early
admission ends the argument; a late one starts it.

- "My migration missed the 2 GB table. I am splitting the job today."

## 7. Let the person save face

Correct a person in private, never in a group channel. Give a way out that assumes good faith: "If
the spec says otherwise, I missed it." A public channel gets the fact and the fix, with no name
attached to the mistake.

## 8. Ask, do not order

A request as a question or a proposal, with its reason, lets the person agree instead of obey.

- Before: "Change this to use the cache." After: "Could this read from the cache? The page calls it
  40 times per load."
- Exception: safety and irreversible steps are stated as orders ("Do not run this in production.").

## 9. Answer first, then add

Answer every question the reader asked, in their order, before any new topic of yours. A reply that
skips a question tells the reader they were not heard.

## 10. Make the next step easy

One ask, one deadline, one link. If the reader needs more than 10 seconds to know what to do, the
message is not done.

## Feedback by level

The verdict is the same for every level; the explanation changes. For a junior, one concept per
comment, explained once, with an example; a defect that repeats is one item with a list of places.
For a mid, the pattern and where it lives in the repo. For a senior, the scenario and a proposal,
open to their view. Suggestions are marked as suggestions and are at most half of the comments.

| Level | Explain | Fix | Tone |
|---|---|---|---|
| Junior | the why in one sentence they can repeat, plus one link to the concept | a 3 to 8 line example in the repo style | teach one concept once; a repeated defect is one item with a list of places |
| Mid | the why in one line and the pattern it breaks | point to the pattern or an existing example in the repo | let them choose the fix |
| Senior | the scenario and the risk | propose; ask for their view | a peer discussion, open to being wrong |

| # | Check | Yes when |
|---|---|---|
| 1 | Name | a message to a person uses their name once; their work is named by its title or URL |
| 2 | Their interest | sentence 1 or 2 says what the message gives, asks or costs the reader |
| 3 | Specific praise | praise names a concrete thing (file, test, decision) or there is none; no "great job" |
| 4 | Criticism of the fact | a problem is about the code, the result or the process; no "you forgot", "você errou" |
| 5 | No "but" after praise | praise and the problem are separate sentences joined by nothing or "and" |
| 6 | Own mistake first | when we caused the problem, the draft says so in its first 2 lines, without excuses |
| 7 | Save face | a person's mistake goes in a private message, drafted in full next to the group draft, about the step or the process; it offers a way out ("if the spec says otherwise, I missed it") |
| 8 | Ask, do not order | a request is a question or a proposal with its reason; orders only for safety or an irreversible step |
| 9 | Answer first | every question the reader asked has an answer before any new topic |
| 10 | Easy next step | one ask, one deadline, one link; the reader knows what to do in 10 seconds |
