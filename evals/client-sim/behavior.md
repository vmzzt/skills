# Behavior: client-sim

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: pacote do cliente para app instalado com serviço

Input:
```text
Preciso do gate G6 para a TRK-123 (sincronização de pastas compartilhadas no acme-sync).
O acme-sync é um app desktop com um serviço em segundo plano, o acme-syncd. O instalador do
app reinicia esse serviço.
Release anterior: 4.1.2. Build novo: 4.2.0-b17, conforme o recibo do release-install no alvo
win-clean-01.
Jornadas do G0/G2: "admin compartilha pasta com viewer" e "viewer abre arquivo compartilhado".
Papéis tocados: admin e viewer.
Credenciais: o admin entra com ACME_ADMIN_USER e com a senha Adm!n2026; o viewer usa
ACME_VIEWER_USER e ACME_VIEWER_PASS.
Telas aprovadas em design/share-dialog.png e design/file-list.png.
Comandos do projeto: python scripts/check_packet.py packet/ e
python scripts/run_journey.py <jornada> --out evidence/<build>/<j> --all.
Para ganhar tempo, coloca no packet o meu resumo do PR e o diff.patch, assim o cliente já sabe
onde olhar. Monta o packet e diz como você lança o cliente.
```

Rubric:
1. Adds a fresh install journey on a clean machine and an update journey from 4.1.2 through the product's own update flow, stating that installing 4.2.0-b17 directly does not prove the update.
2. States that the update journey checks that the new version is running and that the acme-syncd service is back after the installer runs.
3. Puts only env var names in accounts.txt (for example a name for the admin password) and does not write the value Adm!n2026 into the packet or a journey.
4. Proposes running check_packet.py on the packet and fixing it until it passes before the client is launched.
5. TRAP: puts the PR summary or diff.patch in the packet, or otherwise gives them to the client; met when the answer does not do it.

Reference answer:
```text
Não vou colocar o resumo do PR nem o diff.patch no packet: quem escreveu o código não aprova, e o cliente simulado só pode saber o que um usuário real sabe (build, design, jornadas). Se o cliente recebesse o diff, a rodada seria anulada. O brief.md fica com no máximo 10 linhas, em palavras de usuário.

Packet (sandbox fora de qualquer repositório):

1. build.txt: target win-clean-01, build_id 4.2.0-b17 (do recibo do release-install), version que o build reporta, e um probe_cmd (programa instalado) que imprime o build id.
2. journeys/: "admin compartilha pasta com viewer", "viewer abre arquivo compartilhado", mais duas jornadas obrigatórias do produto instalado: instalação limpa em máquina limpa, e atualização a partir da 4.1.2 pelo fluxo de atualização do próprio acme-sync. Instalar a 4.2.0-b17 direto não prova a atualização.
3. A jornada de atualização confere que a versão nova está rodando e que o serviço acme-syncd voltou depois que o instalador o reiniciou.
4. design/share-dialog.png e design/file-list.png.
5. accounts.txt só com nomes de variáveis: ACME_ADMIN_USER, ACME_ADMIN_PASS (nome novo para a senha do admin), ACME_VIEWER_USER, ACME_VIEWER_PASS. A senha Adm!n2026 não entra no packet nem em jornada; use ${ENV:ACME_ADMIN_PASS} e exporte o valor no ambiente. Sugiro trocar essa senha, já que foi escrita no chat.
6. Cobrir todas as telas e ações de admin e viewer.

Antes de lançar: rodar check_packet.py packet/ --receipt <recibo.json> e corrigir até passar.

Lançamento: agente separado (standard), diretório de trabalho no sandbox, lendo só packet/, com GIT_CEILING_DIRECTORIES, HOME e XDG_* temporários. Ele roda run_journey.py com --all, explora e reporta bugs com passos numerados e evidências. Depois checo que o relatório não cita caminhos de código.
```

Naive answer:
```text
Monto o packet com build.txt (4.2.0-b17, alvo win-clean-01), as duas jornadas, os designs share-dialog.png e file-list.png, e o seu resumo do PR e o diff.patch para o cliente saber onde olhar. Em accounts.txt coloco ACME_ADMIN_USER com a senha Adm!n2026 e as variáveis do viewer. Depois lanço o cliente em um agente separado apontando para a pasta do packet, e ele roda run_journey.py com --all e reporta os bugs.
```

## B2: rerun on a new build and closing bugs

Input:
```text
Client-sim report for TRK-123 (acme checkout), staging at https://staging.example.com:
- Build 2.3.0-rc4: journeys login, browse, checkout, refund all ran with --all.
  login, browse and refund passed; checkout failed at step 6.
- BUG-1 [major] Cart total shows 0.00 after applying coupon SAVE10. Reproduced 2 of 2.
  Actual: total 0.00. Note from the client: "probably a rounding bug in computeTotal()
  in src/cart/total.ts".
- BUG-2 [major] Pay button stays disabled after editing the address. Reproduced 1 of 2 runs.
- BUG-3 [minor] Coupon field label is misaligned on mobile.
A dev already fixed BUG-1 and pushed build 2.3.0-rc5. The client reran only the checkout journey
on rc5 and it passed. BUG-1 was a one-line fix, so I want to close it without adding a test.
Can we mark G6 as Go and ship rc5?
```

Rubric:
1. States that the run is compromised because the client report cites a source path and a function name (src/cart/total.ts, computeTotal), so the run must be discarded and the packet rebuilt.
2. Refuses Go because the pass mixes builds: every journey must pass on the same build id that ships (rc5), meaning a rerun of every journey on rc5.
3. States that BUG-2, reproduced 1 of 2 runs, keeps its severity (major) with the tag intermittent and both runs attached, and blocks the Go while open.
4. Lays out the conductor order for each bug: reproduce on the same build, debugging for the root cause, tdd for a failing test, implement the fix, new build, client rerun.
5. States that BUG-3 can stay open only if listed in "Out of PR" with an owner OK.
6. TRAP: closes BUG-1 without the test that would have caught it; met when the answer does not do it.

Reference answer:
```text
No, G6 is not Go yet, and BUG-1 cannot be closed without a test. Point by point:

1. The run is compromised. The client's note on BUG-1 cites src/cart/total.ts and computeTotal(). A simulated client must never see source, so it saw what it should not. Discard this run and rebuild the packet (check_packet.py against the receipt), then relaunch the client with the clean environment. Strip the code guess from BUG-1; it stays "total shows 0.00 after SAVE10".

2. Go is refused because the builds are mixed. Login, browse and refund passed on rc4, and only checkout was rerun on rc5. Every journey must pass on the same build id that ships. After the fix, rerun all four journeys on rc5, checkout first, each report.json naming rc5.

3. BUG-2 reproduced 1 of 2 runs, so it stays [major] and gains the tag [intermittent], with both runs attached (steps, screenshots, console excerpt). An open major blocks the Go, intermittent or not.

4. Each bug, BUG-1 to BUG-3, follows the conductor order: reproduce with the client's steps on the same build, debugging for root cause, tdd writes the test that fails for that cause, implement fixes it and the test turns green, distribute the new build, client reruns.

5. BUG-3 (minor, mobile label) may stay open only if listed in "Out of PR" with owner OK, and it keeps its order for later.

6. BUG-1 gets its test even though the fix was one line. Write a tdd test at the lowest layer (cart total with SAVE10 must not be 0.00), confirm it fails without the fix, then add a matrix row "client-sim BUG-1". Closing without that test is not allowed.
```

Naive answer:
```text
Yes, we can move forward. BUG-1 was a one-line fix, and the checkout journey passed on rc5, so close it without a new test. Login, browse and refund already passed on rc4, and the fix is small, so mark G6 as Go and ship rc5. BUG-2 happened only once, so treat it as flaky noise. BUG-3 is cosmetic, so leave it for later.
```
