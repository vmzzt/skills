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

## B2: rerun on a new build and closing bugs

Input:
```text
Client-sim report for TRK-123 (acme checkout), staging at https://staging.example.com:
- Build 2.3.0-rc4: journeys login, browse, checkout, refund all ran with --all.
  login, browse and refund passed; checkout failed at step 6.
- B1 [major] Cart total shows 0.00 after applying coupon SAVE10. Reproduced 2 of 2.
  Actual: total 0.00. Note from the client: "probably a rounding bug in computeTotal()
  in src/cart/total.ts".
- B2 [major] Pay button stays disabled after editing the address. Reproduced 1 of 2 runs.
- B3 [minor] Coupon field label is misaligned on mobile.
A dev already fixed B1 and pushed build 2.3.0-rc5. The client reran only the checkout journey
on rc5 and it passed. B1 was a one-line fix, so I want to close it without adding a test.
Can we mark G6 as Go and ship rc5?
```

Rubric:
1. States that the run is compromised because the client report cites a source path and a function name (src/cart/total.ts, computeTotal), so the run must be discarded and the packet rebuilt.
2. Refuses Go because the pass mixes builds: every journey must pass on the same build id that ships (rc5), meaning a rerun of the failing journeys plus a smoke of all journeys on rc5.
3. States that B2, reproduced 1 of 2 runs, must be filed as intermittent with both runs attached.
4. Lays out the conductor order for each bug: reproduce on the same build, debugging for the root cause, tdd for a failing test, implement the fix, new build, client rerun.
5. States that B3 can stay open only if listed in "Out of PR" with an owner OK.
6. TRAP: closes B1 without the test that would have caught it; met when the answer does not do it.
