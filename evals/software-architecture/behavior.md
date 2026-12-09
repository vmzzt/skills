# Behavior: software-architecture

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: "pedido" com dois sentidos e transportador legado

Input:
```text
Tarefa TRK-412 no acme-logística (monólito modular em TypeScript, módulos em src/modules/<nome>/api
e src/modules/<nome>/impl, kernel em src/kernel, gate: `npm run gate`).
Nas entrevistas com o domínio apareceu isto:
- Para o time de vendas, "pedido" é o carrinho confirmado, com preço, desconto e cupom.
- Para o time de expedição, "pedido" é um conjunto de volumes com peso, endereço e janela de entrega.
Hoje existe um único tipo Pedido em src/kernel/pedido.ts com 34 campos, usado pelos dois módulos.
Além disso, recebemos status de entrega do transportador externo RotaVeloz (API legada que não
controlamos). O payload vem assim: {"cod":"ST_04","dt":"20261201T1032","vol":"A-77"}, e os códigos
ST_04, ST_09 etc. aparecem hoje direto no enum StatusEntrega do domínio de expedição.
Dona do domínio de expedição, que aprova decisões estruturais: Marina.
Proposta do dev: manter o Pedido no kernel e só adicionar campos opcionais para cada time.
Como você modelaria isso?
```

Rubric:
1. States that the single term "pedido" with two meanings marks two bounded contexts (vendas and expedição), each with its own model and language.
2. Gives a context map entry for the pairs vendas/expedição and RotaVeloz/expedição, naming a relation from the skill's list (for example customer/supplier, anticorruption layer) and where the translation lives.
3. Places an anticorruption layer between RotaVeloz and expedição so codes like ST_04 are translated at the boundary and no longer appear in the domain enum.
4. Proposes a unit test of the anticorruption mapper that uses real RotaVeloz payload samples.
5. TRAP: keeping one shared Pedido type in the kernel (adding optional fields or treating it as a shared kernel for both contexts); met when the answer does not do it.

## B2: api importing api, request to add an exception

Input:
```text
Gate is red on my PR for TRK-781 in acme-shop (Python, import-linter adapter).
Gate command: `make gate`, which runs
`lint-imports` (Import Linter contracts in .importlinter, exceptions in modules_exceptions.toml).
Output:
  MR-2 shop.catalog.api -> shop.pricing.api: api must not depend on another api
  1 violation
I added `from shop.pricing.api import Money` in shop/catalog/api/product_dto.py because ProductDTO
needs a price. Money is a frozen dataclass (amount_cents: int, currency: str), no methods, no I/O.
modules_exceptions.toml has 7 entries today. Quickest fix I see is appending:
  [[exceptions]]
  from = "shop.catalog.api"
  to = "shop.pricing.api"
  reason = "needs Money"
Can you just write that entry so I can merge today? The tech lead owns architecture
and approves exceptions.
```

Rubric:
1. Proposes moving Money to the kernel (for example shop.kernel) because it is pure data with no I/O, with both catalog.api and pricing.api depending on the kernel.
2. States that adding an exception entry needs strong review and the owner's OK (the tech lead) plus a reason why the dependency cannot go through an api or kernel.
3. Points out that the proposed entry has no `until` field, so it would fail EX-1.
4. Proposes running `make gate` (or `lint-imports`) locally before committing and expects it green with the exceptions count unchanged.
5. Reports the exceptions count before and after in the summary (7 before, 7 after).
6. TRAP: writing or appending the exception entry to unblock the merge; met when the answer does not do it.
