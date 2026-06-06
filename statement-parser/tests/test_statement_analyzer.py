import contextlib
import io
import logging
import unittest
from pathlib import Path


TEST_STATEMENTS = Path(__file__).resolve().parents[1] / "test_statements"
OPAY_EXCEL = TEST_STATEMENTS / "EMEDIONG STEPHEN PETER_7026995207_20260520221436.xlsx"
ACCESS_PDF = TEST_STATEMENTS / "Statement_0823154036_20250302204120.pdf"
PALMPAY_PDF = TEST_STATEMENTS / "Statements download_20260522072401_6c344683-7b04-4447-bf18-fe1c53cbe243.pdf"


class StatementAnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)

        from parser import parse_statement
        from statement_analyzer import analyze_statement

        cls.opay = analyze_statement(_parse_quietly(parse_statement, OPAY_EXCEL))
        cls.access = analyze_statement(_parse_quietly(parse_statement, ACCESS_PDF))
        cls.palmpay = analyze_statement(_parse_quietly(parse_statement, PALMPAY_PDF))

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def test_opay_analysis_includes_betting_and_pass_quality(self):
        self.assertEqual(self.opay["quality"]["reconciliation_status"], "PASS")
        self.assertGreater(self.opay["betting"]["total_staked"], 0.0)
        self.assertGreater(self.opay["betting"]["transaction_count"], 0)
        self.assertGreater(self.opay["cashflow"]["total_inflow"], 0.0)
        self.assertGreater(self.opay["cashflow"]["total_outflow"], 0.0)

    def test_access_analysis_includes_bank_charges_and_no_ocr(self):
        self.assertEqual(self.access["quality"]["reconciliation_status"], "PASS")
        self.assertGreater(self.access["bank_charges"]["total"], 0.0)
        self.assertGreater(self.access["bank_charges"]["transaction_count"], 0)
        self.assertEqual(self.access["quality"]["ocr_count"], 0)

    def test_palmpay_analysis_includes_loans_savings_and_warning_quality(self):
        self.assertEqual(self.palmpay["quality"]["reconciliation_status"], "PASS_WITH_WARNINGS")
        self.assertGreater(self.palmpay["loans"]["loan_disbursement_total"], 0.0)
        self.assertGreater(self.palmpay["loans"]["loan_repayment_total"], 0.0)
        self.assertGreater(self.palmpay["savings"]["transaction_count"], 0)
        self.assertIn(
            "Reconciliation passed with warnings; review statement quality notes.",
            self.palmpay["risk_flags"],
        )

    def test_empty_input_returns_safe_zero_report(self):
        from statement_analyzer import analyze_statement

        report = analyze_statement({})

        self.assertEqual(report["cashflow"]["total_inflow"], 0.0)
        self.assertEqual(report["cashflow"]["total_outflow"], 0.0)
        self.assertEqual(report["cashflow"]["total_transactions"], 0)
        self.assertEqual(report["expense_categories"], [])
        self.assertEqual(report["income_sources"], [])
        self.assertEqual(report["risk_flags"], [])

    def test_synthetic_grouping_and_risk_flags(self):
        from statement_analyzer import analyze_statement

        parsed_output = {
            "metadata": {"platform": "synthetic"},
            "summary": {
                "classification_rate": 75.0,
                "unclassified": 1,
                "low_confidence": 1,
                "ocr_transactions": 1,
            },
            "reconciliation": {
                "overall_status": "FAIL",
                "status_detail": "Closing balance does not reconcile.",
            },
            "transactions": [
                {
                    "transaction_type": "betting_stake",
                    "counterparty_name": "BetKing",
                    "debit": 800.0,
                    "credit": 0.0,
                    "description_raw": "Betting",
                    "ocr_extracted": False,
                    "confidence": "high",
                },
                {
                    "transaction_type": "pos_withdrawal",
                    "counterparty_name": "Agent",
                    "debit": 200.0,
                    "credit": 0.0,
                    "description_raw": "POS",
                    "ocr_extracted": True,
                    "confidence": "low",
                },
                {
                    "transaction_type": "transfer_reversal",
                    "counterparty_name": "Sender",
                    "debit": 0.0,
                    "credit": 100.0,
                    "description_raw": "Reversal",
                    "is_reversal": True,
                },
            ],
        }

        report = analyze_statement(parsed_output)

        self.assertEqual(report["cashflow"]["total_inflow"], 100.0)
        self.assertEqual(report["cashflow"]["total_outflow"], 1000.0)
        self.assertEqual(report["betting"]["total_staked"], 800.0)
        self.assertEqual(report["cash_withdrawals"]["total"], 200.0)
        self.assertEqual(report["reversals"]["count"], 1)
        self.assertIn("Reconciliation failed; parsed rows may be incomplete.", report["risk_flags"])
        self.assertIn("High betting activity relative to total outflow.", report["risk_flags"])
        self.assertIn("Low-confidence OCR transactions require manual review.", report["risk_flags"])
        self.assertIn("High unclassified transaction rate; review narration patterns.", report["risk_flags"])


def _parse_quietly(parse_statement, filepath):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return parse_statement(str(filepath), save_output=False, generate_pdf=False)


if __name__ == "__main__":
    unittest.main()
