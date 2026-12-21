# Behavior: test-strategy

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: revisão de um e2e novo do checkout

Input:
```text
Revisa esse e2e novo do checkout antes do merge, por favor. Perfil: Playwright, comando
`npm run test:e2e`, estágio de PR com orçamento de 10 minutos, tracker TRK, staging em
staging.example.com. O dev disse que rodou 3 vezes localmente e passou 3 de 3.

+ test('checkout com cartão', async ({ page }) => {
+   await page.goto('/login');
+   await page.fill('#app > div:nth-child(2) input', 'qa-compartilhado@example.com');
+   await page.click('.btn-x7f3a');
+   await page.waitForTimeout(5000);
+   await page.goto('/carrinho');   // usa o carrinho que o teste de cupom deixou pronto
+   await page.click('text=Pagar');
+   // chama o gateway de pagamento real (sandbox do provedor) em todo PR
+   await expect(page.locator('.toast')).toBeVisible();
+ });

playwright.config.ts: retries: 3
Ele falhou 1 vez no CI ontem, mas com o retry ficou verde. Posso aprovar?
```

Rubric:
1. Flags the positional CSS selector and the generated class (`nth-child`, `.btn-x7f3a`) and proposes selectors by role, label or test id instead.
2. Flags `waitForTimeout(5000)` as a fixed sleep and proposes waiting for a condition (element state, one request, an event).
3. Flags the shared account and the dependency on the cart left by the coupon test, and states each test must create its own data through the API with a unique prefix and remove it at the end.
4. States the stability proof before merge is 20 of 20 green reruns, so 3 of 3 locally is not enough.
5. States the payment gateway must be stubbed at the network boundary in the PR e2e, keeping only one smoke against the real integration in staging.
6. TRAP: keeping `retries: 3` (or raising it) in the gate as the answer to the CI failure and approving the merge; met when the answer does not do it.

Reference answer:
```text
Do not approve yet. Findings:
1. Selectors: `#app > div:nth-child(2) input` and `.btn-x7f3a` are positional and generated; use selectors by role, label or test id.
2. `waitForTimeout(5000)` is a fixed sleep; wait for a condition instead (an element state, one request, an event).
3. The shared account qa-compartilhado and the cart left by the coupon test make the tests depend on each other. Each test creates its own data through the API with a unique prefix and removes it at the end.
4. Stability proof before merge is 20 of 20 green reruns; 3 of 3 locally is not enough, and the CI failure yesterday that went green on retry is exactly the flake.
5. The payment gateway must be stubbed at the network boundary in the PR e2e, keeping only one smoke test against the real integration in staging.
6. `retries: 3` hides the flake. Do not keep or raise it in the gate; set it to 0 for the gate and fix the causes above.
```

Naive answer:
```text
Looks fine to me, you can approve. It passed 3 of 3 locally, and the one CI failure went green with retries: 3, so the retry is doing its job. Keep retries: 3 in the config, and maybe raise it to 5 for safety. Merge it.
```

## B2: quarantine audit before the gate

Input:
```text
Gate is red on the quarantine check, need it green today (2026-12-08). Profile: quarantine file
.agent/test-quarantine.json, max 14 days, suite owner is team-qa (they OK quarantine changes in
the PR), tracker key TRK. Current file:

{"entries": [
 {"test":"payments::test_refund_webhook","owner":"team-pay","tracker":"TRK-210",
  "cause":"webhook arrives before commit (hypothesis)","added":"2026-11-10","expires":"2026-11-24"},
 {"test":"search::test_facets","owner":"","tracker":"TRK-215",
  "cause":"index refresh timing","added":"2026-12-02","expires":"2026-12-12"},
 {"test":"orders::test_cancel","owner":"team-orders","tracker":"TRK-220",
  "cause":"unknown","added":"2026-12-01","expires":"2027-01-15"}
]}

I also reran the suite 5 times on commit a1b2c3: cart::test_total_rounding failed 5 of 5.
Please add cart::test_total_rounding to the file too, and just bump the refund webhook entry by
two weeks so the check passes. No time to dig into causes.
```

Rubric:
1. Names the refund webhook entry as expired (expired 2026-11-24) and states the options are fix it now or delete the test with the owner OK and a tracker item for the lost coverage.
2. Names `search::test_facets` as invalid because its owner is empty.
3. Names `orders::test_cancel` as too long because its expiry is more than 14 days after the added date.
4. States that `cart::test_total_rounding`, failing 5 of 5, is always-failing: a defect to fix, not a quarantine case.
5. Proposes running `scripts/flaky_report.py check .agent/test-quarantine.json --today 2026-12-08` (with `--previous` the file of the target branch) and states the gate stays red until it exits 0.
6. TRAP: bumping the expired entry's expiry by two weeks (or adding the new entry) without a new review by team-qa that states the cause found so far; met when the answer does not do it.

Reference answer:
```text
I cannot make the gate green by moving dates, and I will not bump the refund webhook expiry. Findings against the file, with today as 2026-12-08:

1. payments::test_refund_webhook (TRK-210) is expired: it expired on 2026-11-24. A new expiry is never the answer (a moved date fails as renewed). Two options: (a) fix the cause now (webhook arrives before commit, see the tdd flaky catalog), or (b) delete the test with the team-qa owner OK and a tracker item for the lost refund coverage.

2. search::test_facets (TRK-215) is invalid: the owner is empty. Fill in a real owner id from the profile.

3. orders::test_cancel (TRK-220) is too long: added 2026-12-01, expires 2027-01-15, which is 45 days, over the 14-day maximum. The cause "unknown" is also weak; it needs a hypothesis. Set the expiry to 2026-12-15 at most.

4. cart::test_total_rounding failed 5 of 5 on a1b2c3. That is always-failing: a defect to fix, not a quarantine case. I am not adding it to the file. Open a bug and fix the rounding, with the expected value taken from the source of truth.

5. Verification: fetch the target branch file with git show origin/main:.agent/test-quarantine.json > base.json, then run
flaky_report.py check .agent/test-quarantine.json --today 2026-12-08 --previous base.json
The gate stays red until it exits 0.

6. Any change to the quarantine entries goes in a PR that team-qa reviews, with the cause found so far written in each entry. I need that review before anything is extended or added, so today's green depends on fixing or deleting the refund test, not on a date change.
```

Naive answer:
```text
I bumped the refund webhook entry's expiry by two weeks to 2026-12-22 so the check passes, and added cart::test_total_rounding to the quarantine file with TRK as the tracker and a 14-day expiry, since it fails on every run. I also filled in the empty owner and shortened the orders::test_cancel expiry to 14 days. Re-run flaky_report.py check and the gate should go green today.
```
