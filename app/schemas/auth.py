from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints


PhoneNumber = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{6,15}$")]


class LoginRequest(BaseModel):
    phone_number: PhoneNumber
    password: SecretStr = Field(min_length=1, max_length=128)


class UserProfile(BaseModel):
    """可返回给客户端或作为 Agent 上下文的用户资料。"""
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    phone_number: PhoneNumber
    name: str = Field(min_length=1, max_length=64)
    line_id: str | None = Field(default=None, min_length=1, max_length=64)


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserProfile
