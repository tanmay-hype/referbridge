from __future__ import annotations

import math
from typing import cast

import pymupdf

from app.modules.files.limits import (
    MAX_RENDERED_PIXELS,
    MAX_RESUME_PAGES,
    MAX_SANITIZED_RESUME_BYTES,
    MAX_SOURCE_IMAGE_PIXELS,
)

RENDER_DPI = 96
MAX_PAGE_DIMENSION_POINTS = 1440


class InvalidResume(Exception):
    pass


def sanitize_resume(payload: bytes) -> bytes:
    if not payload.startswith(b"%PDF-"):
        raise InvalidResume("Upload a valid PDF resume")

    try:
        source = pymupdf.open(  # type: ignore[no-untyped-call]
            stream=payload, filetype="pdf"
        )
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, ValueError) as exc:
        raise InvalidResume("Upload a valid PDF resume") from exc

    output = pymupdf.open()  # type: ignore[no-untyped-call]
    try:
        if source.needs_pass or source.page_count < 1:
            raise InvalidResume("Encrypted or empty PDFs are not supported")
        if source.page_count > MAX_RESUME_PAGES:
            raise InvalidResume(
                f"PDF resumes may contain at most {MAX_RESUME_PAGES} pages"
            )

        total_pixels = 0
        total_source_image_pixels = 0
        for page_number in range(source.page_count):
            page = source.load_page(page_number)  # type: ignore[no-untyped-call]
            rect = page.rect
            if (
                rect.width <= 0
                or rect.height <= 0
                or rect.width > MAX_PAGE_DIMENSION_POINTS
                or rect.height > MAX_PAGE_DIMENSION_POINTS
            ):
                raise InvalidResume("PDF page dimensions are not supported")
            page_pixels = math.ceil(rect.width * RENDER_DPI / 72) * math.ceil(
                rect.height * RENDER_DPI / 72
            )
            total_pixels += page_pixels
            if total_pixels > MAX_RENDERED_PIXELS:
                raise InvalidResume("PDF exceeds the safe rendering limit")

            for image in page.get_image_info():
                total_source_image_pixels += image["width"] * image["height"]
                if total_source_image_pixels > MAX_SOURCE_IMAGE_PIXELS:
                    raise InvalidResume("PDF exceeds the safe image processing limit")

            pixmap = page.get_pixmap(dpi=RENDER_DPI, alpha=False, annots=False)
            sanitized_page = output.new_page(width=rect.width, height=rect.height)
            sanitized_page.insert_image(
                sanitized_page.rect, stream=pixmap.tobytes("png")
            )  # type: ignore[no-untyped-call]

        sanitized = cast(bytes, output.tobytes(garbage=4, deflate=True))  # type: ignore[no-untyped-call]
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, ValueError) as exc:
        raise InvalidResume("PDF could not be safely sanitized") from exc
    finally:
        source.close()  # type: ignore[no-untyped-call]
        output.close()  # type: ignore[no-untyped-call]

    if len(sanitized) > MAX_SANITIZED_RESUME_BYTES:
        raise InvalidResume("Sanitized PDF exceeds the storage limit")
    return sanitized
