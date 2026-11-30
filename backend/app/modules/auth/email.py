from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings


class EmailDeliveryError(Exception):
    """Raised when an authentication email cannot be delivered."""


class EmailSender(Protocol):
    async def send_code(self, email: str, purpose: str, code: str) -> None: ...

    async def send_notification(self, email: str, subject: str, body: str) -> None: ...


class SMTPEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def send_code(self, email: str, purpose: str, code: str) -> None:
        await asyncio.to_thread(self._send_code, email, purpose, code)

    async def send_notification(self, email: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_message, email, subject, body)

    def _send_message(self, email: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self.settings.smtp_from
        message["To"] = email
        message["Subject"] = subject
        message.set_content(body)
        try:
            with smtplib.SMTP(
                self.settings.smtp_host, self.settings.smtp_port, timeout=8
            ) as smtp:
                if self.settings.smtp_use_tls:
                    smtp.starttls()
                if self.settings.smtp_username and self.settings.smtp_password:
                    smtp.login(self.settings.smtp_username, self.settings.smtp_password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError from exc

    def _send_code(self, email: str, purpose: str, code: str) -> None:
        subject, action = {
            "email_verification": (
                "Verify your ReferBridge email",
                "verify your email",
            ),
            "password_reset": (
                "Reset your ReferBridge password",
                "reset your password",
            ),
            "referrer_work_email": (
                "Verify your ReferBridge work email",
                "verify your work email",
            ),
        }[purpose]
        message = EmailMessage()
        message["From"] = self.settings.smtp_from
        message["To"] = email
        message["Subject"] = subject
        message.set_content(
            f"Use this code to {action}: {code}\n\n"
            "This code expires in 15 minutes. If you did not request it, "
            "you can ignore this message."
        )
        try:
            with smtplib.SMTP(
                self.settings.smtp_host, self.settings.smtp_port, timeout=8
            ) as smtp:
                if self.settings.smtp_use_tls:
                    smtp.starttls()
                if self.settings.smtp_username and self.settings.smtp_password:
                    smtp.login(self.settings.smtp_username, self.settings.smtp_password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError from exc
