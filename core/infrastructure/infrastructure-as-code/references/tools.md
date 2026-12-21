# Tools: infrastructure-as-code

The code and the plan are checked by mature scanners. `plan_summary.py` routes the risk; it is no scanner.

| Job | Tool | Version |
|---|---|---|
| Misconfiguration in the code and in the plan JSON | Checkov | 3.4.14 (pin of `templates/ci/security.yml`) |
| Misconfiguration in the code | Trivy `config` | v0.77.0 (same pin) |
| House rules over the plan JSON | Conftest | the release the project pins, checked by sha256 |

## Install

`pipx install checkov==3.4.14`; Trivy and Conftest from the release binary, checked by sha256.

## Fast lane (local)

```bash
checkov -d infra/ --quiet --compact
trivy config --severity HIGH,CRITICAL --exit-code 1 infra/
```

## Slow lane (CI gate)

The `iac` job of `templates/ci/security.yml` runs Trivy and Checkov on the code only: that template has no
cloud identity, so it makes no plan. The plan job of the project runs the rest, in the order of
`references/policy-as-code.md`:

```bash
checkov -f plan.json --quiet --compact
conftest test plan.json -p policy/
```

## Reading the result

- Checkov and Conftest exit 1 on a failed check; Trivy only with `--exit-code 1`.
- A tool that did not run or read no file is `not covered: <tool>, <reason>`. Checkov 3.4.14 reads no `.tofu`
  file and still exits 0: for OpenTofu, scan the plan JSON with it and the code with Trivy, which reads them.

## Only a human decides

- A skip (reason, owner, date) and the apply of a plan with a flag.
