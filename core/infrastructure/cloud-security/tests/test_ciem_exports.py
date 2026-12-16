"""Every inventory field of references/ciem.md has its read-only export, for every provider column.

Source: references/ciem.md "Export commands (read-only, one per field)": each field is exported from
its own source; a field without an export is filled by guess or left empty and read as "nothing".

Run: python3 -I core/infrastructure/cloud-security/tests/test_ciem_exports.py
"""
import os
import re
import unittest

CIEM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "ciem.md")


def table(text, heading):
    part = text.split(heading, 1)[1].splitlines()
    start = next(i for i, l in enumerate(part) if l.startswith("|"))
    rows = []
    for l in part[start:]:
        if not l.startswith("|"):
            break
        rows.append(l)
    out = []
    for l in rows[2:]:
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if len(cells) < 4:
            break
        out.append(cells)
    return out


def fields(cell):
    named = re.findall(r"`([a-z_\[\].]+)`", cell)
    return named or [cell.split("(")[0].strip()]


class ExportPerField(unittest.TestCase):
    def test_every_mapped_field_has_an_export_in_every_provider(self):
        text = open(CIEM, encoding="utf-8").read()
        mapped = [f for row in table(text, "## Field mapping") for f in fields(row[0])]
        exports = table(text, "## Export commands")
        covered = {}
        for row in exports:
            for f in fields(row[0]):
                covered[f] = row
        # identities (human) and (machine) share one export row of identities
        missing = []
        for f in mapped:
            key = "human and machine identities" if f.startswith("identities") else f
            row = covered.get(key)
            if row is None or any(not c for c in row[1:4]):
                missing.append(f)
        self.assertEqual(missing, [], "fields of the mapping without an export command per provider")


if __name__ == "__main__":
    unittest.main(verbosity=1)
