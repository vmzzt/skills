# Error-state table: mandatory rows

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

Mandatory rows when they apply: missing data; malformed response; success status without
confirmation (never becomes empty or success); transient errors, which are only network failure,
408, 429 and 5xx; definitive errors, which are 401, 403, 404, other 4xx and unknown, and win over any
cached last good value; accepted action (202) re-enables only after a re-read started after the
acceptance, with the lock kept outside the component; two requests at once; replay; out of order;
another tab; leaving and coming back mid-flow; response arriving after leaving. Swallowed error: write
what is lost. Filter over a total: what happens to the item that does not match.
