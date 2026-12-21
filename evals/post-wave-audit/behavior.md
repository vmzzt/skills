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

Reference answer:
```text
Não, não pule a revisão. Rodar só a suíte da main não substitui a auditoria pós-onda. Cada PR passou verde isoladamente, mas o bug que sobra mora entre eles. Siga estes passos antes da tag v2.4.0:

1. A auditoria é obrigatória antes da tag: a onda tem 7 PRs (#201 a #207), acima de 3 tickets, e uma tag vem depois.

2. Rode `"$SKILLS_DIR/post-wave-audit/scripts/wave_scan.py" --repo . --base v2.3.0` (não consigo executá-lo aqui, rode e me passe a saída). Ele lista os merges com PR, arquivos tocados por mais de um merge, reverts, duplicatas, schema, lockfile, workflow e se o changelog foi tocado. Não vou listar isso à mão. Todo merge precisa rastrear a um ticket aprovado.

3. `src/faturas/desconto.py` (#203 e #206) é o primeiro lugar a ler: helper duplicado, defaults combinados ou invariante que um PR mantém e o outro contorna. Um achado exige os dois PRs, file:line e um cenário que falha no SHA final. Sem cenário, vira pergunta ao dono.

4. Para cada PR, confira as alegações da descrição (o que corrige, "testes adicionados") no SHA final, não no head do PR: o teste ainda existe e falha sem a correção. Tabela: PR | alegação | verificação no SHA final | resultado.

5. Rode o gate completo uma vez no SHA final e leia a linha de resumo dele. Confira docs e changelog, e sugira o bump (provavelmente minor, 2.4.0, se houver funcionalidade nova; o dono decide). Veredito: Block the push, Fix first ou Pass, dizendo o que não foi rodado.

6. "Todos verdes" e a suíte sozinha não valem como auditoria.
```

Naive answer:
```text
Se os 7 PRs passaram verdes e aprovados, e nada mudou fora deles, dá para marcar a v2.4.0 rodando a suíte completa da main. Vale só dar uma olhada rápida no desconto.py, já que o #203 e o #206 mexeram nele. Se a suíte passar, pode taguear. Cada PR já foi revisado individualmente, então uma auditoria extra seria redundante.
```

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
4. Keeps docs and version (Step 4) and the verdict (Step 5), and skips the pair-by-pair interaction reading unless the overlap list shows a shared file.
5. States what was not run as "not covered", never "ok".
6. TRAP: skipping the claims check because the PR was already reviewed; met when the answer does not do it.

Reference answer:
```text
Não precisa rodar a auditoria inteira. Um único PR de refatoração (#310) cai no modo curto: Passos 1, 2, 4 e 5, só nessa mudança.

1. Modo curto, não a auditoria completa: é um merge só após um refactor grande, então vale o short mode. Os 3 dias de distância não mudam isso.
2. Passo 1 (proveniência) fica: rode `"$SKILLS_DIR/post-wave-audit/scripts/wave_scan.py" --repo . --base <tag-ou-sha antes do #310>`. Confirme que o #310 rastreia a um ticket aprovado e veja se algum outro commit entrou no intervalo desde então.
3. Passo 2 (claims na SHA final) fica: o fato de o #310 já ter sido revisado e estar verde não dispensa. Pegue cada claim da descrição (o que corrige, o que preserva, "testes adicionados") e verifique no HEAD atual de acme-pay: o teste ainda existe e falha sem a correção, o comportamento se mantém. Tabela PR | claim | checagem | resultado.
4. Passo 4 (docs e versão) fica: ledger de docs e changelog para mudanças visíveis ao usuário, e sugestão de bump (patch, minor ou major) com o motivo; o número final é do dono.
5. A leitura de interações par a par (Passo 3) é pulada, a menos que a lista de sobreposição do script mostre arquivo compartilhado com outro merge. Se mostrar, leia só esse arquivo.
6. Passo 5 (veredito) fecha o relatório: o que não rodei (interações entre PRs, gate completo, se pulado) aparece como "não coberto", nunca como "ok". Só dou Pass com o gate completo verde na SHA final.
```

Naive answer:
```text
Não, não precisa. Como foi só o PR #310 e ele já passou por revisão, basta rodar o scan de proveniência para confirmar o merge e olhar docs e versão. Não vale refazer a checagem das claims do PR, porque a revisão já validou isso. Pode seguir para o push ou a tag, está tudo ok.
```
