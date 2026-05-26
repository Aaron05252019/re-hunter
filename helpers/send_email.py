from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path


@dataclass
class EmailConfig:
    to: str
    from_addr: str
    smtp_host: str
    smtp_port: int
    password_file: Path


def send_email(cfg: EmailConfig, subject: str, body: str, unsent_dir: Path) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.from_addr
    msg["To"] = cfg.to
    msg.set_content(body)

    try:
        password = cfg.password_file.read_text().strip()
        context = ssl.create_default_context()
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.login(cfg.from_addr, password)
            smtp.send_message(msg)
    except Exception as exc:
        unsent_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        (unsent_dir / f"{ts}.txt").write_text(f"Subject: {subject}\n\n{body}")
        raise RuntimeError(
            f"Email send failed (saved to {unsent_dir}): {exc}"
        ) from exc
