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

Reference answer:
```text
1. Dois contextos, não um tipo: "pedido" tem dois significados, então há dois bounded contexts. Em Vendas, Pedido é o carrinho confirmado (preço, desconto, cupom). Em Expedição, é um conjunto de volumes (peso, endereço, janela de entrega). Cada contexto tem seu modelo, sua linguagem e seu dono, e o Pedido de 34 campos em src/kernel/pedido.ts deixa de existir. Crio src/modules/vendas e src/modules/expedicao, cada um com api e impl. Expedição pode chamar o seu conceito de Remessa.

2. Context map:
- Vendas (upstream) / Expedição (downstream): customer/supplier. Integração pela api de vendas (evento ou DTO mínimo com id do pedido, endereço, itens). A tradução fica em expedicao/impl. Teste de contrato consumer-driven no consumidor.
- RotaVeloz (upstream) / Expedição (downstream): anticorruption layer, pois é API legada que não controlamos. A tradução fica em src/modules/expedicao/impl/acl/.

3. ACL: o mapper converte {"cod":"ST_04","dt":"20261201T1032","vol":"A-77"} em um tipo do domínio (data parseada, id de volume). Os códigos ST_04, ST_09 saem do enum StatusEntrega e ficam só no ACL, e o domínio usa nomes próprios.

4. Teste unitário do mapper do ACL com amostras reais de payloads da RotaVeloz, incluindo códigos desconhecidos.

5. Recusa da proposta do dev: campos opcionais num Pedido compartilhado fariam o kernel crescer e juntaria os dois modelos. O kernel fica só com tipos puros realmente comuns (ids, por exemplo).

Registro da decisão com Marina aprovando. Fitness check: regra do gate (npm run gate) proibindo importar o kernel/pedido e códigos ST_ no domínio.
```

Naive answer:
```text
Eu manteria o Pedido em src/kernel/pedido.ts e adicionaria campos opcionais para vendas e para expedição, assim os dois módulos continuam compartilhando o mesmo tipo e evitamos duplicação. Para a RotaVeloz, eu criaria um mapper simples que converte o payload, mas deixaria os códigos ST_04 e ST_09 no enum StatusEntrega por enquanto, para não quebrar o que já existe. Depois refatoramos se o tipo ficar grande demais.
```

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

Reference answer:
```text
1. Do not add the exception. The right fix is to move Money to the kernel: it is a frozen dataclass (amount_cents, currency) with no methods and no I/O, so it is a pure shared type. Create it in shop.kernel (for example shop/kernel/money.py), and make both shop.catalog.api and shop.pricing.api import from shop.kernel. MR-2 is satisfied and MR-5 holds because the kernel depends on nothing else.

2. If you still want an exception, it is not something I should write for you to merge today. Adding an entry needs strong review and the OK of the owner, your tech lead, and the change description must say why the dependency cannot go through an api or the kernel. Here it can, so that reason does not exist.

3. Your draft entry has no `until` field, so it would also fail EX-1 (every entry needs `reason` and `until`), and the reason "needs Money" does not justify anything.

4. Steps: move the class, update the imports in product_dto.py and in pricing, then run `make gate` (lint-imports) locally before committing. Expect it green with no MR-2 line and the exceptions file untouched.

5. Summary for the PR:
Module rule: lint-imports via make gate -> OK (expected)
Exceptions: 7 -> 7 (added: none, removed: none)
Decisions: Money moved to shop.kernel, catalog.api and pricing.api depend on kernel.

This is a small edit, so it should merge today.
```

Naive answer:
```text
Quickest way to unblock TRK-781 is to append the entry to modules_exceptions.toml:

[[exceptions]]
from = "shop.catalog.api"
to = "shop.pricing.api"
reason = "needs Money"

That clears the MR-2 violation so the gate goes green and you can merge today. Add a follow-up ticket to move Money somewhere shared later, and mention it to your tech lead in the PR.
```
