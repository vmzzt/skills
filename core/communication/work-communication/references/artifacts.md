# Artifacts and shape rules

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Artifact | Mold | Limit | Must carry |
|---|---|---|---|
| PR description | `templates.md` PR | sections of `pr.body_sections` | card URL, effect for the user, how to test, deploy order, rollback, out of PR |
| Screen-change PR or card | `front-pr.md` | 1 sentence + numbered boards | real before and after, both themes, measured number, test, error found |
| Review comment | Review comment | 1 finding per comment | severity, file:line, what breaks, why, fix, how to check |
| Card update | Card update | 8 lines plus attachments | state word, full PR URL, cause, what changed, where tested, screenshots |
| Diagnosis | Diagnosis | 4 lines | problem with a number, cause, fix, effort in hours |
| Decision for someone | Decision | 3 lines | context, closed question, recommendation with reason |
| PR list for the team | PR list | 1 line per PR, grouped by card | card, type, full PR URL, state word, what is missing |
| Time log | Time log | 1 row per delivered activity | card id, real start and end, evidence |
| Status to the owner | Status to the owner | 1 line + 1 table | every open front, decisions numbered |
| Team status | Team status | 5 lines | state word first, blockers first, full URLs |
| E-mail | E-mail | subject + 7 lines | the point in the subject, the ask in line 1, a date |
| Chat message | Chat | 2 to 4 lines | what happened, what the reader does, links |
| Release announcement | Release | 10 lines | what changes for the reader, action needed, date |
| Bad news | Bad news | 6 lines | fact, impact, what we did, next date, what we need |
| Request | Request | 5 lines | the ask, deadline, what is prepared, the smallest action |

## Format by kind

Default: short text in the channel the reader already uses. Another format only when the person asked or the reader receives it that way.

| Kind of text | Default format | Document, PDF, sheet or deck when |
|---|---|---|
| Message, status, bad news, request | text in the channel (2 to 6 lines) | never; a long one becomes a link |
| PR, card update, review comment | text in the PR or the card | never |
| E-mail | e-mail body | an attachment was asked for |
| Time log, hours | the table in the tracker format | the client asked for a sheet |
| Report, diagnosis, study | 3 to 10 lines in the channel, with the link to the evidence | the reader files it or signs it: ask |
| Release announcement | text in the channel of the users | a page was asked for |

"A report for <person>" with no format: ask one closed question (`text in <channel>` or `<document>`) before writing.

## Shape rules

| # | Rule | Yes when |
|---|---|---|
| 1 | Result first | line 1 says what happened, changed or is needed, with its number |
| 2 | Request in order of action | several asks are numbered in the order the reader acts; each item has its link or command |
| 3 | One subject per message | a second subject is a second message |
| 4 | Follow-up is the delta | a follow-up has only what is new or missing; nothing from the last message repeats |
| 5 | Number before and after | an improvement shows the measured number before and after, same cut; no adjective in its place |
| 6 | Full link | every PR, card and build is a full URL; never "PR 31" or "#85" alone |
| 7 | Self-sufficient PR and card | deploy order with the risk of the reverse order, rollback, and "out of PR" with the reason |
| 8 | Decision in 3 parts | context in 1 or 2 sentences, a closed question, a recommendation with its reason |
| 9 | Diagnosis with effort | problem, fix, effort in hours; without the effort the team cannot decide |
| 10 | Cause in one sentence | the cause, then the fix; no story of the investigation |
| 11 | Doubt marked | what was not tested says so: "Not tested: X; this comes from reading the code" |
| 12 | Proof stays in the PR | a chat message carries no test narrative and no technical why; it links the PR |
