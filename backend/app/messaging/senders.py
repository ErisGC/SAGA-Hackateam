"""Senders — envían mensajes reales a WhatsApp (Twilio) o Telegram (Bot API).

Si las credenciales no están configuradas, los senders funcionan en modo
**simulación**: devuelven el payload que SE HABRÍA enviado, sin red. Esto
permite probar el agente sin contratar Twilio ni crear un bot.
"""
from __future__ import annotations

import asyncio
import base64
import os
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class SendResult:
    ok: bool
    channel: str
    to: str
    body: str
    provider: str
    sid: str | None = None
    error: str | None = None
    simulated: bool = False
    raw_response: dict | None = None


# ===== WhatsApp via Twilio =====================================================

class TwilioWhatsAppSender:
    name = "twilio-whatsapp"

    def __init__(self) -> None:
        self.account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        self.auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        self.from_number = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")  # sandbox default
        self.configured = bool(self.account_sid and self.auth_token)

    async def send(self, to: str, body: str) -> SendResult:
        if not to.startswith("whatsapp:"):
            to_full = f"whatsapp:{to}"
        else:
            to_full = to

        if not self.configured:
            return SendResult(
                ok=True, channel="WHATSAPP", to=to_full, body=body, provider=self.name,
                simulated=True,
                raw_response={"note": "TWILIO_ACCOUNT_SID/AUTH_TOKEN no configurados — simulación"},
            )

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        auth = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode()).decode()
        data = {"From": self.from_number, "To": to_full, "Body": body}
        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                r = await client.post(
                    url, data=data,
                    headers={"Authorization": f"Basic {auth}"},
                )
                ok = 200 <= r.status_code < 300
                payload = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"text": r.text}
                return SendResult(
                    ok=ok, channel="WHATSAPP", to=to_full, body=body, provider=self.name,
                    sid=payload.get("sid"), error=None if ok else payload.get("message"),
                    raw_response=payload,
                )
            except Exception as e:
                return SendResult(
                    ok=False, channel="WHATSAPP", to=to_full, body=body, provider=self.name,
                    error=str(e),
                )


# ===== Telegram via Bot API =====================================================

class TelegramSender:
    name = "telegram-bot"

    def __init__(self) -> None:
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.configured = bool(self.bot_token)

    async def send(self, to: str, body: str) -> SendResult:
        """`to` debe ser el chat_id (numérico) o @username."""
        if not self.configured:
            return SendResult(
                ok=True, channel="TELEGRAM", to=to, body=body, provider=self.name,
                simulated=True,
                raw_response={"note": "TELEGRAM_BOT_TOKEN no configurado — simulación"},
            )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                r = await client.post(url, json={"chat_id": to, "text": body, "parse_mode": "Markdown"})
                payload = r.json()
                ok = bool(payload.get("ok"))
                return SendResult(
                    ok=ok, channel="TELEGRAM", to=to, body=body, provider=self.name,
                    sid=str(payload.get("result", {}).get("message_id")) if ok else None,
                    error=None if ok else payload.get("description"),
                    raw_response=payload,
                )
            except Exception as e:
                return SendResult(
                    ok=False, channel="TELEGRAM", to=to, body=body, provider=self.name,
                    error=str(e),
                )


# Singletons
_wa_sender = TwilioWhatsAppSender()
_tg_sender = TelegramSender()


async def send(channel: str, to: str, body: str) -> SendResult:
    ch = (channel or "").upper()
    if ch == "WHATSAPP":
        return await _wa_sender.send(to, body)
    if ch == "TELEGRAM":
        return await _tg_sender.send(to, body)
    return SendResult(ok=False, channel=ch, to=to, body=body, provider="unknown",
                      error=f"Canal '{channel}' no soportado")


def status() -> dict[str, Any]:
    return {
        "whatsapp_twilio": {
            "configured": _wa_sender.configured,
            "from_number": _wa_sender.from_number if _wa_sender.configured else None,
        },
        "telegram": {
            "configured": _tg_sender.configured,
        },
    }
