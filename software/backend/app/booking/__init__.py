"""Grower requests: from the web page /demande to planned visits.

    pricing.py    price and duration of a visit, from the orchard's size
    slots.py      days offered to the grower (tours nearby first)
    phone.py      phone numbers: normalisation and one-time codes
    messages.py   messages to the grower and the owner (French / Arabic), queued in the outbox
    service.py    life of a request: create, owner consent, schedule, cancel, done

Life of a request (docs/demande-et-verger/README.md §3):

    awaiting_consent ──owner agrees──▶ submitted ──team plans──▶ scheduled ──reports sealed──▶ done
          │                               │  ▲                       │
          └──────────── cancelled ◀───────┘  └──── grower moves ─────┘          rejected (team)
"""
