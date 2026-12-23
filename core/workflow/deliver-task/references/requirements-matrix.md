# Requirements matrix (template)

Copy to `records.matrix` from the profile (default `.agent/matrix/<task>.md`). One file per task. The matrix is the single source of
"what must be true at the end"; every gate writes its evidence here. `scripts/check_matrix.py` checks
the structure.

The copyable template is `references/matrix-template.md` (same file as `templates/requirements-matrix.md` in
the skills repository). Create the matrix from it with `"$SKILLS_DIR/deliver-task/scripts/new_matrix.py" <task> --title "<title>" --base <base>`; do not retype it.
Sections in order: `## Sources`, `## Brief` (the one heading name used by `task-intake`, `deliver-task` and
`check_brief.py`), the size and risk lines, `## Requirements`, `## Discovery`, `## Open questions`,
`## Out of PR`.

Rules:

- The brief comes first: `task-intake` writes it and `check_brief.py --stage approved` checks it.
- "Source" quotes the sentence verbatim. Paraphrase hides missing scope.
- A blocking open question without answer blocks the spec approval.
- The approval line is `Spec approved by owner at:`, or the label of `records.matrix_approval_line`.
- State per row uses the profile status states. A row is closed only with an evidence link.
- Before the exit package: table "item of the request x PR x state". Any item not delivered goes to
  "Out of PR" and to the first line of the status as an external blocker or cut scope.

## The written request as the spec

`new_matrix.py --request <file> --link <where it is>` writes this part; `check_brief.py` and `check_matrix.py` read the same
line and the same table, so nothing is written twice (rules: `check_matrix.py --help`).

- `> src 1, verbatim:` holds the text of the owner, unedited but for a secret or personal data; row 1 of `## Sources` has
  the link and the author role `owner`; `Request is the spec: src 1 sha256:<12 hex>` takes the place of the approval line.
- `## Request items` has one row per item (`# | Rule | Value | Proof`), each cell in the exact words of the text. Every
  sentence of the text, title and prose too, is quoted whole in a row or in "Out of PR" with its reason (context, title,
  where it went); a sentence with two asks may take two rows. A rule cut to a word or two quotes nothing.
  The proof says how it is checked (a value, a quoted text, a path, a state, a command or a measure) and is no piece of the
  rule or of the value.
- Each REQ row reads `request <item>` in Source and names the test or the `command` that proves it. No scenario is needed.
- Risk R3, money, or another system in D3 (any of the three): `--spec <file>` too, `External effect: none` under the title, or the effects
  and `## Writes` closed (`spec-bdd` step 3). The request frees the second OK, never the declaration of what is written.
- A value or a proof is missing: ask the owner once. The answer joins the quoted text with its date, and the hash is taken again.
