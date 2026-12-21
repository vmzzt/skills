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
- Before you start: access, tools and state needed, as a list. The first step comes right after it: context
  goes after the steps or in an explanation page.
- Steps: numbered, one action each, the expected output after every command that prints one
  ("Output: `migrated 3 tables`").
- A step that destroys or changes production data starts with a warning line that holds the way back
  command, before the command itself.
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
| Every relative link and anchor resolves | `lychee --offline --include-fragments docs/ README.md` |
| Every code block names its language, so it renders and can be linted | markdownlint-cli2, rule `fenced-code-language` |
| A page that ages carries `<!-- verified: YYYY-MM-DD -->` and is read again within 180 days | by reading, at review: a date past its age is a finding |
| A command the reader will paste runs as written | block after `<!-- doc-test -->`; a CI job of the project runs it on a throwaway machine. No job: run it by hand and say so |
| A doc change that changes behavior is reviewed with the code | the PR holds both; review reads the doc as a user |
| External links | lychee without `--offline`, in CI |

## Before and after

| Before | After |
|---|---|
| "This project is a powerful and flexible solution for managing your exports in an efficient way." | "Exports orders to CSV and S3 on a schedule. For the finance team." |
| "Para rodar o projeto é necessário ter algumas dependências instaladas." | "Requisitos: Node 22, PostgreSQL 16, Docker 27." |
