import re

from pydantic import BaseModel, Field, field_validator

from app.core.security import password_policy_errors

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class _EmailMixin(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL.match(v) or len(v) > 255:
            raise ValueError("invalid email address")
        return v


class RegisterIn(_EmailMixin):
    password: str
    full_name: str = Field(min_length=1, max_length=200)
    organisation: str = Field(min_length=2, max_length=200)
    workspaces: list[str] = Field(default_factory=list)

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        errs = password_policy_errors(v)
        if errs:
            raise ValueError("password needs " + " and ".join(errs))
        return v


class LoginIn(_EmailMixin):
    password: str
    tenant_id: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotIn(_EmailMixin):
    pass


class ResetIn(BaseModel):
    token: str
    password: str

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        errs = password_policy_errors(v)
        if errs:
            raise ValueError("password needs " + " and ".join(errs))
        return v


class AcceptInviteIn(BaseModel):
    token: str
    password: str
    full_name: str = Field(min_length=1, max_length=200)

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        errs = password_policy_errors(v)
        if errs:
            raise ValueError("password needs " + " and ".join(errs))
        return v


class InviteIn(_EmailMixin):
    role: str = "operator"
    workspaces: list[str] = Field(default_factory=list)
