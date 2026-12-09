# Documentation: README, how-to, runbook prose

The sentence rules of `SKILL.md` apply to every line. This page adds the shape of each document.
The four types come from a public documentation framework (`sources.md`): a page does one job.

| Type | Reader wants | First line says | Never contains |
|---|---|---|---|
| Tutorial | to learn by doing, once | what they will have at the end | options and edge cases |
| How-to | to do one task now | the task, in imperative ("Restore a backup") | theory longer than 2 lines |
| Reference | to look up one fact | what the page lists (flags, env, endpoints) | narrative, opinions |
| Explanation | to understand why | the question it answers | step lists |

A page that mixes two types is split, and each half links to the other.

## README

Order, each item one screen or less:

1. One sentence: what this is and for whom. No slogan.
2. The first command that shows it working, with its expected output.
3. Requirements with versions (runtime, database, tools).
4. Install and run, numbered, copy-paste ready.
5. Configuration: a table `variable | default | what it changes | required`. Names only, never values
   of secrets.
6. How to test, how to contribute, where to ask.
7. Links to the deeper docs (architecture, decisions, runbooks).

Checks: a new teammate runs items 2 to 4 on a clean machine without asking anyone; every command was
run before it was written down; every version and URL has a date or a tag.

## How-to

- Title in imperative, with the object: "Rotate the signing key".
- Before you start: access, tools and state needed, as a list.
- Steps: numbered, one action each, the expected result after the step that produces one
  ("Output: `migrated 3 tables`").
- A step that destroys or changes production data starts with a warning line and the way back.
- End: how to confirm it worked, and what to do if it did not.

## Runbook prose

The sections of an alert runbook (what it means, how to confirm, first actions, escalation) belong to
`observability`. Here, the prose inside them:

- First actions are commands, not advice: "Run `kubectl rollout undo deploy/api`", not "consider
  rolling back".
- Each action says how to see that it worked.
- A threshold or limit is a number with its unit.
- Written for someone woken at 03:00 who never saw the system: no internal nickname, no "as usual".

## Decision record prose

The sections belong to `decision-record`. Context in 3 to 6 sentences, each with a fact and a source;
the decision as one imperative sentence.

## Docs as code

Documentation lives in the repository, changes in the same PR as the code it describes, and passes a
check like code does.

| Rule | Check |
|---|---|
| Every relative link and anchor resolves | lychee (`broken-link`, `broken-anchor`) |
| Every code block names its language, so it renders and can be linted | `no-language` |
| A page that ages carries `<!-- verified: YYYY-MM-DD -->` and is read again within the age limit | `stale` (default 180 days, `--max-age`) |
| A command the reader will paste runs as written | block after `<!-- doc-test -->`, extracted by `--extract DIR` and run in CI on a throwaway machine |
| A doc change that changes behavior is reviewed with the code | the PR holds both; review reads the doc as a user |
| External links | not fetched here (offline); the link checker of the profile runs in CI |

## Before and after

| Before | After |
|---|---|
| "This project is a powerful and flexible solution for managing your exports in an efficient way." | "Exports orders to CSV and S3 on a schedule. For the finance team." |
| "Para rodar o projeto é necessário ter algumas dependências instaladas." | "Requisitos: Node 22, PostgreSQL 16, Docker 27." |

## Documentation

README, how-to and runbook prose follow `references/docs.md`:

- One document type per page: tutorial, how-to, reference or explanation.
- The first screen says what it is and gives the first command.
- Every command is ready to copy and shows its expected output.
- Anything that ages carries a date or a version.
- How-to and runbook: the title names the task and the first step follows the prerequisites list;
  no overview or context paragraph before the first step (context goes after, or in an explanation
  page). Steps numbered, one imperative action each, the expected output after EVERY command that
  prints one. A step that deletes or changes production data starts with a warning line that holds
  the way back command, before the command. The page ends with how to confirm it worked and what to
  do if it did not.
- Docs are code: lychee finds broken links, markdownlint-cli2 finds code blocks without a language
  and broken structure; both exit 0 before the PR (`references/tools.md`). A `<!-- verified: date -->`
  marker past its age is a finding of the review. A runnable example sits after `<!-- doc-test -->`
  and CI runs it in a throwaway environment, so a command in the doc runs as written.
