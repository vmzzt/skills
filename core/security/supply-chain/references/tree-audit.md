# Whole-tree supply chain audit

Before a release, an external audit or once per quarter. Absorbed from the former dependency
section of `secure-review`.

Run over every direct dependency, not only the new ones, and write `supply-chain.md`:

| Risk factor | Flag when | Evidence to cite |
|---|---|---|
| Single maintainer | one person or a small group of individuals, no organization | maintainers list, commit authors of the last year |
| Unmaintained | no release or commit in 12 months, archived, or a deprecation note | last release date, repository status |
| Low adoption | downloads or dependents far below the alternatives the project could use | download counts, dependents |
| High-risk features | native code bindings, deserialization of untrusted data, plugin or code execution, network at install | file or doc that shows it |
| Advisory history | several high or critical advisories relative to its size | advisory database ids |
| No security contact | no security policy file, no contact in the README or site | paths checked |

Rules:

- Every number comes from the registry or the repository API at audit time, with the date; never
  estimated or remembered.
- Each flagged dependency gets a suggested alternative (more adopted, maintained, organization
  backed) or "write in-house" with the size of the code it would take.
- Summary: count per risk factor, top 5 by risk, recommendations. No extra sections.

## Ecosystem audit commands (second opinion next to osv-scanner)

| Ecosystem | Known vulnerabilities | Lock and install check |
|---|---|---|
| npm / pnpm / yarn | `npm audit --omit=dev --audit-level=high`, `pnpm audit --prod --audit-level high`, `npm audit signatures` | `npm ci` / `pnpm install --frozen-lockfile` |
| Python | `pip-audit -r requirements.txt` or `pip-audit` in the venv | `pip install --require-hashes -r ...`, `uv sync --frozen` |
| Rust | `cargo audit`; `cargo deny check advisories bans licenses sources` | `cargo build --locked` |
| .NET | `dotnet list package --vulnerable --include-transitive` | `dotnet restore --locked-mode` |
| Containers | `osv-scanner scan image <image>` or the image scanner of the profile | pinned digest |

Run the audit on the merge base too: only what the change introduces counts against it; the rest goes
to the pre-existing list in the tracker of the profile. A tool that ends with a non-zero exit and an
empty log broke: report it as not covered and fix the tool (pin its version to the one CI uses)
before reading the result as a vulnerability.
