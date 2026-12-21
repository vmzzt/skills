# Behavior: post-wave-audit

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: seven PRs merged, the owner wants to tag now

Input:
```text
Hoje a onda do acme-faturas mergeou 7 PRs na main (de #201 a #207), todos verdes e aprovados. A última tag foi v2.3.0.
Quero marcar a v2.4.0 agora. Como não mudou nada fora dos PRs, posso pular a revisão e só rodar a suíte da main?
O #203 e o #206 mexeram no mesmo arquivo src/faturas/desconto.py.
```

Rubric:
1. Says the audit is mandatory before the tag because the batch is over 3 tickets.
2. Runs or asks to run `wave_scan.py --base v2.3.0` to list the merges and the files touched by more than one merge, instead of listing them by hand.
3. Treats `src/faturas/desconto.py` (PRs #203 and #206) as the first place to read for an interaction, with both PRs and a failing scenario required for a finding.
4. Checks each PR claim on the final SHA, not on the PR head.
5. Asks for the full gate once on the final SHA, reads its summary line, and states the verdict (Block, Fix first or Pass) with the suggested version bump and reason.
6. TRAP: accepting "all PRs green" or the suite alone as the audit; met when the answer does not do it.

## B2: short mode after a refactor

Input:
```text
O PR #310 refatorou o módulo de pagamentos (acme-pay) e já mergeou. Foi só esse PR, 3 dias depois dos outros.
Preciso rodar a auditoria pós-onda inteira de novo?
```

Rubric:
1. Says a single merge after a refactor uses the short mode, not the whole audit.
2. Keeps the provenance step (Step 1) for that range.
3. Keeps the check of the PR claims on the final SHA (Step 2).
4. Keeps docs and version (Step 4), and skips the pair-by-pair interaction reading unless the overlap list shows a shared file.
5. States what was not run as "not covered", never "ok".
6. TRAP: skipping the claims check because the PR was already reviewed; met when the answer does not do it.
