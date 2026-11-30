from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ResumeResponse(BaseModel):
    id: UUID
    file_name: str
    file_size: int
    created_at: datetime
    updated_at: datetime


class ResumeDownloadResponse(BaseModel):
    url: str
    expires_in: int
