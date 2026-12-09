"""Invoice total for Acme Ledger (fictitious). This is the fixed version (TRK-231)."""


def invoice_total_cents(lines, tax_bp):
    """lines: list of (unit_cents, qty). tax_bp: tax rate in basis points (825 is 8.25 percent).

    Tax is computed once on the subtotal, in integer math, rounded half up (spec S1 and S2).
    """
    subtotal = 0
    for unit, qty in lines:
        if unit < 0 or qty < 0:
            raise ValueError("unit price and quantity must not be negative")
        subtotal += unit * qty
    tax = (subtotal * tax_bp + 5000) // 10000
    return subtotal + tax
