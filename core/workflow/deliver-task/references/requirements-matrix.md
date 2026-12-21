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
