from bson import ObjectId
from bson.errors import InvalidId

from app.core.exceptions import BadRequestException


def parse_object_id(
    value: str,
    field_name: str = "ID"
) -> ObjectId:

    if not isinstance(value, str):
        raise BadRequestException(f"Invalid {field_name}")

    try:
        return ObjectId(value)

    except InvalidId as exc:
        raise BadRequestException(
            f"Invalid {field_name}"
        ) from exc