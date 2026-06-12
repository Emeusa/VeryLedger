import contextlib
import csv
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
TEST_STATEMENTS = PROJECT_ROOT / "test_statements"

OPAY_EXCEL = TEST_STATEMENTS / "EMEDIONG STEPHEN PETER_7026995207_20260520221436.xlsx"
ACCESS_PDF = TEST_STATEMENTS / "Statement_0823154036_20250302204120.pdf"
PALMPAY_PDF = TEST_STATEMENTS / "Statements download_20260522072401_6c344683-7b04-4447-bf18-fe1c53cbe243.pdf"


class ParserRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)

        from parser import parse_statement

        cls.output_before = _output_snapshot()
        cls.opay = _parse_quietly(parse_statement, OPAY_EXCEL)
        cls.access = _parse_quietly(parse_statement, ACCESS_PDF)
        cls.palmpay = _parse_quietly(parse_statement, PALMPAY_PDF)
        cls.output_after = _output_snapshot()

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def test_import_parse_statement_has_no_output_side_effects(self):
        command = [
            sys.executable,
            "-c",
            "from parser import parse_statement; print(callable(parse_statement))",
        ]
        result = subprocess.run(
            command,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "True")
        self.assertEqual(result.stderr.strip(), "")

    def test_opay_excel_regression(self):
        self.assertEqual(self.opay["metadata"]["platform"], "opay")
        self.assertEqual(self.opay["metadata"]["file_type"], "excel")
        self.assertEqual(len(self.opay["transactions"]), 576)
        self.assertEqual(self.opay["reconciliation"]["overall_status"], "PASS")
        self.assertEqual(self.opay["summary"]["classification_rate"], 100.0)
        self.assertEqual(self.opay["summary"]["classified"], 576)
        self.assertEqual(self.opay["summary"]["unclassified"], 0)
        self.assert_transactions_follow_schema(self.opay["transactions"])

    def test_access_pdf_regression(self):
        self.assertEqual(self.access["metadata"]["platform"], "access")
        self.assertEqual(self.access["metadata"]["file_type"], "pdf_text")
        self.assertEqual(self.access["metadata"]["period_start"], "2025-01-01")
        self.assertEqual(self.access["metadata"]["period_end"], "2025-12-30")
        self.assertEqual(len(self.access["transactions"]), 259)
        self.assertEqual(self.access["reconciliation"]["overall_status"], "PASS")
        self.assertEqual(self.access["reconciliation"]["platform_type"], "traditional")
        self.assertGreaterEqual(self.access["summary"]["classification_rate"], 85.0)
        self.assertAlmostEqual(
            self.access["reconciliation"]["closing_balance_difference"],
            0.0,
            places=2,
        )
        self.assert_transactions_follow_schema(self.access["transactions"])

    def test_palmpay_pdf_regression(self):
        self.assertEqual(self.palmpay["metadata"]["platform"], "palmpay")
        self.assertEqual(self.palmpay["metadata"]["file_type"], "pdf_text")
        self.assertEqual(len(self.palmpay["transactions"]), 125)
        self.assertEqual(self.palmpay["reconciliation"]["overall_status"], "PASS_WITH_WARNINGS")
        self.assertFalse(self.palmpay["reconciliation"]["balance_check_available"])
        self.assertTrue(self.palmpay["reconciliation"]["header_totals_match"])
        self.assertGreaterEqual(self.palmpay["summary"]["classification_rate"], 85.0)
        self.assert_transactions_follow_schema(self.palmpay["transactions"])

    def test_save_output_false_generate_pdf_false_does_not_create_output_files(self):
        self.assertEqual(self.output_before, self.output_after)

    def test_access_save_output_filename_uses_period_end(self):
        from parser import parse_statement

        current_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                os.chdir(temp_dir)
                _parse_quietly(parse_statement, ACCESS_PDF, save_output=True, generate_pdf=False)
            finally:
                os.chdir(current_cwd)

            output_files = list((Path(temp_dir) / "output").glob("*_parsed.json"))
            review_files = list((Path(temp_dir) / "output").glob("*_review_queue.csv"))

        self.assertEqual(len(output_files), 1)
        self.assertEqual(len(review_files), 1)
        self.assertIn("0823154036_2025-01-01_2025-12-30_parsed.json", output_files[0].name)
        self.assertIn("0823154036_2025-01-01_2025-12-30_review_queue.csv", review_files[0].name)
        self.assertNotIn("unknown_end", output_files[0].name)

    def test_output_path_sanitizes_metadata_filename_components(self):
        from parser import _output_path

        current_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                os.chdir(temp_dir)
                output_path = _output_path(r"..\..\CON/<bad>|name?.json")
            finally:
                os.chdir(current_cwd)

        self.assertEqual(output_path.parent, (Path(temp_dir) / "output").resolve())
        self.assertNotIn("..", output_path.name)
        self.assertNotIn("\\", output_path.name)
        self.assertNotIn("/", output_path.name)
        self.assertNotEqual(output_path.stem.upper(), "CON")

    def test_generate_pdf_default_creates_report(self):
        from parser import parse_statement

        current_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                os.chdir(temp_dir)
                parsed = _parse_quietly(
                    parse_statement,
                    OPAY_EXCEL,
                    save_output=False,
                    generate_pdf=True,
                )
                pdf_path = Path(temp_dir) / parsed["pdf_report_path"]
                self.assertTrue(pdf_path.exists())
                self.assertGreater(pdf_path.stat().st_size, 0)
            finally:
                os.chdir(current_cwd)

    def test_generated_pdf_text_contains_accountant_disclosures(self):
        try:
            import pdfplumber
        except ImportError:
            self.skipTest("pdfplumber is not installed")

        from parser import parse_statement

        current_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                os.chdir(temp_dir)
                parsed = _parse_quietly(
                    parse_statement,
                    OPAY_EXCEL,
                    save_output=False,
                    generate_pdf=True,
                )
                pdf_path = Path(temp_dir) / parsed["pdf_report_path"]
                with pdfplumber.open(str(pdf_path)) as pdf:
                    text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            finally:
                os.chdir(current_cwd)

        self.assertIn("Cash Basis", text)
        self.assertIn("NOT A COMPLETE FINANCIAL STATEMENT", text)
        self.assertIn("Review Queue", text)
        self.assertIn(self.opay["cash_flow_statement"]["period"]["label"], text)
        self.assertNotIn("P&L", text)

    def test_pdf_report_escapes_statement_derived_markup(self):
        try:
            import pdfplumber
        except ImportError:
            self.skipTest("pdfplumber is not installed")

        from report_generator import build_pdf_report

        report = dict(self.opay["cash_flow_statement"])
        report["account"] = dict(report["account"])
        report["account"]["name"] = "<b>Injected & Owner</b>"
        report["period"] = dict(report["period"])
        report["period"]["label"] = "2026-01 <bad"
        report["unresolved"] = dict(report["unresolved"])
        report["unresolved"]["count"] = 1
        report["unresolved"]["warning"] = "Review <b>this</b> & confirm"
        report["unresolved"]["transactions"] = [{
            "date": "2026-01-01",
            "description": "<b>Bad & broken < tag",
            "credit": 1.0,
            "debit": 0.0,
        }]

        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = Path(temp_dir) / "escaped.pdf"
            build_pdf_report(report, str(pdf_path), output_dir=temp_dir)
            with pdfplumber.open(str(pdf_path)) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)

        self.assertIn("<b>Injected & Owner</b>", text)
        self.assertIn("<b>Bad & broken < tag", text)

    def test_public_pdf_report_wrapper_refuses_unsafe_output_path(self):
        from report_generator import build_pdf_report

        with tempfile.TemporaryDirectory() as temp_dir:
            unsafe_path = Path(temp_dir).parent / "outside.pdf"
            with self.assertRaises(ValueError):
                build_pdf_report(
                    self.opay["cash_flow_statement"],
                    str(unsafe_path),
                    output_dir=temp_dir,
                )

    def test_pdf_extraction_timeout_terminates_worker(self):
        import parser

        def timeout_run(*args, **kwargs):
            raise subprocess.TimeoutExpired(args[0], kwargs.get("timeout"))

        with mock.patch.object(parser.subprocess, "run", side_effect=timeout_run):
            with self.assertRaises(RuntimeError) as context:
                parser._extract_pdf_with_timeout("fake.pdf", "pdf_text", "access", 0.01)

        self.assertIn("timed out", str(context.exception))

    def test_parser_output_includes_processing_metrics(self):
        summary = self.opay["summary"]
        metrics = self.opay["processing_metrics"]

        self.assertIn("parse_duration_seconds", self.opay)
        self.assertGreater(self.opay["parse_duration_seconds"], 0)
        self.assertEqual(summary["parse_duration_seconds"], metrics["parse_duration_seconds"])
        self.assertIn("classification_error_count", summary)
        self.assertIn("extraction_warning_count", summary)
        self.assertEqual(summary["classification_error_count"], 0)

    def test_dependency_audit_path_is_documented(self):
        requirements_dev = (PROJECT_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
        security_notes = (PROJECT_ROOT / "SECURITY.md").read_text(encoding="utf-8")

        self.assertIn("pip-audit==", requirements_dev)
        self.assertIn("requirements-lock.txt", security_notes)
        self.assertIn("pip_audit --cache-dir .\\.pip-audit-cache --disable-pip --no-deps -r requirements-lock.txt", security_notes)

    def test_access_parse_duration_stays_under_local_threshold(self):
        self.assertLess(self.access["summary"]["parse_duration_seconds"], 15.0)

    def test_report_transaction_counts_account_for_every_transaction(self):
        for parsed in (self.opay, self.access, self.palmpay):
            with self.subTest(platform=parsed["metadata"]["platform"]):
                counts = parsed["cash_flow_statement"]["transaction_counts"]
                accounted = sum(value for key, value in counts.items() if key != "total")
                self.assertEqual(accounted, counts["total"])

    def test_strict_transfer_policy_moves_generic_transfers_to_review(self):
        for parsed in (self.opay, self.palmpay):
            with self.subTest(platform=parsed["metadata"]["platform"]):
                review_transfers = [
                    transaction
                    for transaction in parsed["transactions"]
                    if transaction["accounting_category"] in {"review_transfer_in", "review_transfer_out"}
                ]

                self.assertGreater(len(review_transfers), 0)
                self.assertTrue(all(transaction["requires_user_review"] for transaction in review_transfers))
                self.assertTrue(all(not transaction["in_pnl"] for transaction in review_transfers))
                self.assertTrue(
                    all(transaction["classification_source"] == "policy:strict_transfer_review" for transaction in review_transfers)
                )
                self.assertEqual(len(parsed["review_queue"]), parsed["summary"]["requires_review"])

    def test_review_csv_round_trip_updates_reports_and_transaction_fields(self):
        from parser import parse_statement

        candidate = next(
            transaction
            for transaction in self.opay["transactions"]
            if transaction["accounting_category"] == "review_transfer_in"
        )

        current_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            corrections_path = Path(temp_dir) / "reviewed.csv"
            with corrections_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=[
                        "transaction_id",
                        "reviewed_category",
                        "review_note",
                        "reviewed_by",
                        "reviewed_at",
                        "evidence_status",
                        "supporting_document_refs",
                    ],
                )
                writer.writeheader()
                writer.writerow({
                    "transaction_id": candidate["transaction_id"],
                    "reviewed_category": "income_business_revenue",
                    "review_note": "Matched to sales receipt",
                    "reviewed_by": "Accountant",
                    "reviewed_at": "2026-05-26T10:00:00",
                    "evidence_status": "supported",
                    "supporting_document_refs": "receipt-001.pdf",
                })

            try:
                os.chdir(temp_dir)
                parsed = _parse_quietly(
                    parse_statement,
                    OPAY_EXCEL,
                    review_corrections_path=corrections_path,
                )
            finally:
                os.chdir(current_cwd)

        reviewed = next(
            transaction
            for transaction in parsed["transactions"]
            if transaction["transaction_id"] == candidate["transaction_id"]
        )

        self.assertEqual(reviewed["accounting_category"], "income_business_revenue")
        self.assertEqual(reviewed["review_status"], "reviewed")
        self.assertEqual(reviewed["reviewed_by"], "Accountant")
        self.assertEqual(reviewed["evidence_status"], "supported")
        self.assertTrue(reviewed["in_pnl"])
        self.assertTrue(reviewed["enters_operating_cash_flow"])
        self.assertIn("receipt-001.pdf", reviewed["supporting_document_refs"])

    def test_own_name_transfers_are_internal_not_operating(self):
        categories = Counter(
            transaction["accounting_category"]
            for transaction in self.access["transactions"]
        )

        self.assertGreater(categories["excluded_self_transfer"], 0)
        self.assertTrue(
            all(
                not transaction["in_pnl"]
                for transaction in self.access["transactions"]
                if transaction["accounting_category"] == "excluded_self_transfer"
            )
        )

    def test_materiality_threshold_and_strict_mode_are_configurable(self):
        from classifier import classify_transaction

        base = {
            "transaction_type": "transfer_in",
            "is_self_transfer": False,
            "is_reversal": False,
            "credit": 50000.0,
            "debit": 0.0,
            "flags": [],
        }

        high_threshold = classify_transaction({
            **base,
            "materiality_threshold": 100000.0,
            "strict_transfer_review": True,
        })
        non_strict = classify_transaction({
            **base,
            "materiality_threshold": 100000.0,
            "strict_transfer_review": False,
        })

        self.assertEqual(high_threshold["review_reason"], "generic_transfer_in_without_business_evidence")
        self.assertEqual(high_threshold["accounting_category"], "review_transfer_in")
        self.assertEqual(non_strict["accounting_category"], "income_transfer_in")
        self.assertFalse(non_strict["requires_user_review"])
        self.assertNotIn("materiality_threshold", non_strict)

    def test_accounting_profile_registry_marks_known_vendor(self):
        from classifier import classify_transaction
        from parser import _apply_accounting_registry, _build_accounting_policy

        policy = _build_accounting_policy(
            {"account_name": "Owner", "account_number": "123"},
            {},
            {
                "profile_version": "test",
                "strict_transfer_review": True,
                "materiality_threshold": 20000,
                "counterparty_registry": {"known_vendors": ["KNOWN SUPPLIER"]},
            },
        )
        transaction = _apply_accounting_registry(
            {
                "transaction_type": "transfer_out",
                "counterparty_name": "Known Supplier",
                "is_self_transfer": False,
                "is_reversal": False,
                "credit": 0.0,
                "debit": 150000.0,
                "flags": [],
            },
            policy,
        )
        classified = classify_transaction(transaction)

        self.assertIn("registry_known_vendor", transaction["flags"])
        self.assertEqual(classified["accounting_category"], "expense_transfer_out")
        self.assertEqual(classified["classification_source"], "registry:known_vendor")
        self.assertFalse(classified["requires_user_review"])

    def test_profile_and_review_corrections_validation_rejects_bad_inputs(self):
        from parser import _load_accounting_profile, _load_review_corrections

        with tempfile.TemporaryDirectory() as temp_dir:
            profile_path = Path(temp_dir) / "bad_profile.json"
            profile_path.write_text(
                json.dumps({"materiality_threshold": -1}),
                encoding="utf-8",
            )
            corrections_path = Path(temp_dir) / "bad_corrections.csv"
            corrections_path.write_text(
                "transaction_id,reviewed_category,evidence_status\n"
                "txn-1,not_a_category,supported\n",
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                _load_accounting_profile(profile_path)
            with self.assertRaises(ValueError):
                _load_review_corrections(corrections_path)

    def test_oversized_profile_is_rejected(self):
        from parser import MAX_PROFILE_FILE_SIZE_BYTES, _load_accounting_profile

        with tempfile.TemporaryDirectory() as temp_dir:
            profile_path = Path(temp_dir) / "large_profile.json"
            profile_path.write_text(" " * (MAX_PROFILE_FILE_SIZE_BYTES + 1), encoding="utf-8")

            with self.assertRaises(ValueError):
                _load_accounting_profile(profile_path)

    def test_bank_charge_subcategories_are_split_for_tax_review(self):
        categories = Counter(
            transaction["accounting_category"]
            for transaction in self.access["transactions"]
        )

        self.assertGreater(categories["expense_bank_fees"], 0)
        self.assertGreater(categories["expense_tax_emtl"], 0)
        self.assertGreater(categories["expense_tax_wht"], 0)
        self.assertGreater(categories["expense_card_fees"], 0)
        self.assertGreater(categories["expense_sms_fees"], 0)

    def test_financing_and_investing_sections_are_present(self):
        financing = self.palmpay["cash_flow_statement"]["financing"]
        investing = self.palmpay["cash_flow_statement"]["investing"]

        self.assertGreater(financing["loans_received"], 0.0)
        self.assertGreater(financing["loans_repaid"], 0.0)
        self.assertGreater(investing["savings_deposited"], 0.0)
        self.assertGreater(investing["savings_withdrawn"], 0.0)

    def test_accountant_facing_aliases_and_review_sections_are_present(self):
        cash_flow = self.opay["cash_flow_statement"]
        dashboard = self.opay["dashboard_summary"]

        self.assertEqual(
            cash_flow["operating"]["operating_receipts"],
            cash_flow["operating"]["total_income"],
        )
        self.assertEqual(
            cash_flow["operating"]["operating_payments"],
            cash_flow["operating"]["total_expenses"],
        )
        self.assertIn("cash_use_review", cash_flow)
        self.assertIn("tax_charge_breakdown", cash_flow)
        self.assertIn("operating_receipts", dashboard["headline"])
        self.assertIn("operating_payments", dashboard["headline"])
        self.assertNotIn("P&L", json.dumps(cash_flow))

    def test_palmpay_alias_types_are_classified(self):
        categories = Counter(
            transaction["accounting_category"]
            for transaction in self.palmpay["transactions"]
        )

        self.assertEqual(categories["income_interest"], 44)
        self.assertEqual(categories["income_loan_received"], 4)
        self.assertEqual(categories["expense_loan_repayment"], 3)
        self.assertEqual(
            categories["income_savings_withdrawal"] + categories["expense_savings_deposit"],
            7,
        )
        self.assertEqual(categories["expense_shopping"], 1)
        self.assertEqual(categories["unresolved_needs_review"], 0)

    def test_reconciler_detected_reversals_reach_classifier(self):
        reversals = [
            transaction
            for transaction in self.opay["transactions"]
            if transaction["accounting_category"] == "income_reversal"
        ]

        self.assertGreater(len(reversals), 0)
        self.assertTrue(all(transaction["is_reversal"] for transaction in reversals))
        self.assertEqual(
            len(reversals),
            self.opay["cash_flow_statement"]["excluded"]["reversal_count"],
        )

    def test_known_good_pdfs_do_not_emit_giant_date_warnings(self):
        from parser import parse_statement

        logging.disable(logging.NOTSET)
        root_logger = logging.getLogger()
        pdf_logger = logging.getLogger("pdf_extractor")
        original_root_level = root_logger.level
        original_pdf_level = pdf_logger.level
        original_propagate = pdf_logger.propagate
        try:
            log_stream = io.StringIO()
            handler = logging.StreamHandler(log_stream)
            root_logger.setLevel(logging.CRITICAL)
            pdf_logger.setLevel(logging.WARNING)
            pdf_logger.propagate = False
            pdf_logger.addHandler(handler)
            try:
                _parse_quietly(parse_statement, ACCESS_PDF)
                _parse_quietly(parse_statement, PALMPAY_PDF)
            finally:
                pdf_logger.removeHandler(handler)
                pdf_logger.propagate = original_propagate
                pdf_logger.setLevel(original_pdf_level)
                root_logger.setLevel(original_root_level)
        finally:
            logging.disable(logging.CRITICAL)

        self.assertNotIn("Could not parse date value", log_stream.getvalue())

    def test_platform_detection_only_reads_initial_pdf_pages(self):
        import platform_detector

        calls = []

        class FakePage:
            def __init__(self, index):
                self.index = index

            def extract_text(self):
                calls.append(self.index)
                return "Access Bank PLC statement" if self.index == 0 else ""

            def extract_tables(self):
                return []

        class FakePdf:
            is_encrypted = False
            pages = [FakePage(index) for index in range(5)]

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

        with mock.patch.object(platform_detector.pdfplumber, "open", return_value=FakePdf()):
            self.assertEqual(platform_detector.detect_platform("fake.pdf", "pdf_text"), "access")

        self.assertEqual(calls, [0, 1])

    def test_missing_file_raises_file_not_found(self):
        from parser import parse_statement

        with self.assertRaises(FileNotFoundError):
            _parse_quietly(parse_statement, TEST_STATEMENTS / "missing.xlsx")

    def test_unsupported_file_type_raises_value_error(self):
        from parser import parse_statement

        with self.assertRaises(ValueError):
            _parse_quietly(parse_statement, PROJECT_ROOT / "requirements.txt")

    def test_readable_file_without_statement_evidence_is_rejected(self):
        import parser

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(b"fake workbook bytes")
            tmp_path = Path(tmp.name)

        try:
            with (
                mock.patch.object(parser, "detect_file_type", return_value="excel"),
                mock.patch.object(parser, "detect_platform", return_value="unknown"),
                mock.patch.object(
                    parser,
                    "extract_from_excel",
                    return_value={"metadata": {"platform": "unknown"}, "transactions": []},
                ),
            ):
                with self.assertRaises(parser.StatementValidationError) as exc_info:
                    _parse_quietly(parser.parse_statement, tmp_path)

            self.assertEqual(exc_info.exception.code, "NOT_BANK_STATEMENT")
            self.assertIn("does not look like a bank statement", str(exc_info.exception))
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_privacy_gitignore_excludes_generated_outputs(self):
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")

        self.assertIn("output/", gitignore)
        self.assertIn(".venv/", gitignore)
        self.assertIn("__pycache__/", gitignore)
        self.assertIn(".pip-audit-cache/", gitignore)

    def test_requirements_are_pinned_and_unused_direct_dependencies_removed(self):
        requirements = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")

        for line in requirements.splitlines():
            if line.strip() and not line.strip().startswith("#"):
                self.assertIn("==", line)
        self.assertNotIn("pandas", requirements.lower())
        self.assertNotIn("fuzzywuzzy", requirements.lower())

    def test_access_narration_patterns(self):
        from narration_parser import parse_narration

        cases = [
            ("NIP/EMEDIONG STEPHEN PETER/902***3225/EMEDIONG STEPHEN PETER- C03", "debit", "transfer_out"),
            ("Reversal of-NIP/EMEDIONG STEPHEN PETER/902***3225/EMEDIONG STEPHEN PETER- C03", "credit", "transfer_reversal"),
            ("airtel/DebitSessionCharge/Consentfor2349024403225", "debit", "bank_charge"),
            ("airtel/DebitSessionCharge/MainmenuOthersAirtimefor2 349024403225", "debit", "airtime"),
            ("FGN ELECTRONIC MONEY TRANSFER LEVY", "debit", "bank_charge"),
            ("SMS Alert Fee-29/12-28/01/2025 + VAT", "debit", "bank_charge"),
            ("1ST QUARTER 2025 CARD MAINT FEE-VISA/VAT", "debit", "bank_charge"),
            ("WHT ON CREDIT INTEREST", "debit", "bank_charge"),
            ("CREDIT INTEREST CAPITALIZATION", "credit", "interest"),
        ]

        for description, direction, expected_type in cases:
            with self.subTest(description=description):
                self.assertEqual(
                    parse_narration(description, direction, "access")["transaction_type"],
                    expected_type,
                )

    def test_palmpay_narration_patterns(self):
        from narration_parser import parse_narration

        cases = [
            ("Received from EMEDIONG STEPHEN PETER", "credit", "transfer_in"),
            ("Send to PRECIOUS SOLOMON PATRICK", "debit", "transfer_out"),
            ("Electronic Money Transfer Levy", "debit", "bank_charge"),
            ("CashBox Interest", "credit", "interest"),
            ("Trial Cash Interest", "credit", "interest"),
            ("CashBox Auto Save", "debit", "savings_transfer"),
            ("CashBox Withdraw", "credit", "savings_transfer"),
            ("Disbursement-Cash loan", "credit", "loan_disbursement"),
            ("Repayment-Cash loan", "debit", "loan_repayment"),
            ("PalmPay Virtual Card", "debit", "card_transaction"),
        ]

        for description, direction, expected_type in cases:
            with self.subTest(description=description):
                self.assertEqual(
                    parse_narration(description, direction, "palmpay")["transaction_type"],
                    expected_type,
                )

    def assert_transactions_follow_schema(self, transactions):
        from schema import TRANSACTION_FIELDS

        expected_fields = set(TRANSACTION_FIELDS)

        for transaction in transactions:
            self.assertEqual(set(transaction), expected_fields)
            self.assertIn("description_raw", transaction)
            self.assertNotIn("description", transaction)
            self.assertIsInstance(transaction["description_raw"], str)
            self.assertIsInstance(transaction["debit"], float)
            self.assertIsInstance(transaction["credit"], float)
            self.assertGreaterEqual(transaction["debit"], 0.0)
            self.assertGreaterEqual(transaction["credit"], 0.0)
            self.assertIsInstance(transaction["flags"], list)
            self.assertIsInstance(transaction["requires_user_review"], bool)
            self.assertIsInstance(transaction["in_pnl"], bool)
            self.assertIsInstance(transaction["enters_operating_cash_flow"], bool)
            self.assertIsInstance(transaction["accounting_category"], str)
            self.assertIn(transaction["review_status"], {"not_required", "pending", "reviewed"})
            self.assertIn(transaction["evidence_status"], {"missing", "reviewed", "supported", "unsupported", "partial"})
            self.assertIsInstance(transaction["supporting_document_refs"], list)
            self.assertIsInstance(transaction["audit_trail"], list)
            self.assertIsInstance(transaction["reconciliation_adjustment"], bool)


def _parse_quietly(parse_statement, filepath, save_output=False, generate_pdf=False, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return parse_statement(
            str(filepath),
            save_output=save_output,
            generate_pdf=generate_pdf,
            **kwargs,
        )


def _output_snapshot():
    if not OUTPUT_DIR.exists():
        return set()

    return {
        (path.name, path.stat().st_size, path.stat().st_mtime_ns)
        for path in OUTPUT_DIR.glob("*")
    }


if __name__ == "__main__":
    unittest.main()
