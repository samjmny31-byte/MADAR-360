"""Run offline with python server/test_trace_stock.py (only synthetic in-memory data)."""

from html import escape, unescape
import re
import sqlite3
import unittest
from urllib.parse import parse_qs, urlsplit

from test_campus import isolated
from trace_stock import render, seed_demo


def fields(**data):
    return {k: [str(v)] for k, v in data.items()}


def plain(html):
    return unescape(re.sub("<[^>]+>", "", html))


def stats(html):
    return {label: plain(value) for label, value in
            re.findall(r"<small>([^<]+)</small><b>(.*?)</b>", html)}


def table(html, title):
    content = html.split(f"<h2>{title}</h2>", 1)[1].split("</table>", 1)[0]
    return [[plain(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
            for row in re.findall(r"<tbody>(.*?)</tbody>", content, re.S)[0].split("</tr>") if "<td>" in row]


def links(html):
    return [urlsplit(unescape(href)) for href in re.findall(r'href="([^"]+)"', html)]


class StockTraceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for init in ("stock_init", "po_init", "match_init", "voucher_init"):
            isolated[init](self.db)
        self.roles = {k: ["Test", "admin", "byc2"] for k in
                      ("byc3", "byc2", "byc9", "byc11", "byc12", "byc1")}

    def report(self, uid="byc11", *, demo=False, **params):
        ctx = dict(mode="stock", user=uid, roles=self.roles, params=params, demo=demo,
                   base="/operations" if demo else "/staff/trace")
        before = self.db.total_changes
        self.db.execute("pragma query_only=on")
        try:
            return render(self.db, ctx)
        finally:
            self.db.execute("pragma query_only=off")
            self.assertEqual(self.db.total_changes, before)

    def order(self, ref, *, owner="byc3", vendor="SUP-01", bill="BILL-123/1",
              sku="LAB-1", qty=10, stage="received"):
        po = isolated["po_save"]
        data = fields(op="pending", sku=sku, item="عينة", qty=qty, price=987654, vendor=vendor)
        self.assertIsNone(po(self.db, self.roles, owner, ref, data))
        boss = self.roles[owner][2]
        if stage != "pending":
            review = fields(op="rejected" if stage == "rejected" else "approved", reason="PRIVATE-NOTE")
            self.assertIsNone(po(self.db, self.roles, boss, ref, review))
        if stage == "received":
            rec = fields(op="received", invoice=bill)
            for _ in range(2):
                self.assertIsNone(po(self.db, self.roles, "byc11", ref, rec))

    def move(self, key, op, qty, party, sku="LAB-1", user="byc11"):
        day = self.db.execute("select max(day) from stock_moves where sku=?", (sku,)).fetchone()[0]
        data = fields(op=op, sku=sku, qty=qty, party=party, day=day)
        return isolated["stock_save"](self.db, user, key, data)

    def test_access_fails_before_data_access(self):
        good = dict(mode="stock", base="/staff/trace", user="byc11", demo=False,
                    params={"user": "byc9", "demo": "1"})
        for delta in ({"user": "byc1"}, {"user": "byc12"}, {"user": None}, {"mode": "people"},
                      {"base": "/operations"}, {"base": "//outside.invalid"}, {"demo": True}):
            with self.subTest(delta=delta):
                report = render(None, {**good, **delta})
                self.assertIn("لا تملك صلاحية", report)
                self.assertNotIn("<form", report)

    def test_demo_receipt_to_return_and_yemen_clocks(self):
        seed_demo(self.db)
        report = self.report(demo=True)
        self.assertEqual(stats(report), {"المستلم بالشراء": "10", "في المخزن": "5",
                                         "في العهد": "3", "المستهلك": "2"})
        self.assertIn("10 − 6 + 1 = 5", report)
        self.assertIn("6 − 2 − 1 = 3", report)
        self.assertIn("تطابقت أرصدة السجل", report)
        self.assertIn("5 + 3 + 2 = 10", report)
        rows = table(report, "سجل حركات الصنف")
        self.assertEqual([r[4:] for r in rows], [["10", "10", "0", "0"], ["6", "4", "6", "0"],
                                                 ["2", "4", "4", "2"], ["1", "5", "3", "2"]])
        self.assertTrue(all("byc11" in row[2] for row in rows))
        self.assertIn("PO-aaaaaaaaaa", rows[0][0])
        self.assertTrue(all("PO-" not in r[0] for r in rows[1:]))
        self.assertIn("2026-11-02 09:30:00", rows[0][1])
        self.assertEqual(table(report, "العهد حسب المستلم"), [["LAB-01", "3"]])
        self.assertIn("2026-11-01 08:20:00", report)
        self.assertIn("2026-11-02 10:00:00", report)
        self.assertEqual([l.path for l in links(report)], ["/operations"] * len(links(report)))
        self.assertIn('method="get" action="/operations"', report)
        self.assertNotIn('method="post"', report)
        self.db.execute("update stock_moves set recorded='2026-11-03 23:22:11' where op='issue'")
        self.db.execute("update stock_moves set recorded=null where op='return'")
        rows = table(self.report(demo=True), "سجل حركات الصنف")
        self.assertIn("2026-11-03", rows[1][1])
        self.assertIn("2026-11-04 02:22:11", rows[1][1])
        self.assertIn("وقت غير موثّق", rows[-1][1])
        with self.assertRaises(ValueError):
            seed_demo(self.db)

    def test_actual_hosted_writes_retries_and_restore(self):
        ref = "b" * 32
        self.order(ref)
        self.assertTrue(self.move("9" * 32, "issue", 11, "R1"))
        self.assertTrue(self.move("9" * 32, "issue", 1, "R1", user="byc9"))
        for _ in range(2):
            self.assertIsNone(self.move("1" * 32, "issue", 6, "R1"))
        self.assertTrue(self.move("1" * 32, "issue", 2, "R1"))
        self.assertTrue(self.move("2" * 32, "use", 1, "R2"))
        self.assertIsNone(self.move("2" * 32, "use", 2, "R1"))
        self.assertTrue(self.move("3" * 32, "return", 5, "R1"))
        self.assertIsNone(self.move("3" * 32, "return", 1, "R1"))
        self.db.commit()
        result = self.report(ref="PO-bbbbbbbbbb")
        self.assertEqual(len(table(result, "سجل حركات الصنف")), 4)
        self.assertEqual(list(stats(result).values()), ["10", "5", "3", "2"])
        for q in ({"sku": "lab-1"}, {"ref": " bill-123/1 "}, {"ref": ref},
                  {"ref": "PO-" + ref.upper(), "sku": "LAB-1"}):
            self.assertEqual(stats(self.report(**q)), stats(result))
        restored = sqlite3.connect(":memory:")
        self.addCleanup(restored.close)
        self.db.backup(restored)
        self.assertEqual(restored.execute("pragma integrity_check").fetchone(), ("ok",))
        self.db = restored
        self.assertEqual(self.report(ref="PO-bbbbbbbbbb"), result)

    def test_invoice_and_voucher_scopes_follow_hosted(self):
        ref, bill = "f" * 32, "BILL-123/1"
        self.order(ref)
        self.assertIn(bill, self.report(sku="LAB-1"))
        finance = self.report("byc9", sku="LAB-1")
        self.assertNotIn(bill, finance)
        self.assertNotIn("byc3", finance)
        self.assertNotIn("الموافقة", finance)
        self.assertIn("بانتظار المطابقة", finance)
        self.assertNotIn("<table>", self.report("byc9", ref=bill))
        self.assertNotIn("<table>", self.report("byc9", ref=bill, user="byc11"))
        match = fields(ref=ref, vendor="SUP-01", sku="LAB-1", qty=10, price=987654, invoice="WRONG")
        self.assertIsNone(isolated["match_save"](self.db, "byc12", "1" * 32, match))
        self.assertIn("اختلاف في مرجع البند", self.report(sku="LAB-1"))
        self.assertNotIn("WRONG", self.report("byc9", sku="LAB-1"))
        self.assertNotIn(bill, self.report("byc9", sku="LAB-1"))
        match["invoice"] = [bill]
        self.assertIsNone(isolated["match_save"](self.db, "byc12", "2" * 32, match))
        voucher = fields(ref=ref, op="prepare", revision=0, note="NOT-FOR-STOCK")
        self.assertIsNone(isolated["voucher_save"](self.db, "byc12", "3" * 32, voucher))
        finance = self.report("byc9", ref=bill)
        store = self.report(sku="LAB-1")
        self.assertIn("PV-ffffffffff", finance)
        self.assertIn("byc12", finance)
        self.assertIn(bill, self.report("byc9", sku="LAB-1"))
        self.assertNotIn("PV-", store)
        self.assertNotIn("byc12", store)
        for secret in ("NOT-FOR-STOCK", "PRIVATE-NOTE", "987654", "987,654", "ريال"):
            self.assertNotIn(secret, finance + store)
        # A historical match string alone cannot authorize the voucher or invoice.
        for clause in ("actor='byc1'", "qty=9", "invoice='BAD'", "sku='OTHER'",
                       "vendor='PRIVATE'", "price=1"):
            with self.subTest(clause=clause):
                self.db.execute("savepoint corrupt")
                self.db.execute("update invoice_reviews set " + clause + " where result='مطابق'")
                self.assertFalse(self.db.execute(isolated["V_SOURCE"]).fetchall())
                finance = self.report("byc9", sku="LAB-1")
                self.assertNotIn(bill, finance)
                self.assertNotIn("PV-", finance)
                self.db.execute("rollback to corrupt")
                self.db.execute("release corrupt")

    def test_scope_changes_pending_rejected_and_unreceived_stock(self):
        self.roles["byc3"][2] = "byc9"
        self.order("1" * 32, sku="REQUEST", vendor="CONFIDENTIAL", stage="pending")
        self.order("2" * 32, sku="DENIED", stage="rejected")
        self.order("3" * 32, sku="WAITING", stage="approved")
        self.order("4" * 32, owner="byc11", sku="OWN", stage="pending")
        self.assertIn("CONFIDENTIAL", self.report("byc9", sku="REQUEST"))
        self.assertIn("مرفوض", self.report("byc9", sku="DENIED"))
        self.assertIn("بانتظار المراجعة", self.report(sku="OWN"))
        store = self.report()
        self.assertNotIn("REQUEST", store)
        self.assertNotIn("DENIED", store)
        self.assertIn("WAITING", store)
        self.assertNotIn("<table>", self.report(ref="PO-" + "1" * 32))
        self.assertIn("بانتظار الاستلام", self.report(sku="WAITING"))
        self.assertNotIn('class="stats"', self.report(sku="WAITING"))
        self.roles["byc3"][2] = "byc2"
        for sku in ("REQUEST", "DENIED", "WAITING"):
            self.assertNotIn("<table>", self.report("byc9", sku=sku))
            self.assertNotIn(sku, self.report("byc9"))

    def test_multiple_receipts_same_short_ref_or_invoice_never_imply_a_batch(self):
        first, second = "a" * 32, "a" * 10 + "e" * 22
        self.order(first)
        self.order(second, vendor="SUP-02", qty=20)
        self.assertIsNone(self.move("c" * 32, "issue", 12, "BENCH"))
        for ref in ("PO-aaaaaaaaaa", "BILL-123/1"):
            report = self.report(ref=ref)
            self.assertIn("يتكرر المرجع", report)
            self.assertNotIn('class="stats"', report)
            self.assertEqual(len(table(report, "طلبات الشراء والاستلام")), 2)
            self.assertTrue(all("PO-" + code in report for code in (first, second)))
        report = self.report(ref="PO-" + second)
        self.assertEqual(len(table(report, "طلبات الشراء والاستلام")), 1)
        self.assertEqual(list(stats(report).values()), ["30", "18", "12", "0"])
        self.assertIn("لا تحدّد دفعة شراء بعينها", report)
        self.assertNotIn("PO-", table(report, "سجل حركات الصنف")[-1][0])
        self.db.execute("update stock_moves set ticket=? where ticket=?", ("a" * 10 + "f" * 22, first))
        report = self.report(sku="LAB-1")
        self.assertIn("دون ربط موثّق", report)
        self.assertIn("تحقّق من حركة الاستلام", report)
        self.assertNotIn("تطابقت أرصدة السجل", report)

    def test_discrepancies_include_temporary_party_and_stock_underflow(self):
        seed_demo(self.db)
        for clause in ("cost=99", "party='UNEXPECTED'", "qty=8", "actor='byc1'", "item='ALT'"):
            with self.subTest(clause=clause):
                self.db.execute("savepoint tamper")
                self.db.execute("update stock_moves set " + clause + " where op='buy'")
                report = self.report(sku="IT-001")
                self.assertIn("تحقّق من حركة الاستلام", report)
                self.assertNotIn("تطابقت أرصدة السجل", report)
                self.db.execute("rollback to tamper")
                self.db.execute("release tamper")
        self.db.execute("update stock_moves set qty=11 where op='issue'")
        self.db.execute("update stock_moves set party='OTHER' where op='use'")
        report = self.report(sku="IT-001")
        self.assertIn("رصيد سالب في المخزن", report)
        self.assertIn("عهدة سالبة", report)
        self.assertEqual(stats(report)["في المخزن"], "0")
        self.assertEqual(table(report, "العهد حسب المستلم"), [["LAB-01", "10"], ["OTHER", "-2"]])
        self.db.execute("delete from stock_moves")
        report = self.report(sku="IT-001")
        self.assertIn("لا يمكن حساب الرصيد", report)
        self.assertIn("تحقّق من حركة الاستلام", report)
        self.assertEqual(stats(report), {})

    def test_invalid_quantities_do_not_become_zero_and_blocked_review_is_labelled(self):
        self.order("8" * 32, owner="byc12")
        self.assertIn("بانتظار مراجع مستقل", self.report("byc9", sku="LAB-1"))
        self.assertNotIn("بانتظار مراجع مستقل", self.report("byc11", sku="LAB-1"))
        self.db.execute("update stock_moves set qty='bad'")
        report = self.report(sku="LAB-1")
        self.assertIn("تعذّر حساب الرصيد", report)
        self.assertEqual(stats(report), {})

    def test_invalid_and_nonmatching_filters_never_widen_results(self):
        self.assertIn("لا توجد أصناف", self.report())
        seed_demo(self.db)
        for q in ({"sku": "IT"}, {"ref": "INV-101"}, {"ref": "PO-aaaaaaaaa"},
                  {"sku": "DIFFERENT", "ref": "INV-101/1"}, {"sku": "IT-001", "ref": "X" * 49},
                  {"sku": "IT-001", "ref": "%"}, {"sku": "X" * 33}, {"sku": "يتتبع"},
                  {"sku": "IT-001", "page": "-3"}, {"opage": "0"}, {"hpage": "9" * 100},
                  {"ref": "1' or 1=1 --"}, {"sku": '"><img onerror="alert(1)">'}, {"sku": " "}):
            with self.subTest(**q):
                report = self.report(**q)
                self.assertNotIn("<table>", report)
                self.assertNotIn("<img", report)
                self.assertNotIn("LAB-01", report)
                self.assertIn("كل الأصناف", report)
                self.assertEqual(stats(report), {})

    def test_stored_text_escaping_and_url_minimization(self):
        value = 'اسم <اختبار> "خاص" & شخص'
        self.order("9" * 32, vendor=value)
        self.assertIsNone(self.move("b" * 32, "issue", 1, value))
        self.db.execute("update stock_moves set item=?,actor=? where op='issue'", (value, value))
        report = self.report(sku="LAB-1", user="byc11", unsafe="PRIVATE")
        self.assertIn(escape(value), report)
        self.assertNotIn(value, report)
        self.assertNotIn("PRIVATE", report)
        for link in links(report):
            self.assertEqual(link.path, "/staff/trace")
            query = parse_qs(link.query)
            self.assertEqual(query["view"], ["stock"])
            self.assertLessEqual(set(query), {"view", "sku", "ref", "page", "opage", "hpage"})
            self.assertFalse(any(value in values for values in query.values()))

    def test_paginated_replay_keeps_full_totals_and_custody(self):
        self.order("a" * 32, qty=100)
        for n in range(1, 28):
            self.assertIsNone(self.move(f"{n:032x}", "issue", 2, f"LAB-{n:02}"))
        first = self.report(ref="BILL-123/1")
        next_page = self.report(ref="BILL-123/1", page="2", hpage="2")
        self.assertEqual(stats(first), stats(next_page))
        self.assertEqual(list(stats(first).values()), ["100", "46", "54", "0"])
        self.assertEqual(len(table(first, "سجل حركات الصنف")), 25)
        self.assertEqual(len(table(next_page, "سجل حركات الصنف")), 3)
        self.assertEqual(table(next_page, "سجل حركات الصنف")[0][-3:], ["50", "50", "0"])
        self.assertEqual(table(next_page, "العهد حسب المستلم"), [["LAB-26", "2"], ["LAB-27", "2"]])
        queries = [parse_qs(link.query) for link in links(first)]
        for key in ("page", "hpage"):
            self.assertIn({"view": ["stock"], "ref": ["BILL-123/1"], key: ["2"]}, queries)

    def test_index_and_order_pagination(self):
        for i in range(26):
            self.order(f"{i:032x}", sku=f"SKU-{i:02}", stage="approved")
            self.order(f"{i+26:032x}", sku="COMMON", stage="approved")
        self.assertEqual(len(table(self.report(), "اختر صنفًا لعرض سجله")), 25)
        self.assertEqual(len(table(self.report(page="2"), "اختر صنفًا لعرض سجله")), 2)
        self.assertEqual(len(table(self.report(sku="COMMON"), "طلبات الشراء والاستلام")), 25)
        self.assertEqual(len(table(self.report(sku="COMMON", opage="2"), "طلبات الشراء والاستلام")), 1)


if __name__ == "__main__":
    unittest.main()
