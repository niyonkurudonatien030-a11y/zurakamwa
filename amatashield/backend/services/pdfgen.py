"""A tiny PDF writer (no extra packages): A4 pages, Helvetica text, headings, wrapped lines, simple rules.
Good enough for a one-page-or-more deal summary that people can print, share or keep."""
import textwrap

PAGE_W, PAGE_H, MARGIN = 595, 842, 50


def _esc(s):
    s = str(s).encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Pdf:
    def __init__(self, title="AmataShield"):
        self.title = title
        self.pages, self.ops, self.y = [], [], PAGE_H - MARGIN

    def _space(self, h):
        if self.y - h < MARGIN + 20:
            self._finish_page()
        self.y -= h

    def _finish_page(self):
        n = len(self.pages) + 1
        self.ops.append(f"BT /F1 8 Tf 0.4 0.45 0.5 rg {MARGIN} 28 Td ({_esc(self.title)} - page {n}) Tj ET")
        self.pages.append("\n".join(self.ops))
        self.ops, self.y = [], PAGE_H - MARGIN

    def text(self, s, size=10, bold=False, color=(0.09, 0.13, 0.18), indent=0, width=95):
        for line in textwrap.wrap(str(s), width=int(width * 10 / size)) or [""]:
            self._space(size + 4)
            font = "F2" if bold else "F1"
            r, g, b = color
            self.ops.append(f"BT /{font} {size} Tf {r} {g} {b} rg {MARGIN + indent} {self.y} Td ({_esc(line)}) Tj ET")

    def heading(self, s):
        self._space(8)
        self.text(s, 13, True, (0.04, 0.36, 0.23))
        self.rule()

    def rule(self):
        self._space(4)
        self.ops.append(f"0.86 0.9 0.88 RG 0.8 w {MARGIN} {self.y} m {PAGE_W - MARGIN} {self.y} l S")

    def kv(self, key, value):
        self._space(14)
        self.ops.append(f"BT /F2 9.5 Tf 0.36 0.42 0.47 rg {MARGIN} {self.y} Td ({_esc(key)}) Tj ET")
        first, *rest = textwrap.wrap(str(value if value not in (None, "") else "-"), 70) or ["-"]
        self.ops.append(f"BT /F1 10 Tf 0.09 0.13 0.18 rg {MARGIN + 150} {self.y} Td ({_esc(first)}) Tj ET")
        for line in rest:
            self._space(13)
            self.ops.append(f"BT /F1 10 Tf 0.09 0.13 0.18 rg {MARGIN + 150} {self.y} Td ({_esc(line)}) Tj ET")

    def output(self):
        if self.ops or not self.pages:
            self._finish_page()
        objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        for content in self.pages:
            data = content.encode("latin-1")
            objs.append(f"<< /Length {len(data)} >>\nstream\n{content}\nendstream")
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                        f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {len(objs)} 0 R >>")
            kids.append(f"{len(objs)} 0 R")
        objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
        objs.append(f"<< /Title ({_esc(self.title)}) /Producer (AmataShield) >>")
        out, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, o in enumerate(objs, 1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode()
        out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {len(objs)} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)


def deal_pdf(d, generated_at):
    """Build the PDF for one deal from the same dictionary the deal page uses (services.transactions.detail)."""
    p = Pdf(f"AmataShield deal {d['id']}")
    p.text("AmataShield", 20, True, (0.04, 0.36, 0.23))
    p.text("Transparent dairy deals, shared evidence", 10, False, (0.36, 0.42, 0.47))
    p.text(f"Deal record {d['id']}  -  exported {generated_at[:16].replace('T', ' ')} UTC", 10, True)
    p.heading("Agreement")
    for k, v in (("Status", d["status"].replace("_", " ").title()), ("Payment status", d["payment_status"].replace("_", " ").title()),
                 ("Seller", f"{d['seller']['full_name']} ({d['seller']['role']}){' - verified' if d['seller']['is_verified'] else ''}"),
                 ("Buyer", f"{d['buyer']['full_name']} ({d['buyer']['role']}){' - verified' if d['buyer']['is_verified'] else ''}"),
                 ("Litres booked", f"{d['litres']:g} L"), ("Litres accepted", f"{d['accepted_litres']:g} L" if d["accepted_litres"] is not None else "-"),
                 ("Price per litre", f"{d['price_per_litre']:,} RWF"), ("Total value", f"{d['total_value']:,} RWF"),
                 ("Place", f"{d['location_name']}{', ' + d['district'] if d['district'] else ''}"),
                 ("Seller accepted", d["seller_accepted_at"]), ("Buyer accepted", d["buyer_accepted_at"]),
                 ("Quality range agreed", "Lactometer {} to {}{}".format(d["quality_requirements"]["min_lactometer"] or "-",
                                                                       d["quality_requirements"]["max_lactometer"] or "-",
                                                                       f", max {d['quality_requirements']['max_temperature_c']} C" if d["quality_requirements"]["max_temperature_c"] else "")),
                 ("Other terms", d["terms"])):
        p.kv(k, v)
    if d["quality_checks"]:
        p.heading("Quality checks")
        for q in d["quality_checks"]:
            p.kv(q["stage"].title(), f"reading {q['reading_sg'] or '-'}, temperature {q['temperature_c'] if q['temperature_c'] is not None else '-'} C, "
                                      f"result: {q['result'].replace('_', ' ').lower()}{' (accepted by buyer)' if q['waived'] else ''} - {q['created_at']}")
    if d["payments"]:
        p.heading("Payments (reported between users; AmataShield does not move money)")
        for x in d["payments"]:
            p.kv(x["purpose"].title(), f"{x['amount_due_rwf']:,} RWF due, {x['payer']} to {x['payee']}: {x['status'].lower()}"
                                       f"{', ref ' + x['reference'] if x['reference'] else ''}")
    if d["disputes"]:
        p.heading("Disputes")
        for x in d["disputes"]:
            p.kv(x["id"], f"{x['category']} - {x['status'].lower()} - opened {x['created_at']}")
    if d["evidence"]:
        p.heading("Evidence files (fingerprints show a file was not changed after upload)")
        for e in d["evidence"]:
            p.kv(e["category"].replace("_", " ").capitalize(), f"by {e['submitted_by']}, {e['created_at']}, SHA-256 {e['sha256'][:16]}...")
    p.heading("History")
    for t in d["timeline"]:
        p.text(f"{t['at'].replace('T', ' ')[:16]}  {t['action'].replace('_', ' ').lower()}  -  {t['actor']}", 9)
    p.rule()
    p.text("This is a copy of the AmataShield record. It is not a tax invoice, a bank statement or a food-safety "
           "certificate. A lactometer reading is one indicator only.", 8.5, False, (0.36, 0.42, 0.47))
    return p.output()
