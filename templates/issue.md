# <Imperative title of the task>

## Request (3 lines)

- What changes:
- For whom:
- How it is proven:

## From a screenshot or a bug report

The exact pair the screenshot shows: element, state (theme, zoom, language, role), viewport width.

## Definition of ready

- [ ] Business rules touched, each with the test that guards it, or `MISSING` when none exists yet.
- [ ] Threat table when a route, stored data, integration, job or permission is born (or "not applicable").
- [ ] Decision record open when the decision is irreversible or expensive to undo.
- [ ] Plan: files, tests that are born, contract, migration and environment changes, what is out, how it is proven.
- [ ] Machine load checked when the task opens a heavy suite or more than one subagent.

## Estimate

Agent execution hours (not calendar days), counting parallel fronts. What depends on a third party
(approval, access, a machine turned on) is listed apart from the hours.

## Definition of done (filled at close)

- [ ] Test named after the behavior; regression proven red without the fix.
- [ ] Local gate green on the final code state.
- [ ] PR open, review closed, CI green on the right commit.
- [ ] Deployed and proven (command, screenshot or journey script).
- [ ] Rules index updated; decision record closed when applicable.
