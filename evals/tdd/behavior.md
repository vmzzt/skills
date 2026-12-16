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
