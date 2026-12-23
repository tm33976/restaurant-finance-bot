import os
import unittest

os.environ["NAMMA_TODAY"] = "2026-12-17"

from namma.engine import answer
from namma.money import inr

# Summary sheet, October Zomato net sales and November Koramangala net sales.
OCT_ZOMATO_NET = 2883611 * 100
NOV_KORAMANGALA = 2401319 * 100
OCT_ZOMATO_RECEIVED = 230006665  # ₹23,00,066.65
OUTSTANDING = 421121550  # ₹42,11,215.50
OVERDUE = 186008270  # ₹18,60,082.70
BANK = 1916503195  # ₹1,91,65,031.95


class QuestionTests(unittest.TestCase):
    def test_zomato_october_does_not_match_sales(self):
        result = answer(
            "How much did Zomato pay us in October, and does it match our sales?",
            "q-zomato",
        )
        self.assertEqual(result.facts["received"], OCT_ZOMATO_RECEIVED)
        self.assertEqual(result.facts["net_sales"], OCT_ZOMATO_NET)
        self.assertFalse(result.facts["matches"])
        self.assertIn("do not match", result.headline.lower())
        self.assertIn(inr(OCT_ZOMATO_RECEIVED), result.headline)
        self.assertIn(inr(OCT_ZOMATO_NET), result.headline)
        self.assertTrue(result.sources)

    def test_swiggy_after_brief_is_still_swiggy(self):
        answer("How much did Zomato pay us in October, and does it match our sales?", "q-shift")
        answer("What needs attention this week?", "q-shift")
        result = answer("What about Swiggy?", "q-shift")
        self.assertEqual(result.facts["aggregators"], ["Swiggy"])
        self.assertEqual(result.facts["months"], [10])
        self.assertIn("Swiggy", result.headline)
        self.assertIn("October", result.headline)

    def test_swiggy_followup_keeps_october(self):
        answer("How much did Zomato pay us in October, and does it match our sales?", "q-follow")
        result = answer("What about Swiggy?", "q-follow")
        self.assertEqual(result.facts["aggregators"], ["Swiggy"])
        self.assertEqual(result.facts["months"], [10])
        self.assertIn("Swiggy", result.headline)
        self.assertIn("October", result.headline)

    def test_unpaid_vendors(self):
        result = answer("Which vendors haven't we paid, and how much do we owe them?", "q-vendors")
        self.assertEqual(result.facts["outstanding"], OUTSTANDING)
        self.assertGreater(result.facts["vendors"], 1)
        self.assertIn(inr(OUTSTANDING), result.headline)
        self.assertIn("Ashirwad Oil Mills", result.headline)

    def test_best_outlet_last_month_is_koramangala(self):
        result = answer("Which outlet did best last month?", "q-best")
        self.assertEqual(result.facts["outlet"], "Koramangala")
        self.assertEqual(result.facts["month"], 11)
        self.assertEqual(result.facts["net"], NOV_KORAMANGALA)
        self.assertIn("Koramangala", result.headline)
        self.assertIn("November", result.headline)

    def test_overdue_and_cash(self):
        result = answer(
            "Which vendors are overdue, and what happens to cash if we pay them all this week?",
            "q-cash",
        )
        self.assertEqual(result.facts["overdue"], OVERDUE)
        self.assertEqual(result.facts["bank"], BANK)
        self.assertEqual(result.facts["left"], BANK - OVERDUE)
        self.assertIn(inr(OVERDUE), result.headline)
        self.assertIn(inr(BANK - OVERDUE), result.headline)
        choices = {choice["id"]: choice for choice in result.decision["choices"]}
        self.assertEqual(choices["overdue"]["left"], inr(BANK - OVERDUE))
        self.assertEqual(result.facts["all_open"], OUTSTANDING)
        self.assertEqual(choices["all_open"]["left"], inr(BANK - OUTSTANDING))
        self.assertEqual(result.proofs[0]["amount"], inr(OVERDUE))
        self.assertEqual(len(result.proofs[0]["rows"]), 31)
        held = result.facts["held"]
        self.assertEqual(choices["hold_largest"]["pay"], inr(OVERDUE - held))
        self.assertGreater(held, 0)

    def test_upi_share_dine_in_october(self):
        from namma.books import load_books

        books = load_books()
        frame = books.sales[(books.sales["month"] == 10) & (books.sales["channel"] == "Dine-in")]
        upi = int(frame["upi"].sum())
        collected = int(frame["cash"].sum() + frame["upi"].sum() + frame["card"].sum())
        result = answer("What is upi sales percentage for dine-in in oct ?", "q-upi")
        self.assertEqual(result.facts["upi"], upi)
        self.assertEqual(result.facts["collected"], collected)
        self.assertAlmostEqual(result.facts["upi_share"], round(upi / collected * 100, 2))
        self.assertIn("UPI", result.headline)
        self.assertNotIn("68,59,651", result.headline)
        self.assertLessEqual(len(result.text.splitlines()), 3)

    def test_upi_order_percentage_is_not_invented(self):
        result = answer(
            "What is the percentage of UPI among total orders placed in the outlet?",
            "q-upi-orders",
        )
        self.assertFalse(result.facts["order_share_available"])
        self.assertIn("will not invent", result.headline.lower())
        self.assertIn("UPI", result.headline)

    def test_brief_names_overdue_and_bank(self):
        result = answer("What needs attention this week?", "q-brief")
        self.assertEqual(result.facts["overdue"], OVERDUE)
        self.assertEqual(result.facts["bank"], BANK)
        self.assertIn("Koramangala", result.headline)

    def test_biggest_zomato_gap_names_an_outlet(self):
        result = answer(
            "Compare Zomato payouts to sales for each outlet in October. Which gap is biggest?",
            "q-gap",
        )
        self.assertEqual(result.facts["months"], [10])
        self.assertEqual(result.facts["aggregators"], ["Zomato"])
        self.assertIn(result.facts["biggest_outlet"], result.headline)
        self.assertGreater(result.facts["biggest_gap"], 0)
        self.assertEqual(len(result.table.rows), 8)


if __name__ == "__main__":
    unittest.main()
