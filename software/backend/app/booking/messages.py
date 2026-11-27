"""Messages to the grower and to the owner, in French or Arabic, queued in `outbox_messages`.

The back-office lists them with a WhatsApp link; the team sends them by hand until an SMS/WhatsApp
gateway is chosen (then `OutboxMessage.sent_at` is set by the gateway instead).
"""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import OutboxMessage, ServiceRequest

_MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
_DAYS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_MONTHS_AR = ["جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان", "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
_DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
_PERIOD = {"fr": {"morning": "le matin", "afternoon": "l'après-midi", "any": ""},
           "ar": {"morning": "صباحًا", "afternoon": "بعد الظهر", "any": ""}}

TEMPLATES = {
    "received": {
        "fr": "Ghalogram : votre demande {ref} est bien reçue. Nous vous confirmons le rendez-vous très vite. Suivi : {track}",
        "ar": "غالوغرام: وصلنا طلبك {ref}. سنؤكد لك الموعد قريبًا. المتابعة: {track}",
    },
    "consent_needed": {
        "fr": "Ghalogram : {requester} demande une mesure de récolte dans votre verger ({orchards}). Merci de donner ou refuser votre accord : {consent}",
        "ar": "غالوغرام: {requester} يطلب قياس صابة في غابتك ({orchards}). الرجاء الموافقة أو الرفض: {consent}",
    },
    "consent_given": {
        "fr": "Ghalogram : le propriétaire a donné son accord pour la demande {ref}. Nous préparons le rendez-vous. Suivi : {track}",
        "ar": "غالوغرام: وافق المالك على الطلب {ref}. نحضّر الموعد. المتابعة: {track}",
    },
    "scheduled": {
        "fr": "Ghalogram : rendez-vous confirmé le {day} {period} ({operator}). Prix estimé : {price} DT, payé sur place. Suivi : {track}",
        "ar": "غالوغرام: تم تأكيد الموعد يوم {day} {period} ({operator}). السعر التقديري: {price} د، يُدفع في المكان. المتابعة: {track}",
    },
    "cancelled": {
        "fr": "Ghalogram : votre demande {ref} est annulée. Vous pouvez en faire une nouvelle à tout moment.",
        "ar": "غالوغرام: تم إلغاء طلبك {ref}. يمكنك تقديم طلب جديد في أي وقت.",
    },
    "rejected": {
        "fr": "Ghalogram : nous ne pouvons pas donner suite à la demande {ref}. {reason}",
        "ar": "غالوغرام: لا يمكننا متابعة الطلب {ref}. {reason}",
    },
    "report_ready": {
        "fr": "Ghalogram : le rapport de votre verger {orchard} est prêt : {link}",
        "ar": "غالوغرام: تقرير غابتك {orchard} جاهز: {link}",
    },
}


def base_url() -> str:
    return get_settings().public_verify_url.rstrip("/")


def track_url(req: ServiceRequest) -> str:
    return f"{base_url()}/suivi/{req.track_token}"


def consent_url(req: ServiceRequest) -> str:
    return f"{base_url()}/accord/{req.consent_token}"


def say_day(d: date, lang: str) -> str:
    if lang == "ar":
        return f"{_DAYS_AR[d.weekday()]} {d.day} {_MONTHS_AR[d.month - 1]}"
    return f"{_DAYS_FR[d.weekday()]} {d.day} {_MONTHS_FR[d.month - 1]}"


def period(p: str, lang: str) -> str:
    return _PERIOD["ar" if lang == "ar" else "fr"].get(p, "")


def queue(db: Session, req: ServiceRequest | None, kind: str, to_phone: str, lang: str = "fr", **values) -> OutboxMessage:
    lang = "ar" if lang == "ar" else "fr"
    body = " ".join(TEMPLATES[kind][lang].format(**values).split())
    m = OutboxMessage(request_id=req.id if req else None, to_phone=to_phone, kind=kind, body=body)
    db.add(m)
    return m
