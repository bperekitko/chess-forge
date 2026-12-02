from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
    field_validator,
)

ResourceType = Literal["platform", "book", "course", "material", "position", "tool", "video"]
AccessModel = Literal["free", "partial", "paid"]
Availability = Literal["unknown", "available", "unavailable"]
AccessStatus = Literal["unknown", "has_access", "owned", "no_access"]
Origin = Literal["built_in", "user_defined"]
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^,]+$")
]
http_url = TypeAdapter(HttpUrl)


class ResourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    resource_type: ResourceType
    category: str | None = Field(default=None, max_length=80)
    competency_labels: list[Label] = Field(default_factory=list, max_length=20)
    recommended_level: str | None = Field(default=None, max_length=80)
    difficulty: str | None = Field(default=None, max_length=80)
    url: str | None = Field(default=None, max_length=2048)
    reference: str | None = Field(default=None, max_length=500)
    access_model: AccessModel | None = None
    availability: Availability = "unknown"
    access_status: AccessStatus = "unknown"

    @field_validator(
        "description", "category", "recommended_level", "difficulty", "reference", mode="after"
    )
    @classmethod
    def empty_as_none(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("url")
    @classmethod
    def safe_url(cls, value: str | None) -> str | None:
        if not value:
            return None
        if not value.lower().startswith(("http://", "https://")) or any(
            char.isspace() or ord(char) < 32 or ord(char) == 127 or char == "\\" for char in value
        ):
            raise ValueError("Enter an absolute HTTP or HTTPS URL without embedded credentials.")
        parsed = http_url.validate_python(value)
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Enter an absolute HTTP or HTTPS URL without embedded credentials.")
        normalized = str(parsed)
        if len(normalized) > 2048:
            raise ValueError("The normalized URL must be at most 2048 characters.")
        return normalized


class Resource(ResourceInput):
    id: UUID
    origin: Origin
    archived: bool

    @property
    def effective_availability(self) -> Availability:
        return "unavailable" if self.access_status == "no_access" else self.availability


class ResourceFilters(BaseModel):
    q: str = Field(default="", max_length=120)
    category: str | None = Field(default=None, max_length=80)
    resource_type: ResourceType | None = None
    availability: Availability | None = None
    access_model: AccessModel | None = None
    archived: bool = False

    def includes(self, resource: Resource) -> bool:
        return (
            self.q.strip().casefold() in resource.name.casefold()
            and (
                self.category is None
                or self.category.strip().casefold() == (resource.category or "").casefold()
            )
            and (self.resource_type is None or self.resource_type == resource.resource_type)
            and (self.availability is None or self.availability == resource.effective_availability)
            and (self.access_model is None or self.access_model == resource.access_model)
        )
