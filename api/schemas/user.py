from pydantic import ConfigDict, Field

from api.redis import auth_redis
from api.schemas import BaseModel


class User(BaseModel):
    id: str
    email_verified: bool
    admin: bool


class UserAccessTokenData(BaseModel):
    email_verified: bool
    admin: bool

    model_config = ConfigDict(extra="ignore")


class UserAccessToken(BaseModel):
    uid: str
    rt: str
    data: UserAccessTokenData

    model_config = ConfigDict(extra="ignore")

    def to_user(self) -> User:
        return User(id=self.uid, **self.data.model_dump())

    async def is_revoked(self) -> bool:
        return bool(await auth_redis.exists(f"access_token_invalidated:{self.rt}"))


class UserInfo(BaseModel):
    """Event response identity; events do not publish account names."""

    id: str = Field(description="Unique identifier for the user")
    avatar_url: str | None = Field(default=None, description="URL of the user's avatar")

    model_config = ConfigDict(extra="ignore")

    def __str__(self) -> str:
        return "User"


class UserDetails(BaseModel):
    """Internal details for existing contracts and support, never an event DTO."""

    id: str
    display_name: str
    avatar_url: str | None = None

    model_config = ConfigDict(extra="ignore")

    def __str__(self) -> str:
        return self.display_name
