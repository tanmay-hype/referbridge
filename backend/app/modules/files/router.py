from __future__ import annotations

import hashlib
import logging
from typing import Annotated, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.modules.auth.dependencies import (
    AuthenticatedSession,
    require_authenticated,
    require_csrf,
)
from app.modules.files.limits import DOWNLOAD_URL_TTL_SECONDS, MAX_RESUME_BYTES
from app.modules.files.models import CandidateResume
from app.modules.files.sanitizer import InvalidResume, sanitize_resume
from app.modules.files.scanner import MalwareScanner, ScannerUnavailable
from app.modules.files.schemas import ResumeDownloadResponse, ResumeResponse
from app.modules.files.storage import (
    PrivateFileStorage,
    StorageUnavailable,
)
from app.modules.onboarding.models import CandidateProfile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/files", tags=["files"])
upload_rate_limit = Depends(rate_limit("resume-upload", limit=5, window_seconds=3600))


def resume_response(resume: CandidateResume) -> ResumeResponse:
    return ResumeResponse(
        id=resume.id,
        file_name="resume.pdf",
        file_size=resume.file_size,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )


def file_storage(request: Request) -> PrivateFileStorage:
    return cast(PrivateFileStorage, request.app.state.file_storage)


def malware_scanner(request: Request) -> MalwareScanner:
    return cast(MalwareScanner, request.app.state.malware_scanner)


async def read_upload(file: UploadFile) -> bytes:
    try:
        if file.content_type != "application/pdf":
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only PDF resumes are supported",
            )
        if not (file.filename or "").lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only PDF resumes are supported",
            )

        payload = bytearray()
        while chunk := await file.read(64 * 1024):
            payload.extend(chunk)
            if len(payload) > MAX_RESUME_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Resume exceeds the 10 MiB upload limit",
                )
        return bytes(payload)
    finally:
        await file.close()


@router.get("/resume", response_model=ResumeResponse)
async def get_resume(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ResumeResponse:
    profile = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete candidate onboarding before viewing your resume",
        )
    resume = await session.scalar(
        select(CandidateResume).where(
            CandidateResume.candidate_profile_id == profile.id
        )
    )
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found"
        )
    return resume_response(resume)


@router.post(
    "/resume",
    response_model=ResumeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[upload_rate_limit],
)
async def upload_resume(
    request: Request,
    file: Annotated[UploadFile, File()],
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ResumeResponse:
    candidate_profile_id = await session.scalar(
        select(CandidateProfile.id).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    if candidate_profile_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete candidate onboarding before uploading a resume",
        )
    payload = await read_upload(file)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Resume file is empty"
        )

    scanner = malware_scanner(request)
    try:
        clean = await scanner.scan(payload)
    except ScannerUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Malware scanning is temporarily unavailable",
        ) from exc
    if not clean:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Resume did not pass the malware scan",
        )

    try:
        sanitized = sanitize_resume(payload)
    except InvalidResume as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    try:
        sanitized_is_clean = await scanner.scan(sanitized)
    except ScannerUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Malware scanning is temporarily unavailable",
        ) from exc
    if not sanitized_is_clean:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Sanitized resume did not pass the malware scan",
        )

    profile = await session.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == candidate_profile_id)
        .with_for_update()
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete candidate onboarding before uploading a resume",
        )
    resume = await session.scalar(
        select(CandidateResume)
        .where(CandidateResume.candidate_profile_id == profile.id)
        .with_for_update()
    )
    storage = file_storage(request)
    storage_key = f"resumes/{uuid4().hex}.pdf"
    try:
        await storage.put(storage_key, sanitized)
    except StorageUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private file storage is temporarily unavailable",
        ) from exc

    previous_storage_key = resume.storage_key if resume is not None else None
    if resume is None:
        resume = CandidateResume(
            candidate_profile_id=profile.id,
            storage_key=storage_key,
            file_size=len(sanitized),
            sha256=hashlib.sha256(sanitized).hexdigest(),
        )
        session.add(resume)
    else:
        resume.storage_key = storage_key
        resume.file_size = len(sanitized)
        resume.sha256 = hashlib.sha256(sanitized).hexdigest()

    try:
        await session.commit()
        await session.refresh(resume)
    except SQLAlchemyError:
        await session.rollback()
        try:
            await storage.delete(storage_key)
        except StorageUnavailable:
            logger.exception(
                "Could not remove an uncommitted resume object",
                extra={"candidate_profile_id": str(profile.id)},
            )
        raise

    if previous_storage_key is not None:
        try:
            await storage.delete(previous_storage_key)
        except StorageUnavailable as exc:
            logger.exception(
                "Could not remove a replaced resume object",
                extra={"resume_id": str(resume.id)},
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Resume was saved, but previous file cleanup is pending",
            ) from exc
    return resume_response(resume)


@router.get("/resume/download-url", response_model=ResumeDownloadResponse)
async def get_resume_download_url(
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ResumeDownloadResponse:
    resume = await session.scalar(
        select(CandidateResume)
        .join(
            CandidateProfile,
            CandidateResume.candidate_profile_id == CandidateProfile.id,
        )
        .where(CandidateProfile.user_id == authenticated.user.id)
    )
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found"
        )
    try:
        url = await file_storage(request).presign_download(resume.storage_key)
    except StorageUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private file storage is temporarily unavailable",
        ) from exc
    return ResumeDownloadResponse(url=url, expires_in=DOWNLOAD_URL_TTL_SECONDS)


@router.delete("/resume", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    resume = await session.scalar(
        select(CandidateResume)
        .join(
            CandidateProfile,
            CandidateResume.candidate_profile_id == CandidateProfile.id,
        )
        .where(CandidateProfile.user_id == authenticated.user.id)
        .with_for_update()
    )
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found"
        )
    storage_key = resume.storage_key
    await session.delete(resume)
    await session.commit()
    try:
        await file_storage(request).delete(storage_key)
    except StorageUnavailable as exc:
        logger.exception(
            "Could not remove a deleted resume object",
            extra={"resume_id": str(resume.id)},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Resume was removed, but private file cleanup is pending",
        ) from exc
