import logging
import smtplib
from email.message import EmailMessage

from fastapi import HTTPException, status

from app.config import Settings

logger = logging.getLogger("pb.email")


def send_guardian_consent_email(
    *,
    guardian_email: str,
    guardian_name: str,
    student_name: str,
    raw_token: str,
    settings: Settings,
) -> None:
    """
    Send a guardian consent verification link.
    In development mode without SMTP configured, logs the verification URL.
    In non-development mode without SMTP configured, fails closed.
    """
    verify_url = f"{settings.frontend_url.rstrip('/')}/consent/verify?token={raw_token}"

    if not settings.is_smtp_configured:
        if settings.is_development:
            logger.info(
                "DEV MODE guardian consent link for %s (%s): %s",
                guardian_name,
                guardian_email,
                verify_url,
            )
            return
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured for guardian consent verification",
        )

    msg = EmailMessage()
    msg["Subject"] = f"Guardian consent request for {student_name} — AI Profile Builder"
    msg["From"] = settings.smtp_from_email
    msg["To"] = guardian_email
    msg.set_content(
        f"Hello {guardian_name},\n\n"
        f"{student_name} has registered for AI Profile Builder and listed you as their guardian.\n"
        f"Please review and confirm your consent by opening the link below:\n\n"
        f"{verify_url}\n\n"
        f"This link expires in {settings.consent_token_ttl_hours} hours and can only be used once.\n"
    )

    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                server.starttls()
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
    except Exception as exc:
        logger.exception("Failed to send guardian consent email")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to send guardian consent verification email",
        ) from exc
