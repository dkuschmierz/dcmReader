import numpy as np
import pytest

from dcmReader.comparison import equal
from dcmReader.document import DcmDocument
from dcmReader.exceptions import DcmValidationError
from dcmReader.models.arrays import _as_matrix, _as_vector
from dcmReader.models.block import DcmParameterBlock
from dcmReader.validation import validate


@pytest.mark.parametrize(
    "left, right, expected",
    [
        (np.array([None]), np.array([1.0]), False),
        (np.array([None]), [None], True),
        (np.array([1, 2]), [1, 2], True),
        (np.array([1, 2]), [1, 2.05], True),
        (np.array([1, 2]), [[1, 2]], False),
        (np.array(1), 1, True),
        (np.array([1]), 1, False),
        (np.array([2**53, 1], dtype=object), [2**53 + 1, 1.0], False),
        (np.array(["1", "x"]), [1, "x"], False),
    ],
)
def test_equal_in_both_orders(left, right, expected):
    assert equal(left, right, atol=0.1) == expected
    assert equal(right, left, atol=0.1) == expected


@pytest.mark.parametrize("number", [float("nan"), np.float32("inf"), -np.inf])
def test_nonfinite_object_values(number):
    values = _as_vector(["text", number, 2**60, number])
    doc = DcmDocument([DcmParameterBlock("B", values=values)])
    assert [issue.message for issue in validate(doc)] == ["B: Non-finite number"]
    with pytest.raises(DcmValidationError, match="Non-finite number"):
        validate(doc, raise_on_error=True)


def test_finite_object_values():
    values = _as_vector(["nan", "inf", 2**60, 1.5])
    assert not validate(DcmDocument([DcmParameterBlock("B", values=values)]))


def test_nonfinite_ragged_rows():
    values = _as_matrix([[1], [2**60, np.inf]])
    issues = validate(DcmDocument([DcmParameterBlock("B", values=values)]))
    assert {issue.message for issue in issues} == {"B: Unequal matrix rows", "B: Non-finite number"}
