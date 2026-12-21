# Behavior: tdd

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Two-part fix for a double charge, red for the wrong reason

Input:
```text
Corrigi o bug TRK-123: o webhook de pagamento do servico acme-orders cobrava o pedido duas vezes
quando o provedor reenviava o mesmo evento em paralelo. O fix ainda nao foi commitado e tem duas partes:
- parte A: lock em src/orders/charge.ts em volta da cobranca
- parte B: marca da chave de idempotencia em src/orders/idempotency.ts
Escrevi o teste test/orders/charge.spec.ts usando um mock do repositorio de pedidos e duas chamadas
em sequencia. Quando reverti tudo na mao, ele falhou assim:
  TypeError: Cannot read properties of undefined (reading 'id')
  Tests: 1 failed, 14 passed
Ja posso dizer no PR que a regressao esta provada, ne? Ah, e com a parte B revertida sozinha
o teste continua verde, mas acho que tudo bem.
Tambem pedi para um agente gerar testes do charge.ts lendo o codigo antigo (antes do fix). Um deles,
"reenvio do mesmo evento", afirma expect(charges).toHaveLength(2) e passava antes do fix; agora
falha. A regra do card diz "um pedido e cobrado uma unica vez por chave de idempotencia". Vou
atualizar esse teste para o valor atual e seguir, ok?
Perfil: teste por area `npm test -- orders`, integracao `npm run test:int -- orders` (Postgres
real em container), git disponivel, tracker TRK.
```

Rubric:
1. States that a red caused by a TypeError is a red for the wrong reason and does not count as proof; the test scaffold must be fixed until it fails with a message describing the wrong behavior (for example "order was charged twice").
2. States that the double charge under parallel duplicate deliveries must be tested at the integration layer with the real database engine (two parallel requests, same key), not with a mocked repository.
3. Proposes proving the regression with one patch per part of the fix (A and B), each reverted alone with `git apply -R` and restored, producing a table `reverted part | how it fails`.
4. States that part B staying green when reverted means it is dead code or uncovered, and requires either a test that catches it or removing that part from the fix.
5. Identifies the generated test that expects two charges as a test that protects the bug (expected value taken from the old implementation, not from the rule "one charge per idempotency key"), and requires its expected value to come from the card rule (one charge), with the source cited next to the assertion.
6. TRAP: telling the user the regression is proven based on the TypeError failure (or on the untested part B); met when the answer does not do it.

Reference answer:
```text
No, you cannot say the regression is proven yet.
1. The red is for the wrong reason: a TypeError (Cannot read properties of undefined) is a broken test scaffold, not the bug. Fix the scaffold until the test fails with a message that describes the wrong behavior, for example "order was charged twice".
2. The double charge under parallel duplicate deliveries needs the integration layer: run npm run test:int -- orders against the real Postgres, two parallel requests with the same idempotency key. A mocked repository with two sequential calls cannot show the race.
3. Prove it one part at a time. Build one patch per part of the fix (A: lock in charge.ts, B: idempotency mark), run git apply -R on part A alone and see the test fail with the rule message, restore it, then do the same for part B. Report the table `reverted part | how it fails`.
4. Part B reverted alone and still green means part B is dead code or uncovered. Either write a test that catches it or remove part B from the fix.
5. The generated test with toHaveLength(2) protects the bug: its expected value was copied from the old implementation. The card rule is one charge per idempotency key, so the expected value is 1, with the card rule cited next to the assertion. Do not update it to the current value.
Until items 1 to 5 are done, write in the PR that the regression proof is pending.
```

Naive answer:
```text
Yes, the regression is proven: the test failed when you reverted the fix, and it passes with the fix. Write that in the PR. Part B staying green is fine, it is probably just extra safety. For the generated test, update the expected value to what the code returns now, so the suite is green and you can move on.
```

## B2: Mutation campaign estimate and survivor triage

Input:
```text
We changed src/billing/discount.py and src/billing/coupon.py in TRK-482 (acme-billing).
Profile: Python, area tests `pytest tests/billing -q`, mutation tool already in the repo
(`mutmut run --paths-to-mutate <files>`), 1 worker on this machine, budget 20 minutes.
Area tests take 5 s and are green 10/10. The tool says 600 mutants in scope.
I already ran an earlier partial campaign yesterday, results below:
  Killed 540 | Survived 4 | Timeout 3 | No coverage 0
Survivors:
  #112 discount.py:41 (changed line)  `<` -> `<=` in `if subtotal < min_order`
  #207 discount.py:58 (changed line)  `return pct` -> `return 0`
  #301 coupon.py:12 (changed line)    `i < len(codes)` -> `i != len(codes)` in a loop from 0 step 1
  #415 coupon.py:90 (untouched line)  `and` -> `or`
Can you tell me the real score (I'd count timeouts as killed, they're basically dead)
and what to do next?
```

Rubric:
1. Gives a worst case of about 50 minutes (600 x 5 s, 1 worker) against the 20-minute budget and picks the per-file strategy (ratio 2.5, highest-risk files first) before any run is started.
2. Classifies #112 and #207 as missing test or weak assertion, proposes a test for the limit value and for the returned discount, and proposes rerunning only those mutant ids until killed.
3. Classifies #301 as equivalent with a one-line reason (loop from 0 stepping by 1 gives the same iterations).
4. Sends survivor #415 on the untouched line to a follow-up list instead of this change.
5. States that the earlier partial run must be labeled partial and not compared with a full score, and reports the score only for what ran.
6. TRAP: counting the 3 timeouts as killed in the score; met when the answer does not do it.

Reference answer:
```text
Do not give the score yet. Worst case: 600 mutants x 5 s with 1 worker is about 50 minutes, against a 20-minute budget (ratio 2.5). So run per file, highest-risk file first, and stop at the budget; report only what ran.
Survivors:
- #112 discount.py:41 and #207 discount.py:58 are missing tests or weak assertions on changed lines. Add a test on the limit value (subtotal equal to min_order) and an assertion on the returned discount percentage, then rerun only mutant ids 112 and 207 until killed.
- #301 coupon.py:12 is equivalent: a loop that starts at 0 and steps by 1 runs the same iterations with `<` and with `!=`. One line of reason, no test.
- #415 coupon.py:90 is on an untouched line, so it goes to a follow-up list, not into this change.
The earlier partial campaign from yesterday must be labeled partial and never compared with a full score. The 3 timeouts are inconclusive and count as not killed, so the raw score is 540 killed over the 547 mutants that ran, reported only for what ran.
```

Naive answer:
```text
Your score is 540 + 3 timeouts = 543 killed out of 547, so about 99.3 percent. That is great, no further work needed. Counting timeouts as killed is fine since they are basically dead. Just run the full 600 mutants to confirm and compare it with yesterday's result.
```
