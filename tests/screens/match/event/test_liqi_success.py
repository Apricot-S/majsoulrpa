from dataclasses import replace

import pytest
from pydantic import JsonValue

from majsoulrpa.screens.errors import MessageDecodeError
from majsoulrpa.screens.match import LiqiSuccess, validate_seat


def test_decode_preserves_negative_score_and_failed_flag() -> None:
    result = LiqiSuccess.from_dict(
        {"seat": 2, "score": -1000, "liqibang": 0, "failed": True}
    )

    assert result == LiqiSuccess(
        seat=validate_seat(2), score=-1000, liqibang=0, failed=True
    )


def test_negative_deposit_is_rejected_on_both_construction_paths() -> None:
    result = LiqiSuccess(
        seat=validate_seat(0), score=24000, liqibang=1, failed=False
    )

    with pytest.raises(ValueError, match="liqibang must be nonnegative"):
        replace(result, liqibang=-1)
    with pytest.raises(ValueError, match="liqibang must be nonnegative"):
        LiqiSuccess.from_dict(
            {"seat": 0, "score": 24000, "liqibang": -1, "failed": False}
        )


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("seat", 4, ValueError),
        ("liqibang", True, MessageDecodeError),
    ],
)
def test_decode_rejects_invalid_fields(
    field: str, value: JsonValue, error: type[ValueError]
) -> None:
    data: dict[str, JsonValue] = {
        "seat": 0,
        "score": 24000,
        "liqibang": 1,
        "failed": False,
    }
    data[field] = value

    with pytest.raises(error, match=rf"(?i){field}"):
        LiqiSuccess.from_dict(data)
