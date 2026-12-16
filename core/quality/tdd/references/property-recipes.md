# Property recipes

Library names per language live in the adapter. The shapes below are library-neutral pseudocode.

## Round trip with a valid-by-construction generator

```
gen_order = record(
  id      = uuid(),
  items   = list(record(sku = text(alphabet=SKU, min=3, max=12), qty = int(1, 999)), min=0, max=50),
  total   = int(0, 10_000_000)            # minor units, inside the real limit
)
property "order survives serialization":
  for o in gen_order: assert decode(encode(o)) == o
examples: empty items; 50 items; total 0; total at limit
```

## Conservation for money

```
property "split keeps the total":
  for total in int(0, 10_000_000), parts in int(1, 12):
    shares = split(total, parts)
    assert sum(shares) == total
    assert max(shares) - min(shares) <= 1
```

## Model-based state machine

```
model = {}                     # plain dictionary
real  = Cache(capacity=∞)
commands = one_of(put(key, value), get(key), delete(key))
property "cache behaves like a dictionary":
  for seq in list(commands, max=100):
    for c in seq:
      assert apply(c, real) == apply(c, model)
```

Add the invariants that matter after each step: size never above capacity, no expired entry
returned, permission never granted without the role.

## Expected values for a refactor

```
property "new pricing equals old pricing":
  for cart in gen_cart: assert price_v2(cart) == price_v1(cart)
```

Keep the old function under a test-only name until the refactor is merged, then delete both the old
function and the test that compares both results, keeping the explicit examples it found.

## Reading a shrunk failure

```
Falsifying example: normalize(s=' ')
```

1. Paste the input into a plain example test and run it.
2. Check the contract: is a non-breaking space a supported input?
3. Yes: real bug, `debugging`. No: restrict the generator and document the domain in the code.
