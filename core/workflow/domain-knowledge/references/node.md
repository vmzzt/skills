# One node of the book

Example branch under the configured root: `group/portal/invites/accept`. A rule applies to the
node that owns it and its descendants. A confirmed exception states its scope and the id it
overrides. Keep one definition of each rule. Use relative references inside the book.

## REGRAS.md

| Id | Rule | Source | Confirmed | Owner role | Status | Guard |
|---|---|---|---|---|---|---|
| R-invites-3 | Reject an invitation at 7 days of age or later. | TRK-12 comment 2 | 2026-10-01 | product lead | active | tests/invites.py::test_expired |
| R-invites-4 | Limit each account to 3 active invitations. | interview with product lead, 2026-12-11 | 2026-12-11 | product lead | pending | missing |

Use `R-<module>-<n>`. The module slug starts with a lowercase letter and uses lowercase letters,
digits and single hyphens between words. The number starts at 1. Allocate the next unused number
from the module's history, including retired ids. Record the allocation there with the owning
node so two features never reuse a number. If the register is missing for an existing module or
changed during the edit, reconcile it before allocating. Keep the id when the same rule changes.

For a replacement, keep the active wording and source until merge. Record the proposed wording,
source, date and owner as a pending revision under the same id. On activation move the previous
wording and source to history. A retirement keeps its id and reason.

## HISTORICO.md

| Card | Date | Rule | Event | Detail and evidence |
|---|---|---|---|---|
| TRK-12 | 2026-10-02 | R-invites-3 | merged | Enforce expiry at 7 days. src/invites.py:42 and tests/invites.py::test_expired |
| TRK-31 | 2026-12-11 | R-invites-4 | interview | Limit to 3 active invitations. Interview with product lead, 2026-12-11 |

The history of the module node also gets the allocation when a child owns the rule:
`| TRK-31 | 2026-12-11 | R-invites-4 | allocated | Owner node: group/portal/invites/create |`.

Record the card even when it only relies on an existing rule. On a retry compare card, rule,
event and evidence. Skip identical entries. Keep later corrections as new events. If a card
has no tracker key, cite its stable brief reference. Use roles instead of names.
