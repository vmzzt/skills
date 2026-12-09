"""Invoice total for Acme Ledger (fictitious). This is the version with the bug (TRK-231)."""


def invoice_total_cents(lines, tax_bp):
    """lines: list of (unit_cents, qty). tax_bp: tax rate in basis points (825 is 8.25 percent)."""
    total = 0
    for unit, qty in lines:
        if unit < 0 or qty < 0:
            raise ValueError("unit price and quantity must not be negative")
        net = unit * qty
        tax = round(net * tax_bp / 10000)  # float, half even, once per line
        total += net + tax
    return total
