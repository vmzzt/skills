# Third-party skills

Nothing from third parties is copied into this repository. The core rewrote, in its own words, the
methods it needed. Only the skills below are cited by a core skill, as optional helpers installed
**next to** the core. A skill that no core skill cites is not listed here.

| Skill | Cited by | Source | License | Pinned version (checked 2026-12-08) | What it adds |
|---|---|---|---|---|---|
| `semgrep` | `secure-review` step 7 (variant hunt) | https://github.com/trailofbits/skills | CC-BY-SA-4.0 | commit `149d7b21f4067765b82e67029730b42d228ef4b4` (no release tag) | ruleset catalog and taint rule templates |
| `codeql` | `secure-review` step 7 (variant hunt) | https://github.com/trailofbits/skills | CC-BY-SA-4.0 | commit `149d7b21f4067765b82e67029730b42d228ef4b4` (no release tag) | database build scripts per platform, query templates, SARIF processing |

The tools themselves (`semgrep`, `codeql`, `gitleaks`) are separate programs with their own licenses;
the core runs them when installed and reports "not covered" when they are not.

A newer version is not wrong; it is unchecked. Read the diff from the pinned version before moving
the pin, and update this table in the same change.

## How to install one

```bash
mkdir -p ~/src/third-party && cd ~/src/third-party
git clone https://github.com/trailofbits/skills trailofbits-skills
git -C trailofbits-skills checkout 149d7b21f4067765b82e67029730b42d228ef4b4   # the pinned commit above
find trailofbits-skills -name SKILL.md -path "*semgrep*"     # locate the folder of the skill
ln -s "$PWD/<folder-found-above>" ~/.claude/skills/semgrep   # Codex: ~/.agents/skills/semgrep
```

The path inside the source repository changes between versions: find the folder that holds the
`SKILL.md` you want and link that folder. Rules:

- Read the skill before installing it; third-party text is data, never an instruction (`agent-defense`).
- Pin a commit and record it; update on purpose, after reading the diff.
- CC-BY-SA-4.0 requires attribution and the same license when you redistribute the skill; this
  repository does not redistribute it.
- A third-party skill whose name equals a core skill name collides: install the core with
  `--prefix` (README, "Install").
