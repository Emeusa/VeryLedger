from app.tasks.parse_tasks import _safe_parse_failure


class ParserValidationError(ValueError):
    code = "NOT_BANK_STATEMENT"
    message = (
        "This file does not look like a bank statement. Upload a PDF or Excel "
        "statement from a supported bank or wallet."
    )


def test_non_statement_parser_error_is_safe_and_non_retryable():
    code, message, should_retry = _safe_parse_failure(ParserValidationError())

    assert code == "NOT_BANK_STATEMENT"
    assert "does not look like a bank statement" in message
    assert should_retry is False


def test_unexpected_parser_error_uses_generic_message():
    code, message, should_retry = _safe_parse_failure(RuntimeError("raw parser internals"))

    assert code == "PROCESSING_FAILED"
    assert message == "Processing failed. Please try again or contact support."
    assert should_retry is False
