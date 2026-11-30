from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.modules.integrations.providers import ProfileProvider

IntegrationUsername = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=40,
        pattern=r"^[A-Za-z0-9_-]+$",
    ),
]


class ProfileIntegrationUpdate(BaseModel):
    username: IntegrationUsername


class ProfileIntegrationResponse(BaseModel):
    provider: ProfileProvider
    username: str
    profile_url: str
    public_repositories: int | None
    followers: int | None
    ranking: int | None
    solved_count: int | None
    synced_at: datetime
