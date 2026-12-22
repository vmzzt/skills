#!/usr/bin/env python3
"""The writes table of a spec (spec-bdd Step 3); check_spec.py reads this module.

A flow that moves money, issues a document with legal value, sends a message out or writes in a system
that is not ours closes one row per write or call, with seven paths in each row. The rules and an
example to copy: references/writes-table.md. Headers and answers are read in English and Portuguese.

check(spec, matrix, decisions) returns (errors, question, note):
  errors    what keeps the spec from the owner
  question  the lines of one question, when the behavior shows an effect and nobody declared it
  note      one line on what was read, "" when the flow has no external effect
"""
import re
import sys
import unicodedata

KINDS = {"money": r"money|dinheiro", "legal document": r"legal document|documento (?:com valor )?legal",
         "outbound message": r"outbound message|mensagem para fora",
         "third-party write": r"third[- ]party write|escrita em (?:sistema de )?terceiro"}
PATHS = {"Crash before": r"(?:crash|caiu|queda) (?:before|antes)", "Crash after": r"(?:crash|caiu|queda) (?:after|depois)",
         "Late answer": r"late answer|resposta .*(?:tarde|atrasada)", "Same request again": r"same request|mesmo pedido",
         "Opposite request midway": r"opposite .*midway|contrario .*meio",
         "Opposite request twice": r"opposite .*twice|contrario .*duas",
         "Read midway": r"read midway|(?:leu|leram|leitura) .*meio"}
LINE = r"^[ \t]*(?:- )?\**(?:%s)\**[ \t]*:\**[ \t]*(.*)$"
EFFECT = re.compile(LINE % "External effect|Efeito externo", re.M | re.I)
FINAL_STATES = re.compile(LINE % "Final states|Estados finais", re.M | re.I)
COPY = "copy the example of references/writes-table.md (spec-bdd)"
WAIVED = re.compile(r"(?:impossible|imposs[ií]vel|not applicable|n[aã]o se aplica|n/a|none|nenhum)\b[\s:.,-]*", re.I)
BLANK = re.compile(r"<.*>|tbd|todo|[-?.\s]*", re.I | re.S)
TEST = re.compile(r"[\w@./\\-]+\.\w+::\s*[^\s;|][^;|]*")
# something a reader can open: a file, a row of the table, a name in backticks, a link, a record
OPENS = re.compile(r"`[^`]+`|https?://\S+|\b(?:row|linha)\s+\d+|[\w-]+/[\w./-]*\.\w+|[\w-]+\.\w+:\d+|\S::\S|\b(?:ADR|REQ)-\d+")
SCREEN = re.compile(r"\b(?:buttons?|botao|botoes|spinner|modal)\b")
FIELD = re.compile(r"(?<![\w/.-])[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+(?![\w/]|:\d)")
NOT_IN_SCOPE = re.compile(r"out[- ]of[- ]scope|not applicable|fora do escopo|nao se aplica")
NEW_FIELD = re.compile(r"(?:new|another|separate) (?:field|column)|(?:novo|outro) campo|campo novo|nova coluna")

# An undeclared effect shows as a verb with its object, in the same clause. A noun alone ("invoice",
# "receipt", "message", "provider") is in most specs with no effect at all, and a quoted text is what a
# screen or a person says.
_GAP = r"\b(?:[^.,;|]|[.,](?=\d)){0,50}?\b"
_BE = r"(?:is|are|was|were|be|gets?|eh|foi|foram|sao|sera)\s+"
_CHARGED = r"(?:charged|debited|credited|captured|refunded|withdrawn|cobrad|debitad|creditad|capturad|estornad|reembolsad)"
_PAYER = r"(?:cards?|customers?|buyers?|wallets?|balances?|payments?|amounts?|deposits?|fees?|subscriptions?|cartao|clientes?|comprador|carteira|saldo|pagamentos?|fatura|valor|taxa|assinatura|mensalidade)\b"
_MONEY = r"(?:refund|payout|estorno|reembolso|pix|boleto|cobranca)s?"
_PAPER = r"(?:receipts?|invoices?|credit notes?|certificates?|contracts?|nfs?-?e|notas?(?: fiscal| fiscais)?|recibos?|certificados?|contratos?)\b"
_MAIL = r"(?:e-?mails?|sms|whatsapp|text messages?|push notifications?|webhooks?|newsletters?)\b"
_NOTE = r"(?:notifications?|notificacao|notificacoes)\b"  # received, it may be a toast of the app
_OTHERS = (r"(?:third part(?:y|ies)|terceiros?|crm|erp|marketplace|carrier|transportadora|tax (?:authority|registry|office)|"
           r"prefeitura|receita federal|sefaz|partner(?:'s)? s?ftp|"
           r"(?:payment|sms|e-?mail|shipping|external|partner(?:'s)?) (?:provider|gateway|api|system|service)|"
           r"(?:sistema|api|servico) (?:do parceiro|extern[oa]))\b")
SIGNALS = [(kind, re.compile(rx)) for kind, rx in (
    ("money", r"\b(?:charg(?:es?|ed|ing)|debits?|credits|captures|withdraws?|refunds?|cobra|cobrar|debita|estorna|reembolsa)" + _GAP + _PAYER),
    ("money", r"\b" + _PAYER + _GAP + _BE + _CHARGED + r"|\b(?:refunded to|estornad[oa] (?:a|ao|no|na)|reembolsad[oa] (?:a|ao|no|na))\b"),
    ("money", r"\b" + _MONEY + _GAP + r"(?:" + _BE + r"(?!shown|listed|visible|hidden|in\b|on\b|mostrad|listad|exibid|visive)\w|sai\b|saem\b)|\b(?:receives|gets|recebe)" + _GAP + _MONEY + r"\b"),
    ("money", r"\b(?:creates?|makes?|cria|gera|faz)\s+(?:an?|the|one|um|uma|o)\s+(?:payment|charge|pagamento|" + _MONEY + r")\b(?! (?:form|page|method|link|screen))"),
    ("legal document", r"\b(?:issues?\s+(?!of\b|in\b|on\b|about\b|with\b|that\b)|issued|signs|voids|emite|emitir|assina)" + _GAP + _PAPER),
    ("legal document", r"\b" + _PAPER + _GAP + _BE + r"(?:issued|signed|voided|emitid|assinad)|\b(?:nota fiscal|nfs?-?e)" + _GAP + r"(?:sai|saem)\b"),
    ("outbound message", r"\b(?:sends?|sent|delivers|dispatches|queues|envia|enviar|manda|mandar|dispara)" + _GAP + r"(?:" + _MAIL + "|" + _NOTE + ")"),
    ("outbound message", r"\b(?:receives|gets|recebe)" + _GAP + _MAIL),
    ("outbound message", r"\b(?:" + _MAIL + "|" + _NOTE + ")" + _GAP + r"(?:" + _BE + r"(?:sent|delivered|dispatched|queued|enviad|disparad|entregue)|goes out|sai\b)"),
    ("third-party write", r"\b(?:post|put|patch|delete)\s+https?://"),
    ("third-party write", r"\b(?:creat|updat|chang|delet|writ|post|push|sync|regist|submit|upload|publish|cancel|cria|grava|atualiza|envia|transmit|sincroniza)\w*" + _GAP + _OTHERS),
    ("third-party write", r"\b" + _OTHERS + _GAP + r"(?:receives|gets|recebe)\b"),
)]
# D3 of the matrix names the other system: there a noun is enough
D3_SYSTEM = re.compile(r"\b(?:payments?|pagamentos?|sms|whatsapp|webhooks?|smtp|crm|erp|sefaz|prefeitura|receita federal|transportadora|carrier)\b|"
                       r"\b(?:e-?mail|shipping|tax|fiscal) (?:provider|gateway|authority|registry|service|api)\b|\bprovedor de e-?mail\b")


def plain(text):
    """Lower case and no accent, so one pattern reads both languages; the verb `é` becomes `eh`, never `e` (and)."""
    text = re.sub(r"\bé\b", "eh", unicodedata.normalize("NFC", text).lower())
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def row_cells(line):
    """The cells of a table line; an escaped pipe stays inside its cell."""
    body = re.sub(r"(?<!\\)\|$", "", line.strip()[1:])
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def tables(text):
    """Every table of the text: a list of rows, the header first, without the separator line."""
    found, rows = [], []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            cells = row_cells(line)
            if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                rows.append(cells)
        elif rows:
            found.append(rows)
            rows = []
    return found


def section(text, names):
    m = re.search(rf"^##[ \t]+(?:{names})[ \t]*\n(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
    return m.group(1) if m else None


# ---- who declares the effect

def declared(text):
    """(kinds, reason, errors) of the `External effect:` line; kinds is None with no line, [] for none."""
    lines = [v.strip() for v in EFFECT.findall(text)]
    if not lines:
        return None, "", []
    if len(lines) > 1:
        return None, "", [f"`External effect:` is written {len(lines)} times; keep one line"]
    none = re.match(r"(?:none|nenhum)\b[\s:.]*(.*)", lines[0], re.I)
    if none:
        return [], none.group(1), []
    kinds = [k for k, rx in KINDS.items() if re.search(rx, plain(lines[0].partition(":")[0]))]
    return kinds, "", [] if kinds else [
        f"`External effect: {lines[0]}` names no kind; write one or more of {', '.join(KINDS)}, or `none: <reason>`"]


def matrix_money(matrix):
    """What in the matrix says that money moves, or "". A `pure logic` change calculates and moves nothing
    (deliver-task, references/gate-selection.md)."""
    lines = plain(matrix).splitlines()
    for row in lines:
        m = re.match(r"\|\s*req-(\d+)\s*\|", row)
        if m and re.search(r"double[- ]spend|parallel spends?\b|gasto duplo", row) and not NOT_IN_SCOPE.search(row):
            return f"REQ-{m.group(1)} is a double spend row"
    gates = [clause for line in lines if "gates:" in line for clause in re.split(r"[;.]", line)]
    named = any(re.search(r"\b(?:money|dinheiro)\b", c) and not re.search(r"\b(?:no|not|without|sem|nao)\b", c) for c in gates)
    return "the `Gates:` line has the money row" if named and "pure logic" not in plain(matrix) else ""


def behavior(text):
    """(line number, step, text) of the lines that say what the system does: AC, When and Then with their next lines,
    the Expected cell of the error states, the contract. A Given is a past state; out of scope is not the flow."""
    part = step = ""
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        word = re.match(r"(?:Given|When|Then|And|But)\b|AC:", s)
        if s.startswith("## "):
            part, step = s[3:].strip(), ""
        elif not s or re.match(r"#|(?:Story|Test|Finish line):", s):
            step = ""
        elif word or step:
            step = word.group() if word and word.group() not in ("And", "But") else step
            if step != "Given":
                yield n, step, s
        elif part == "Contract":
            yield n, part, s
        elif part == "Error states" and s.startswith("|"):
            yield n, part, (row_cells(s) + ["", "", ""])[2]


def signs(text, matrix):
    """[(where, sentence, kinds)] of the effects that show in the behavior lines and in D3 of the matrix."""
    found = []  # quoted text is dropped, the clause around it stays; a message in a When may be coming in
    for n, step, line in behavior(text):
        act = re.sub(r'"[^"]*"|“[^”]*”', '""', plain(line))
        kinds = list(dict.fromkeys(k for k, rx in SIGNALS if rx.search(act) and (step, k) != ("When", "outbound message")))
        if kinds:
            found.append((f"line {n}", line, kinds))
    d3 = re.search(r"^\|\s*D3\s*\|[^|]*\|\s*([^|]*?)\s*\|", matrix, re.M)
    if d3 and D3_SYSTEM.search(plain(d3.group(1))) and not re.match(r"not applicable|nao se aplica|none|nenhum|no |sem ", plain(d3.group(1))):
        found.append(("matrix D3", d3.group(1), ["third-party write"]))
    return found


def question(found):
    every = ", ".join(dict.fromkeys(k for _, _, kinds in found for k in kinds))
    return (["Does this flow move money, issue a document with legal value, send a message out or write in a system "
             "that is not ours? It looks so, and no line of the spec says it:"]
            + [f'  {where}: "{line[:120]}" ({", ".join(kinds)})' for where, line, kinds in found[:3]]
            + [f"a) yes: under the title write `External effect: {every}: <what leaves>`, and close `## Writes`: {COPY}",
               "b) no: under the title write `External effect: none: <why nothing leaves>`"])


# ---- the table

def cell_gap(cell, states, waivable):
    """What is missing in one cell, or ""."""
    if BLANK.fullmatch(cell):
        return "empty; write `<final state>: <how>; <path::name>`"
    head = re.split(r"[:;,(]", cell, maxsplit=1)[0].strip(" `*").lower()
    waived = WAIVED.match(cell)
    if waived and head not in states:
        reason = cell[waived.end():]
        if not waivable:
            return "never impossible: a process can die at any point and an answer can always be late; give the final state and its test"
        if not reason.strip():
            return f"`{cell}` has no reason; write `impossible: <reason>`"
        if SCREEN.search(plain(reason)):
            return "the screen is no reason: another tab, a retry or the API gets past it"
        return "" if OPENS.search(reason) else (
            "the reason names nothing a reader can open (a file, `row N`, an index in backticks, a link)")
    if states and head not in states:
        return f"opens with no final state ({', '.join(states)})"
    return "" if TEST.search(cell) else "no test (path::name)"


def row_gaps(where, row, columns, states):
    """Gaps of the seven cells of one row; two paths that share a test prove neither."""
    gaps, used = [], {}
    is_call = plain(row[1]).lstrip("`* ").startswith(("call", "chama"))
    for path, i in columns.items():
        waivable = not (path.startswith("Crash") or (path == "Late answer" and is_call))
        gap = cell_gap(row[i], states, waivable)
        test = TEST.findall(row[i])
        if not gap and test:
            first = used.setdefault(test[-1].strip().lower(), path)
            gap = f"same test as {first}; each path has its own" if first != path else ""
        if gap:
            gaps.append(f"{where}, {path}: {gap}")
    return gaps


def writes_gaps(rows, states, name):
    """(errors, {field: row where it is written}, number of `call` rows) of one writes table."""
    errors, fields, calls, columns = [], {}, 0, {}
    header = rows[0]
    for path, rx in PATHS.items():
        hits = [i for i, h in enumerate(header) if i > 1 and re.search(rx, plain(h))]
        if len(hits) == 1:
            columns[path] = hits[0]
        else:
            errors.append(f"{name}{path}: {'no' if not hits else 'more than one'} column in the writes table")
    for n, row in enumerate(rows[1:], 1):
        where = f"{name}row {row[0] or n}"
        if len(row) != len(header):
            errors.append(f"{where}: {len(row)} cells, the header has {len(header)} (a pipe inside a cell is written \\|)")
            continue
        if row[0] != str(n):
            errors.append(f"{where}: number the rows 1, 2, 3 in the order they happen (here: {n})")
        act = re.match(r"[`* ]*(write|call|grava|chama)", plain(row[1]))
        if not act:
            errors.append(f"{where}: open the second column with `write` or `call`")
        elif act.group(1) in ("call", "chama"):
            calls += 1
        else:
            named = FIELD.findall(row[1])
            fields.update((f, where) for f in named if f not in fields)
            if not named:
                errors.append(f"{where}: name each field it writes as `table.field`")
        errors += row_gaps(where, row, columns, states)
    if len(rows) == 1:
        errors.append(f"{name}the writes table has no row")
    return errors, fields, calls


def field_gaps(rows, written, decisions, decisions_name):
    """Every written field says who else reads it and whether its meaning changes; a change is a decision."""
    errors, listed = [], set()
    for row in rows:
        field, readers, meaning = (row + ["", "", ""])[:3]
        field = field.strip("`* ")
        listed.add(field)
        none = re.match(r"(?:none|nenhum)\b[\s:.]*(.*)", readers, re.I)
        if BLANK.fullmatch(readers) or not (none.group(1) if none else OPENS.search(readers)):
            errors.append(f"{field}: say who else reads it, each with its file (`impact-map` step 2), or `none: <reason>`")
        if re.match(r"(?:new|same|nov[oa]|mesm[oa])\b", plain(meaning)):
            continue
        n = re.match(r"(?:changed|mud(?:a|ou))\b.*?\b(?:decision|decisao)\s+(\d+)", plain(meaning))
        if not n:
            errors.append(f"{field}: the meaning is `new`, `same` or `changed: decision N`, found `{meaning}`")
            continue
        decision = next((" | ".join(d) for t in tables(decisions) for d in t[1:] if d[0] == n.group(1)), "")
        if field not in decision:
            errors.append(f"{field}: decision {n.group(1)} of `## {decisions_name}` does not name it; a changed meaning is a decision row")
        elif not NEW_FIELD.search(plain(decision)):
            errors.append(f"{field}: decision {n.group(1)} does not say why not a new field")
    errors += [f"{f}: written by {where} and absent from the fields table" for f, where in written.items() if f not in listed]
    return errors


def table_gaps(body, kinds, decisions, decisions_name):
    """(errors, note) of the `## Writes` section."""
    line = FINAL_STATES.search(body)
    states = [s.strip(" `*.").lower() for s in re.split(r"[;,]", re.sub(r"\([^()]*\)", "", line.group(1)))] if line else []
    states = [s for s in states if s]
    errors = [] if states else [f"`Final states:` line missing under `## Writes`: the closed list of states the flow may stop in; {COPY}"]
    all_tables = tables(body)
    writes = [t for t in all_tables if t[0][0] == "#"]
    if not writes:
        return [f"`## Writes` has no table that opens with `| # | Write or call |`; {COPY}"], ""
    written, calls = {}, 0
    for k, t in enumerate(writes, 1):
        gaps, fields, n = writes_gaps(t, states, f"table {k}, " if len(writes) > 1 else "")
        errors += gaps
        calls += n
        written = {**fields, **written}
    if not calls and set(kinds) - {"money"}:
        errors.append("no `call` row: the external effect is a row of its own, in its place in the order")
    field_rows = [r for t in all_tables if plain(t[0][0]) in ("field", "campo") for r in t[1:]]
    if written and not field_rows:
        errors.append(f"no fields table (`| Field | Who else reads it | Meaning |`) for {', '.join(written)}")
    else:
        errors += field_gaps(field_rows, written, decisions, decisions_name)
    rows = sum(len(t) - 1 for t in writes)
    return errors, f"writes table: {rows} rows, {len(PATHS)} paths each, {len(field_rows)} fields"


def nobody_declared(kinds, reason, found):
    """No table is due: nothing shows, or `none` answers what shows, or it is the one question."""
    seen = "; ".join(f'{where} "{line[:120]}"' for where, line, _kinds in found)
    if not found:
        return [], [], ""
    if kinds is None:
        return [], question(found), ""
    if not reason:
        return [f"`External effect: none` needs its reason: {seen}"], [], ""
    return [], [], f"external effect: none ({reason}); looked at: {seen}"


def check(text, matrix, decisions_name="Decisions to confirm"):
    matrix = matrix or ""
    kinds, reason, errors = declared(text)
    money = matrix_money(matrix)
    body = section(text, "Writes|Gravações")
    if not (kinds or money or errors) and body is None:
        return nobody_declared(kinds, reason, signs(text, matrix))
    if money and kinds == []:
        errors.append(f"the spec says `External effect: none` and the matrix says that money moves ({money}); one of them is wrong")
    if body is None:
        who = f"the matrix says that money moves ({money})" if money else "the spec declares an external effect"
        return errors + [f"section missing: ## Writes; {who}: one row per write or call, seven paths each; {COPY}"], [], ""
    if kinds is None and not errors:
        errors.append(f"`External effect:` line missing under the title: say what leaves the system; {COPY}")
    gaps, note = table_gaps(body, kinds or [], section(text, re.escape(decisions_name)) or "", decisions_name)
    return errors + gaps, [], note


if __name__ == "__main__":
    print("writes_table.py is read by check_spec.py; run check_spec.py spec.md --matrix <matrix>", file=sys.stderr)
    sys.exit(2)
