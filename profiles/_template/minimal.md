# Project profile (minimal)

Copy to `.agent/profile.md`. The block has 9 lines: 8 required, and the optional `quality` line. Fill the 8; every field you leave out, a skill asks for once.
The full list of fields is `profile.md` next to this file. Never write a secret here.

```yaml
project: {name: "my-app"}
stack: {adapter: "typescript"}          # typescript | python | rust | csharp
gate: {area_tests: "npx vitest run {area}", pre_pr: "npm run check"}
records: {matrix: ".agent/matrix/<task>.md"}   # default; change it to keep the matrix elsewhere
tracker: {tool: "", token_env: ""}      # tool name and the NAME of the token variable; empty = no tracker
branch: {base: "main", pattern: "{type}/{card}-{slug}"}
pr: {target: "main", title: "{type}: {summary}"}
quality: {baseline: ".quality/baseline.json"}   # optional: turns on the ratchet of quality-gate
human_ok: [spec, push, pr, tracker_write, merge_r3, deploy_production, destructive]
```
