import pytest
from bson import ObjectId

from app.utils.object_id import parse_object_id
from app.core.exceptions import BadRequestException


def test_valid_object_id():
    value = "507f1f77bcf86cd799439011"

    result = parse_object_id(value, "Lead ID")

    assert isinstance(result, ObjectId)
    assert str(result) == value


@pytest.mark.parametrize(
    "invalid_id",
    [
        "abc123",
        "",
        "invalid-object-id",
        "z" * 24,
        None,
        12345,
        [],
        {},
    ],
)
def test_invalid_object_id(invalid_id):
    with pytest.raises(BadRequestException) as exc:
        parse_object_id(invalid_id, "Lead ID")

    assert exc.value.status_code == 400
    assert exc.value.message == "Invalid Lead ID"