"""Shared validation defaults for the service's wire contracts."""

from datetime import datetime
from typing import Annotated, Any

from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, PlainSerializer, WithJsonSchema


class BaseModel(PydanticBaseModel):
    """Every wire model rejects unknown fields and accepts numbers for strings, as under Pydantic 1."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)


# Keep the service's existing ISO 8601 representation, including +00:00 for UTC.
Timestamp = Annotated[
    datetime,
    PlainSerializer(datetime.isoformat, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]

# Free-form export payloads can carry raw datetime values from database columns; encode them with isoformat().
JsonObject = Annotated[dict[str, Any], PlainSerializer(jsonable_encoder, return_type=dict[str, Any], when_used="json")]
