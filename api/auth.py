from typing import Any, Awaitable, Callable

from fastapi import Depends, Request
from fastapi.openapi.models import HTTPBearer, SecuritySchemeType
from fastapi.security.base import SecurityBase
from pydantic import ValidationError

from .exceptions.auth import EmailNotVerifiedError, InvalidTokenError, PermissionDeniedError, UserNotFoundError
from .schemas.user import User, UserAccessToken
from .services.auth import exists_user, ordinary_authority
from .settings import settings
from .utils.jwt import decode_jwt

# the audience internal tokens have to be issued for to be accepted by this service
INTERNAL_AUDIENCE = "events"


def get_token(request: Request) -> str:
    authorization: str = request.headers.get("Authorization", "")
    return authorization.removeprefix("Bearer ")


class HTTPAuth(SecurityBase):
    def __init__(self) -> None:
        self.model = HTTPBearer(type=SecuritySchemeType.http, scheme="bearer")
        self.scheme_name = self.__class__.__name__

    async def __call__(self, request: Request) -> Any:
        raise NotImplementedError


class JWTAuth(HTTPAuth):
    def __init__(self, *, audience: list[str] | None = None, force_valid: bool = True, secret: str | None = None):
        super().__init__()
        self.audience: list[str] | None = audience
        self.force_valid: bool = force_valid
        self.secret: str | None = secret

    async def __call__(self, request: Request) -> dict[Any, Any] | None:
        data = decode_jwt(get_token(request), audience=self.audience, secret=self.secret)
        if data is None and self.force_valid:
            raise InvalidTokenError
        return data


class InternalAuth(JWTAuth):
    """
    Authentication for the internal endpoints of this service.

    Internal tokens are signed with the secret that belongs to the audience they are issued for, so that the key of one
    service cannot be used to talk to another one.
    """

    def __init__(self, audience: str):
        super().__init__(audience=[audience], force_valid=True, secret=settings.internal_jwt_secret(audience))


jwt_auth = Depends(JWTAuth(force_valid=False))
internal_auth = Depends(InternalAuth(INTERNAL_AUDIENCE))


@Depends
async def public_auth(request: Request, data: dict[Any, Any] = jwt_auth) -> User | None:
    try:
        token: UserAccessToken = UserAccessToken.model_validate(data)
    except (InvalidTokenError, ValidationError):
        return None

    try:
        revoked = await token.is_revoked()
    except Exception as exc:
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail="Current ordinary authority could not be checked") from exc
    if revoked:
        return None

    return await ordinary_authority(get_token(request), token.uid)


@Depends
async def user_auth(user: User | None = public_auth) -> User:
    if user is None:
        raise InvalidTokenError
    return user


@Depends
async def admin_auth(user: User = user_auth) -> User:
    if not user.admin:
        raise PermissionDeniedError
    return user


@Depends
async def is_admin(user: User | None = public_auth) -> bool:
    return user is not None and user.admin


async def _require_verified_email(user: User = user_auth) -> None:
    if not user.email_verified and not user.admin:
        raise EmailNotVerifiedError


require_verified_email = Depends(_require_verified_email)


def _get_user_dependency(check_existence: bool = False) -> Callable[[str, User | None], Awaitable[str]]:
    async def default_dependency(user_id: str, user: User | None = public_auth) -> str:
        if user_id.lower() in ["me", "self"] and user:
            user_id = user.id
        if check_existence and not await exists_user(user_id):
            raise UserNotFoundError

        return user_id

    return default_dependency


def _get_user_privileged_dependency(check_existence: bool = False) -> Callable[[str, User], Awaitable[str]]:
    async def self_or_admin_dependency(user_id: str, user: User = user_auth) -> str:
        if user_id.lower() in ["me", "self"]:
            user_id = user.id
        if user.id != user_id and not user.admin:
            raise PermissionDeniedError

        return await _get_user_dependency(check_existence)(user_id, None)

    return self_or_admin_dependency


def get_user(*, check_existence: bool = False, require_self_or_admin: bool = False) -> Any:
    return Depends(
        _get_user_privileged_dependency(check_existence)
        if require_self_or_admin
        else _get_user_dependency(check_existence)
    )
