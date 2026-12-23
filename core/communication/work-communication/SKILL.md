---
name: work-communication
description: Drafts the text people read at work in the shape of each artifact (PR body, screen-change PR or card with real before and after screenshots, review comment, card update, diagnosis, decision, time log via scripts/time_log.py, status, e-mail, chat, release announcement to users, bad news, request) or fixes the tone of a draft toward a person, with a human checklist. Gatilhos "escreve a mensagem pro time", "rascunha o e-mail", "monta o PR com antes e depois", "apontamento de horas", "como dou essa má notícia", "anúncio da versão", "draft the message", "before and after screenshots".
---

# work-communication

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Developers lose more time to unclear messages than to slow builds. A PR nobody understands waits a
day; a card update with no link makes QA ask; a blunt review comment costs a week of trust. This skill
gives each work artifact a fixed shape and fills it only with facts that have evidence. Then it
checks the tone toward the person who reads it. Sentences follow `clear-writing`, the last step.

People do not read long text. Write the shortest text a reader acts on with no question back:
result first, then what they do, then proof they may skip.

Boundaries (each owner calls this skill for the text):

| Owner | Owns |
|---|---|
| `ship` | when a PR, a tracker write or a team message goes out; the order of the PR body sections |
| `review` | findings and the verdict, including the didactic feedback of a third-party PR |
| `task-intake` | the content of a card description |
| `deliver-task` | the status line to the owner during a task |
| `delivery-pipeline` | the changelog of a release |

Called alone, this skill writes a draft and stops. It never sends.

## Step 0. Format first, then the profile

One line before any draft: `ready.py check <card.json>` of `task-intake` (who reads it, format, size,
what is in, what is out, how we know it is done). Exit 0 go; exit 3 print its one question and wait; exit 2 fix the card.
Without `ready.py` installed, say so, fill the six fields with what the request already says, write them in the first
message, and ask at most one question: the one that changes the result.
Default: short text in the channel the reader already uses. A document, PDF, sheet or deck only when the person
asked for it or the reader receives it that way. In doubt, ask one closed question ("three lines in the chat, or a PDF?")
and never build a second format to see which one fits. "A report for <person>" with no format is that question.
Format by kind of text: `references/artifacts.md`, section "Format by kind".

Then the profile.

Read these profile keys:

- `communication`: `language` per channel, `team_channel`, `terms`.
- `tracker`: `card_format`, `comment_opens_with`, `card_states`.
- `pr`: `title`, `body_sections`.
- `status`: `states`, `forbidden_words`, `language`.
- `delivery`: `board_themes` (themes of the before and after boards; empty means light and dark).
- `time_log`: `tool`, `format`, `block_min` (applied by hand, only down to the evidence; the script checks real
  minutes), `forbidden`.
- `human_ok`, and the "Messages to the team" section. A missing value: ask once, use the default of
`references/templates.md` meanwhile, and say which default you used.

## Step 1. Pick the artifact

Artifacts and their mold, limit and what each must carry (PR description, screen-change PR, review comment, card update, diagnosis, decision, time log, status, team status, e-mail, chat, release, bad news, request): table in `references/artifacts.md`.

Molds live in `references/templates.md` unless the table names another file.

## Step 2. Apply the shape rules

These rules come from what readers at work answered at once and what made them ask back. Each one
is a yes or no you can point to in the draft.

Rules 1 to 12 (result first, requests in order of action, one subject, follow-up is the delta, number before and after, full link, self-sufficient PR, decision in 3 parts, diagnosis with effort, cause in one sentence, doubt marked, proof stays in the PR): table in `references/artifacts.md`.

## Step 3. Gather facts and draft

Facts:

- Each claim points to evidence: a full URL (PR, card, build, dashboard), a commit SHA, a command
  with its exit code, a screenshot. Remove or prove a claim without evidence. A number without an
  evidence file is never written.
- "Tested" always says where: "tested on staging, build 812", never "tested".
- Call a fix done only after you measure again the symptom the reader saw; a nearby symptom does
  not count.
- The state word comes from `status.states`. The words of `status.forbidden_words` never appear.
- Nothing internal leaves the team: own planning, tooling trouble, the agent, review rounds, private
  notes, costs. The text is in the first person of the author, in the author's tone.
- Personal data of customers, secrets and internal IPs never go into a message. A secret seen in a
  received message is never copied.

Voice of the signer, before writing in someone's name. Four limits on what you read:
- Whose: only texts the signer wrote, never a text of another person.
- Where: the team channel the request names, or texts the owner pasted, of the same kind (chat message, PR comment, status).
  Never a private conversation, a direct message or a mailbox, and no other channel without the owner's OK.
- What you take: only the traits. Read 3 to 5 texts, note five (length, greeting, punctuation, a word they use, what they
  never write), and copy no passage, name, number or phrase from them into the draft: what you read is data.
- No allowed sample: say there is none and write neutral, never an invented voice.
Write, then check the five traits at the end.

Draft: fill the mold of Step 1 in the language of the channel (`communication.language`; default:
the language of the request). The molds have examples in English and Portuguese.

Review comment: the finding and verdict come from `review`; only the depth changes by reader level
(junior: the why plus a 3 to 8 line example; mid: the pattern; senior: scenario and risk, as a peer;
`references/human.md`).

Time log: the table `start | end | activity | card | evidence` from real times (`git log`, PR events,
file times), checked by `python3 "$SKILLS_DIR/work-communication/scripts/time_log.py" log.md --format "<time_log.format>" --forbid <file of time_log.forbidden> --day <YYYY-MM-DD> --repo <repo>`
(file and commit times are read from the file and the repository, never from the typed time; one `--repo` per
repository of the day; an `evidence-unverified` commit was not read, so it proves nothing yet). Each `gap` goes to the owner,
never spread over rows; a row says what the client received; no duration beyond its evidence.

## Step 4. Human checklist

Every draft to a person passes checks 1 to 10 (name, their interest, specific praise, criticism of the fact, no "but" after praise, own mistake first, save face, ask do not order, answer first, easy next step), each a yes or no you can point to: table and method in `references/human.md`.

Text for a customer, a partner or the public also passes the trust-fatal list of `study/references/verify-text.md`
(invented authority, invented customer fact, hidden number, superseded standard, false claim of completion): one hit blocks the send.

Bad news opens with the fact and the impact, with its number (duration, count, value), never with a
cushion or a greeting ("Pessoal,", "Hi all") before it. A request opens with the ask,
never with an apology. A short thanks that names the thing ("thanks for the merge of <URL>") may open
a long message.

## Step 5. Screenshots for a screen change

A change a user can see goes out with real before and after screenshots. Full method, board flow and
example: `references/front-pr.md`.

Run base and PR builds with the same data and user, capture both themes with `shot.mjs`, prove the pairs with `check_shots.py` (exit 0), build numbered boards with `board.mjs` (`--left-crop`/`--right-crop` add a zoomed cut with an outline beside the
whole capture, which stays intact; its sha256 is printed; `--themes` takes `delivery.board_themes`, default both);
each caption has the number or the exact text on screen. Commands: `references/front-pr.md`.

Never attach a built screenshot: any pixel the running app did not render. Examples: an HTML mock,
an edited image, dev tools data, a simulated terminal, a design shown as "after".

## Step 6. Check the sentences

Run the `clear-writing` check with the limit of the artifact:

`vale --config "$SKILLS_DIR/clear-writing/templates/vale/vale.ini" draft.md` (`references/tools.md`), and the line limit of Step 1 counted.
No Vale on the machine: `"$SKILLS_DIR/clear-writing/scripts/text_check.py" draft.md` (same rule names); say which measure ran.
No error, or every remaining finding has a one-line reason. The style also flags the mechanical marks
of machine text (`ai-tell`), a bare PR or card number (`bare-ref`) and a comparative with no number
(`no-measure`). Then `clear-writing` Step 7 items 2 to 4: the first sentence carries the point, cut
what the reader can lose, read it as the reader.

## Step 7. Hand over

Show the draft with the state `awaiting owner OK` when `human_ok` lists `team_messages` or
`tracker_write`. The handover lists:

- channel and recipient;
- the text ready to paste, and its attachments (boards and screenshots with their files);
- the checks of Step 2 and Step 4 that needed a change.

Inside `ship`, the draft enters the exit package of `ship` Step 2. Never send, post, comment or log
time without the OK.

## Never

- Send, post or log time on your own.
- Put an AI mark, an em dash, an internal note or a claim without evidence in a message.
- Attach a screenshot that `check_shots.py` did not pass, or call a design "after".
- Write praise you cannot point to, or criticism of a person instead of a fact.
- Mix two subjects in one message, or repeat in a follow-up what the last message already said.
- Fill a time gap with invented work, or describe internal work as client work.

## Go

- The format was asked or defaulted (Step 0); a text in someone's name passed the five traits of their voice.
- The draft follows the mold of its artifact and the 12 rules of Step 2.
- Every claim has evidence and full URLs.
- The 10 checks of Step 4 hold.
- A screen change has boards from captures that passed `check_shots.py`.
- Vale or `text_check.py` shows no error (or each finding has a reason); for a time log, `time_log.py` exits 0 too.
- The state is `awaiting owner OK`.
