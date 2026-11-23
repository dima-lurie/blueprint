from blueprint.cli.reply import ErrorCode


def test_the_error_codes_are_the_fixed_list():
    assert [c.value for c in ErrorCode] == [
        "invalid_input",
        "unknown_command",
        "not_allowed_now",
        "not_found",
        "conflict",
        "environment",
        "internal",
    ]
