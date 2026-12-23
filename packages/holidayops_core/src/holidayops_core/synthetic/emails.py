"""Synthetic multilingual customer emails with gold labels and gold quotes.

Deterministic for a given seed, and independent per email: each email draws from its own
random stream, seeded from the dataset seed and the email id, so editing one template or one
email can never change another email. The benchmark does not call this module: it reads the
frozen fixtures (``holidayops_core.synthetic.fixtures``); the generator writes new data.

Every gold quote is checked to occur verbatim in the composed
source text (subject + body, see ``canonical_email_text``), so evaluation can score both the values
and the grounding. Emails mix clean and hard cases (tags): derived check-out dates, implicit
party sizes, quoted older threads with distractor dates, negated allergies, missing years,
typos, lower-case or accent-free writing, HTML residue.

All people, agencies, phone numbers and addresses are invented (``.test`` domains).
"""

import json
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from random import Random
from typing import Any

from holidayops_core.domain.catalog import CAMPS, CampEntry
from holidayops_core.domain.config import current
from holidayops_core.domain.enums import HealthKind, RequestCategory, Severity
from holidayops_core.extraction.canonical import canonical_email_text
from holidayops_core.extraction.lexicon import LANGUAGES, MONTHS

_OP = current().operator  # operator names in greetings and quoted replies (domain.json)
_REF_PREFIX = current().reference_prefix
EPOCH = date(2027, 1, 4)  # first "received" day; fixed so the dataset never drifts
PER_LANGUAGE = 60
# Per language: dev 15 (prompt work, model benchmark), validation 15 (confidence-threshold
# calibration only), test 30 (final score only: never used to tune or calibrate).
SPLITS: tuple[tuple[str, int], ...] = (("dev", 15), ("validation", 15), ("test", 30))
CATEGORY_PLAN: tuple[tuple[RequestCategory, int], ...] = (
    (RequestCategory.NEW_BOOKING, 30),
    (RequestCategory.MODIFICATION, 12),
    (RequestCategory.CANCELLATION, 6),
    (RequestCategory.BILLING_QUESTION, 6),
    (RequestCategory.OTHER, 6),
)

# ----------------------------------------------------------------------------- people
PEOPLE: dict[str, tuple[tuple[str, str], ...]] = {
    "en": (("Emily Carter", "f"), ("James Whitfield", "m"), ("Olivia Bennett", "f"),
           ("Daniel Okonkwo", "m"), ("Sophie Langley", "f"), ("Marcus Reid", "m")),
    "fr": (("Camille Durand", "f"), ("Julien Moreau", "m"), ("Élodie Lefèvre", "f"),
           ("Mathieu Girard", "m"), ("Inès Benali", "f"), ("Hugo Rousseau", "m")),
    "de": (("Katrin Hoffmann", "f"), ("Lukas Becker", "m"), ("Anja Schröder", "f"),
           ("Jonas Weißmann", "m"), ("Lena Krüger", "f"), ("Tobias Vogt", "m")),
    "it": (("Giulia Ferri", "f"), ("Marco Bellini", "m"), ("Chiara Esposito", "f"),
           ("Luca Marchetti", "m"), ("Francesca Galli", "f"), ("Davide Romano", "m")),
}  # fmt: skip
CHILDREN: tuple[tuple[str, str], ...] = (
    ("Mia", "f"), ("Noah", "m"), ("Léa", "f"), ("Elias", "m"), ("Sofia", "f"), ("Tom", "m"),
)  # fmt: skip
AGENCIES = ("Coral Coast Journeys", "Northstar Holidays", "Acacia Travel Desk", "Blue Horizon DMC")


@dataclass
class Seg:
    text: str
    slots: tuple[str, ...] = ()  # gold fields whose quote is exactly this text


@dataclass
class GoldEmail:
    id: str
    split: str
    language: str
    received_on: str
    sender: str
    subject: str
    body: str
    fields: dict[str, dict[str, Any]]
    health: list[dict[str, Any]]
    tags: list[str] = field(default_factory=list)

    @property
    def source(self) -> str:
        return canonical_email_text(self.subject, self.body)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


# ----------------------------------------------------------------------------- phrases
GREETING = {
    "en": ("Hello,", f"Dear {_OP.short_name} team,", "Hi there,", "Good morning,"),
    "fr": ("Bonjour,", "Madame, Monsieur,", "Bonjour à toute l'équipe,"),
    "de": ("Guten Tag,", "Sehr geehrte Damen und Herren,", "Hallo zusammen,"),
    "it": ("Buongiorno,", f"Gentile team {_OP.short_name},", "Salve,"),
}
CLOSING = {
    "en": ("Kind regards,", "Best wishes,", "Many thanks,"),
    "fr": ("Cordialement,", "Bien à vous,", "Merci d'avance,"),
    "de": ("Mit freundlichen Grüßen", "Viele Grüße", "Beste Grüße"),
    "it": ("Cordiali saluti,", "Grazie mille,", "Un saluto,"),
}
CATEGORY_PHRASES: dict[RequestCategory, dict[str, tuple[str, ...]]] = {
    RequestCategory.NEW_BOOKING: {
        "en": ("We would like to book", "I'd like to reserve", "Could you please book us"),
        "fr": ("Nous souhaitons réserver", "Je voudrais réserver", "Pourriez-vous nous réserver"),
        "de": ("Wir möchten gerne buchen", "Ich möchte reservieren", "Bitte reservieren Sie"),
        "it": ("Vorremmo prenotare", "Vorrei prenotare", "Potreste prenotare per noi"),
    },
    RequestCategory.MODIFICATION: {
        "en": ("we need to change our booking", "could we move our reservation"),
        "fr": ("nous devons modifier notre réservation", "pourrions-nous décaler notre séjour"),
        "de": ("wir müssen unsere Buchung ändern", "könnten wir unsere Reservierung verschieben"),
        "it": ("dobbiamo modificare la nostra prenotazione", "potremmo spostare il soggiorno"),
    },
    RequestCategory.CANCELLATION: {
        "en": ("we have to cancel our reservation", "please cancel our booking"),
        "fr": ("nous devons annuler notre réservation", "merci d'annuler notre séjour"),
        "de": ("wir müssen unsere Buchung stornieren", "bitte stornieren Sie unsere Reservierung"),
        "it": ("dobbiamo annullare la prenotazione", "vi preghiamo di cancellare il soggiorno"),
    },
    RequestCategory.BILLING_QUESTION: {
        "en": ("I have a question about the invoice", "the deposit on our invoice looks wrong"),
        "fr": ("j'ai une question sur la facture", "l'acompte de notre facture semble erroné"),
        "de": ("ich habe eine Frage zur Rechnung", "die Anzahlung auf der Rechnung stimmt nicht"),
        "it": ("ho una domanda sulla fattura", "l'acconto in fattura non sembra corretto"),
    },
    RequestCategory.OTHER: {
        "en": ("do you organise private bush dinners", "could you recommend a photography guide"),
        "fr": ("organisez-vous des dîners privés dans le bush", "proposez-vous un guide photo"),
        "de": ("organisieren Sie private Abendessen im Busch", "bieten Sie einen Fotoguide an"),
        "it": ("organizzate cene private nella savana", "offrite una guida fotografica"),
    },
}
SUBJECTS: dict[RequestCategory, dict[str, tuple[str, ...]]] = {
    RequestCategory.NEW_BOOKING: {
        "en": ("Booking request", "Availability and reservation"),
        "fr": ("Demande de réservation", "Disponibilités"),
        "de": ("Buchungsanfrage", "Reservierung"),
        "it": ("Richiesta di prenotazione", "Disponibilità"),
    },
    RequestCategory.MODIFICATION: {
        "en": ("Change to booking {ref}", "Date change"),
        "fr": ("Modification {ref}", "Changement de dates"),
        "de": ("Änderung {ref}", "Terminänderung"),
        "it": ("Modifica {ref}", "Cambio date"),
    },
    RequestCategory.CANCELLATION: {
        "en": ("Cancellation {ref}", "Cancellation"),
        "fr": ("Annulation {ref}", "Annulation"),
        "de": ("Stornierung {ref}", "Stornierung"),
        "it": ("Cancellazione {ref}", "Annullamento"),
    },
    RequestCategory.BILLING_QUESTION: {
        "en": ("Invoice {ref}", "Question about payment"),
        "fr": ("Facture {ref}", "Question paiement"),
        "de": ("Rechnung {ref}", "Frage zur Zahlung"),
        "it": ("Fattura {ref}", "Domanda sul pagamento"),
    },
    RequestCategory.OTHER: {
        "en": ("Question",),
        "fr": ("Question",),
        "de": ("Anfrage",),
        "it": ("Informazioni",),
    },
}
ADULT = {"en": ("adult", "adults"), "fr": ("adulte", "adultes"),
         "de": ("Erwachsenen", "Erwachsene"), "it": ("adulto", "adulti")}  # fmt: skip
CHILD = {"en": ("child", "children"), "fr": ("enfant", "enfants"),
         "de": ("Kind", "Kinder"), "it": ("bambino", "bambini")}  # fmt: skip
AND = {"en": "and", "fr": "et", "de": "und", "it": "e"}
WORDS = {
    "en": ("zero", "one", "two", "three", "four", "five", "six"),
    "fr": ("zéro", "un", "deux", "trois", "quatre", "cinq", "six"),
    "de": ("null", "ein", "zwei", "drei", "vier", "fünf", "sechs"),
    "it": ("zero", "un", "due", "tre", "quattro", "cinque", "sei"),
}
# Writer is (f, m): "my husband and I" when a woman writes.
IMPLICIT_COUPLE = {
    "en": ("my husband and I", "my wife and I"),
    "fr": ("mon mari et moi", "ma femme et moi"),
    "de": ("meinen Mann und mich", "meine Frau und mich"),
    "it": ("mio marito e me", "mia moglie e me"),
}
NO_HEALTH = {
    "en": "No allergies or special diets in our group.",
    "fr": "Aucune allergie ni régime particulier dans le groupe.",
    "de": "Keine Allergien oder besonderen Diäten in unserer Gruppe.",
    "it": "Nessuna allergia né dieta particolare nel gruppo.",
}
# (kind, label, severity, {lang: template}); {name}, {e} = French feminine "e",
# {o} = Italian masculine "o" / feminine "a".
HEALTH: tuple[tuple[HealthKind, str, Severity, dict[str, str]], ...] = (
    (HealthKind.ALLERGY, "peanut", Severity.ANAPHYLACTIC, {
        "en": "{name} has a severe peanut allergy (anaphylaxis, carries an EpiPen)",
        "fr": "{name} a une allergie sévère aux arachides (choc anaphylactique)",
        "de": "{name} hat eine schwere Erdnussallergie (anaphylaktisch)",
        "it": "{name} ha una grave allergia alle arachidi (anafilassi)",
    }),
    (HealthKind.ALLERGY, "shellfish", Severity.SEVERE, {
        "en": "{name} is severely allergic to shellfish",
        "fr": "{name} est très allergique aux crustacés",
        "de": "{name} ist stark allergisch gegen Schalentiere",
        "it": "{name} è gravemente allergic{o} ai crostacei",
    }),
    (HealthKind.INTOLERANCE, "lactose", Severity.MILD, {
        "en": "{name} is lactose intolerant",
        "fr": "{name} est intolérant{e} au lactose",
        "de": "{name} verträgt keine Laktose",
        "it": "{name} è intollerante al lattosio",
    }),
    (HealthKind.INTOLERANCE, "gluten (coeliac)", Severity.SEVERE, {
        "en": "{name} is coeliac, strictly gluten-free please",
        "fr": "{name} est cœliaque, sans gluten strict",
        "de": "{name} hat Zöliakie, bitte streng glutenfrei",
        "it": "{name} è celiac{o}, rigorosamente senza glutine",
    }),
    (HealthKind.DIETARY_PREFERENCE, "vegetarian", Severity.UNKNOWN, {
        "en": "{name} is vegetarian",
        "fr": "{name} est végétarien{ne}",
        "de": "{name} isst vegetarisch",
        "it": "{name} è vegetarian{o}",
    }),
    (HealthKind.MOBILITY, "wheelchair", Severity.UNKNOWN, {
        "en": "{name} uses a wheelchair",
        "fr": "{name} se déplace en fauteuil roulant",
        "de": "{name} sitzt im Rollstuhl",
        "it": "{name} usa una sedia a rotelle",
    }),
)  # fmt: skip
EXTRAS = {
    "en": ("Could you also arrange a balloon flight?", "We land at Cairns airport."),
    "fr": ("Pourriez-vous ajouter un vol en montgolfière ?", "Nous arrivons à Cairns."),
    "de": ("Wäre auch eine Ballonfahrt möglich?", "Wir landen am Flughafen Cairns."),
    "it": ("Sarebbe possibile un volo in mongolfiera?", "Atterriamo a Cairns."),
}


# ----------------------------------------------------------------------------- helpers
def _month(lang: str, d: date) -> str:
    return MONTHS[lang][d.month - 1]


def _day(lang: str, d: date) -> str:
    return "1er" if lang == "fr" and d.day == 1 else str(d.day)


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _short(lang: str, d: date, year: bool) -> str:
    """One date in words, e.g. '12 March 2027', '12. März', '12 mars'."""
    y = f" {d.year}" if year else ""
    if lang == "de":
        return f"{d.day}. {_month(lang, d)}{y}"
    if lang == "en":
        return f"{d.day} {_month(lang, d)}{y}"
    return f"{_day(lang, d)} {_month(lang, d)}{y}"


def _numeric(lang: str, d: date) -> str:
    sep = "." if lang == "de" else "/"
    return f"{d.day:02d}{sep}{d.month:02d}{sep}{d.year}"


def _range(lang: str, ci: date, co: date, year: bool) -> str:
    """Single phrase covering both dates: 'du 12 au 16 mars 2027'."""
    y = f" {co.year}" if year else ""
    same = ci.month == co.month
    if lang == "fr":
        left = _day(lang, ci) if same else f"{_day(lang, ci)} {_month(lang, ci)}"
        return f"du {left} au {_day(lang, co)} {_month(lang, co)}{y}"
    if lang == "de":
        left = f"{ci.day}." if same else f"{ci.day}. {_month(lang, ci)}"
        return f"vom {left} bis {co.day}. {_month(lang, co)}{y}"
    if lang == "it":
        left = str(ci.day) if same else f"{ci.day} {_month(lang, ci)}"
        return f"dal {left} al {co.day} {_month(lang, co)}{y}"
    left = str(ci.day) if same else f"{ci.day} {_month(lang, ci)}"
    return f"from {left} to {co.day} {_month(lang, co)}{y}"


NIGHTS = {"en": "nights", "fr": "nuits", "de": "Nächte", "it": "notti"}
FROM = {"en": "from", "fr": "à partir du", "de": "ab dem", "it": "dal"}


def date_segments(
    lang: str, ci: date, co: date, rng: Random, tags: list[str]
) -> tuple[list[Seg], bool]:
    """Segments stating the stay; returns (segments, year_written)."""
    year = rng.random() < 0.6
    if not year:
        tags.append("no_year")
    style = rng.choice(("range", "split", "split", "nights") if lang != "en" else
                       ("range", "split", "ordinal", "nights"))  # fmt: skip
    both = ("check_in", "check_out")
    if style == "range":
        return [Seg(_range(lang, ci, co, year), both)], year
    if style == "nights":
        tags.append("derived_checkout")
        n = (co - ci).days
        text = f"{n} {NIGHTS[lang]} {FROM[lang]} {_short(lang, ci, year)}"
        return [Seg(text, both)], year
    if style == "ordinal":  # en only
        a = f"{_month(lang, ci)} {_ordinal(ci.day)}"
        b = f"{_month(lang, co)} {_ordinal(co.day)}" + (f", {co.year}" if year else "")
        return [Seg("arriving on "), Seg(a, ("check_in",)), Seg(" and leaving on "),
                Seg(b, ("check_out",))], year  # fmt: skip
    # split: numeric dates always carry the year
    numeric = rng.random() < 0.4
    if numeric:
        tags.append("numeric_dates")
        year = True
    a = _numeric(lang, ci) if numeric else _short(lang, ci, False)
    b = _numeric(lang, co) if numeric else _short(lang, co, year)
    left, mid = {
        "en": ("arriving ", " and leaving "),
        "fr": ("arrivée le ", ", départ le "),
        "de": ("Anreise am ", ", Abreise am "),
        "it": ("arrivo il ", " e partenza il "),
    }[lang]
    return [Seg(left), Seg(a, ("check_in",)), Seg(mid), Seg(b, ("check_out",))], year


def _count(lang: str, n: int, rng: Random) -> str:
    if n < len(WORDS[lang]) and rng.random() < 0.5:
        word = WORDS[lang][n]
        if lang == "fr" and n == 1:
            word = "un"
        return word
    return str(n)


def pax_segments(
    lang: str, adults: int, children: int, rng: Random, tags: list[str], writer: str = "f"
) -> list[Seg]:
    if adults == 2 and children == 0 and rng.random() < 0.2:
        tags.append("implicit_pax")
        return [Seg(IMPLICIT_COUPLE[lang][0 if writer == "f" else 1], ("adults",))]
    a_word = ADULT[lang][0 if adults == 1 else 1]
    count = _count(lang, adults, rng)
    if lang == "de" and count == "ein":
        count = "einen"  # accusative after "für"
    segs = [Seg(f"{count} {a_word}", ("adults",))]
    if children:
        c_word = CHILD[lang][0 if children == 1 else 1]
        segs += [Seg(f" {AND[lang]} "), Seg(f"{_count(lang, children, rng)} {c_word}",
                                             ("children",))]  # fmt: skip
    return segs


def camp_segment(camp: CampEntry, rng: Random) -> Seg:
    return Seg(rng.choice((camp.name, camp.name, *camp.aliases)), ("camp_code",))


def _gendered(template: str, gender: str) -> str:
    return template.format(
        name="{name}",
        e="e" if gender == "f" else "",
        ne="ne" if gender == "f" else "",
        o="a" if gender == "f" else "o",
    )


# ----------------------------------------------------------------------------- noise
def _strip_accents(text: str) -> str:
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)
        out.append("".join(c for c in base if not unicodedata.combining(c)) or ch)
    return unicodedata.normalize("NFC", "".join(out))


def _typo(text: str, rng: Random) -> str:
    words = text.split(" ")
    candidates = [i for i, w in enumerate(words) if len(w) >= 6 and w.isalpha()]
    if not candidates:
        return text
    i = rng.choice(candidates)
    w = words[i]
    j = rng.randrange(1, len(w) - 2)
    words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2 :]
    return " ".join(words)


# ----------------------------------------------------------------------------- builder
class _Builder:
    def __init__(self, rng: Random, ref_base: int = 40) -> None:
        self.rng = rng
        self._ref_base = ref_base  # each email owns the reference numbers ref_base+1..+37
        self._received = EPOCH

    def reference(self, year: int) -> str:
        return f"{_REF_PREFIX}-{year}-{self._ref_base + self.rng.randint(1, 37):05d}"

    def stay(self, received: date, camp: CampEntry | None) -> tuple[date, date]:
        for _ in range(50):
            ci = received + timedelta(days=self.rng.randint(20, 300))
            co = ci + timedelta(days=self.rng.randint(2, 6))
            nights = [ci + timedelta(days=i) for i in range((co - ci).days)]
            if camp is None or not any(camp.is_closed(n) for n in nights):
                return ci, co
        return ci, co  # pragma: no cover - every camp has open months

    def email(self, index: int, lang: str, category: RequestCategory) -> GoldEmail:
        rng = self.rng
        tags: list[str] = []
        received = EPOCH + timedelta(days=rng.randint(0, 170))
        self._received = received
        client, client_gender = rng.choice(PEOPLE[lang])
        agency = rng.choice(AGENCIES) if rng.random() < 0.2 else None
        camp = rng.choice(CAMPS) if rng.random() < 0.85 else None
        segs: list[Seg] = []
        fields: dict[str, dict[str, Any]] = {k: {"value": None, "quote": None} for k in (
            "category", "client_name", "camp_code", "check_in", "check_out", "adults",
            "children", "dossier_reference")}  # fmt: skip
        health: list[dict[str, Any]] = []

        def put(slot: str, value: Any) -> None:
            fields[slot]["value"] = value

        segs.append(Seg(rng.choice(GREETING[lang]) + "\n\n"))
        cat_phrase = rng.choice(CATEGORY_PHRASES[category][lang])
        put("category", category.value)
        ref: str | None = None
        if category in (RequestCategory.MODIFICATION, RequestCategory.CANCELLATION,
                        RequestCategory.BILLING_QUESTION) and rng.random() < 0.85:  # fmt: skip
            ref = self.reference(received.year)
            put("dossier_reference", ref)

        stay: tuple[date, date] | None = None
        if category in (RequestCategory.NEW_BOOKING, RequestCategory.MODIFICATION):
            closable = camp is not None and camp.closure is not None
            if camp and closable and category is RequestCategory.NEW_BOOKING and rng.random() < 0.1:
                stay = self._closed_stay(received, camp)
                tags.append("closed_camp")
            else:
                stay = self.stay(received, camp)

        if category is RequestCategory.NEW_BOOKING:
            assert stay is not None  # noqa: S101 - generator invariant
            segs += self._booking_sentence(lang, cat_phrase, camp, stay, tags, put, client_gender)
        elif category is RequestCategory.MODIFICATION:
            assert stay is not None  # noqa: S101 - generator invariant
            segs += self._modification(lang, cat_phrase, ref, camp, stay, received, tags, put)
        else:
            segs += self._short_request(lang, cat_phrase, ref, camp, category, put)

        if category in (RequestCategory.NEW_BOOKING, RequestCategory.MODIFICATION):
            segs += self._health(lang, client, client_gender, fields, health, tags)
            if rng.random() < 0.3:
                segs.append(Seg(" " + rng.choice(EXTRAS[lang])))

        subject = self._signature_and_subject(segs, lang, category, client, agency, ref, tags)
        put("client_name", client)
        body = self._render(segs, tags)
        for slot, quote in self._quotes(segs, tags).items():
            fields[slot]["quote"] = quote
        for item in health:
            item["quote"] = self._transform(item["quote"], tags)
        email = GoldEmail(
            id=f"{lang}-{index:03d}",
            split="",
            language=lang,
            received_on=received.isoformat(),
            sender=self._sender(client, agency),
            subject=subject,
            body=body,
            fields=fields,
            health=health,
            tags=sorted(set(tags)),
        )
        verify(email)
        return email

    def _signature_and_subject(
        self,
        segs: list[Seg],
        lang: str,
        category: RequestCategory,
        client: str,
        agency: str | None,
        ref: str | None,
        tags: list[str],
    ) -> str:
        rng = self.rng
        segs.append(Seg("\n\n" + rng.choice(CLOSING[lang]) + "\n"))
        segs.append(Seg(client, ("client_name",)))
        if agency:
            segs.append(Seg(f"\n{agency}"))
        if rng.random() < 0.35:
            tags.append("signature_numbers")
            segs.append(Seg(f"\nTel. +44 7700 900{rng.randint(100, 999)}"))
        if rng.random() < 0.15:
            tags.append("quoted_thread")
            segs.append(Seg(self._old_thread(lang, self._received)))
        template = rng.choice(SUBJECTS[category][lang])
        if "{ref}" in template and ref is None:
            template = SUBJECTS[category][lang][-1]
        return template.format(ref=ref or "")

    # -- pieces
    def _booking_sentence(
        self,
        lang: str,
        phrase: str,
        camp: CampEntry | None,
        stay: tuple[date, date],
        tags: list[str],
        put: Callable[[str, Any], None],
        writer: str,
    ) -> list[Seg]:
        rng = self.rng
        ci, co = stay
        dates, _ = date_segments(lang, ci, co, rng, tags)
        adults = rng.choice((1, 2, 2, 2, 3, 4))
        children = rng.choice((0, 0, 0, 1, 2))
        pax = pax_segments(lang, adults, children, rng, tags, writer)
        put("check_in", ci.isoformat())
        put("check_out", co.isoformat())
        put("adults", adults)
        put("children", children or None)  # "no children" is simply not stated
        out = [Seg(phrase, ("category",))]
        where = {"en": " at ", "fr": " au ", "de": ": ", "it": " al "}[lang]
        if camp:
            put("camp_code", camp.code)
            out += [Seg(where), camp_segment(camp, rng)]
        else:
            tags.append("no_camp")
            out.append(Seg({"en": " a holiday resort in New South Wales",
                            "fr": " un centre de vacances en Nouvelle-Galles du Sud",
                            "de": ": ein Ferienresort in New South Wales",
                            "it": " un resort in New South Wales"}[lang]))  # fmt: skip
        out += [Seg(", "), *dates, Seg(", " + {"en": "for ", "fr": "pour ", "de": "für ",
                                                 "it": "per "}[lang]), *pax, Seg(".")]  # fmt: skip
        return out

    def _modification(
        self,
        lang: str,
        phrase: str,
        ref: str | None,
        camp: CampEntry | None,
        stay: tuple[date, date],
        received: date,
        tags: list[str],
        put: Callable[[str, Any], None],
    ) -> list[Seg]:
        rng = self.rng
        ci, co = stay
        old_ci = ci + timedelta(days=rng.choice((-14, -7, 7, 21)))
        old_ci = max(old_ci, received + timedelta(days=10))
        old = _range(lang, old_ci, old_ci + (co - ci), True)
        tags.append("distractor_dates")
        dates, _ = date_segments(lang, ci, co, rng, tags)
        put("check_in", ci.isoformat())
        put("check_out", co.isoformat())
        out = [Seg(phrase[0].upper() + phrase[1:], ("category",))]
        if ref:
            out += [Seg(" "), Seg(ref, ("dossier_reference",))]
        if camp:
            put("camp_code", camp.code)
            out += [Seg(" ("), camp_segment(camp, rng), Seg(")")]
        instead = {"en": ": instead of ", "fr": " : au lieu de ", "de": ": statt ",
                   "it": ": invece di "}[lang]  # fmt: skip
        new = {"en": ", we would now come ", "fr": ", nous viendrions ",
               "de": " kämen wir jetzt ", "it": ", verremmo "}[lang]  # fmt: skip
        return [*out, Seg(instead + old + new), *dates, Seg(".")]

    def _short_request(
        self,
        lang: str,
        phrase: str,
        ref: str | None,
        camp: CampEntry | None,
        category: RequestCategory,
        put: Callable[[str, Any], None],
    ) -> list[Seg]:
        out = [Seg(phrase[0].upper() + phrase[1:], ("category",))]
        if ref:
            label = {"en": " (booking ", "fr": " (dossier ", "de": " (Buchung ",
                     "it": " (pratica "}[lang]  # fmt: skip
            out += [Seg(label), Seg(ref, ("dossier_reference",)), Seg(")")]
        if camp and category is RequestCategory.CANCELLATION:
            put("camp_code", camp.code)
            at = {"en": " at ", "fr": " au ", "de": " im ", "it": " al "}[lang]
            out += [Seg(at), camp_segment(camp, self.rng)]
        reason = {
            RequestCategory.CANCELLATION: {
                "en": ". Unfortunately a family emergency came up.",
                "fr": ". Malheureusement nous avons un empêchement familial.",
                "de": ". Leider ist ein familiärer Notfall eingetreten.",
                "it": ". Purtroppo abbiamo avuto un imprevisto familiare.",
            },
            RequestCategory.BILLING_QUESTION: {
                "en": ". Could you send a corrected version?",
                "fr": ". Pourriez-vous envoyer une version corrigée ?",
                "de": ". Könnten Sie eine korrigierte Fassung schicken?",
                "it": ". Potreste inviare una versione corretta?",
            },
            RequestCategory.OTHER: {
                "en": "? We are planning a trip later this year.",
                "fr": " ? Nous préparons un voyage plus tard dans l'année.",
                "de": "? Wir planen eine Reise später im Jahr.",
                "it": "? Stiamo organizzando un viaggio entro l'anno.",
            },
        }[category][lang]
        return [*out, Seg(reason)]

    def _health(
        self,
        lang: str,
        client: str,
        client_gender: str,
        fields: dict[str, dict[str, Any]],
        health: list[dict[str, Any]],
        tags: list[str],
    ) -> list[Seg]:
        rng = self.rng
        roll = rng.random()
        if roll < 0.12:
            tags.append("negated_health")
            return [Seg(" " + NO_HEALTH[lang])]
        if roll > 0.55:
            return []
        out: list[Seg] = []
        picks = rng.sample(HEALTH, k=1 if rng.random() < 0.75 else 2)
        children = fields["children"]["value"] or 0
        for kind, label, severity, templates in picks:
            if children and rng.random() < 0.5:
                name, gender = rng.choice(CHILDREN)
            else:
                name, gender = client.split(" ", maxsplit=1)[0], client_gender
            text = _gendered(templates[lang], gender).format(name=name)
            out += [Seg(" "), Seg(text + ".", ("health",))]
            health.append(
                {
                    "kind": kind.value,
                    "label": label,
                    "severity": severity.value,
                    "traveller": name,
                    "quote": text,
                }
            )
            if severity in (Severity.SEVERE, Severity.ANAPHYLACTIC):
                tags.append("severe_health")
        tags.append("health")
        return out

    def _closed_stay(self, received: date, camp: CampEntry) -> tuple[date, date]:
        assert camp.closure is not None  # noqa: S101 - caller checks
        (m, d), _ = camp.closure
        year = received.year if date(received.year, m, d) > received else received.year + 1
        ci = date(year, m, d) + timedelta(days=5)
        return ci, ci + timedelta(days=3)

    def _old_thread(self, lang: str, received: date) -> str:
        old_camp = self.rng.choice(CAMPS)
        start = received - timedelta(days=self.rng.randint(200, 400))
        span = _range(lang, start, start + timedelta(days=3), True)
        wrote = {
            "en": f"{_OP.name} wrote",
            "fr": f"{_OP.name} a écrit",
            "de": f"{_OP.name} schrieb",
            "it": f"{_OP.name} ha scritto",
        }[lang]
        thanks = {
            "en": "Thank you for staying at {camp} {span} with 4 adults.",
            "fr": "Merci pour votre séjour au {camp} {span} avec 4 adultes.",
            "de": "Danke für Ihren Aufenthalt im {camp} {span} mit 4 Erwachsenen.",
            "it": "Grazie per il soggiorno al {camp} {span} con 4 adulti.",
        }[lang].format(camp=old_camp.name, span=span)  # fmt: skip
        return f"\n\n> {wrote}:\n> {thanks}"

    def _sender(self, client: str, agency: str | None) -> str:
        if agency:
            return f"reservations@{agency.lower().replace(' ', '-')}.test"
        local = _strip_accents(client).lower().replace(" ", ".").replace("ß", "ss")
        return f"{local}@mail.example.test"

    # -- rendering with noise
    def _render(self, segs: list[Seg], tags: list[str]) -> str:
        rng = self.rng
        if rng.random() < 0.12:
            tags.append("typo")
            idx = [i for i, s in enumerate(segs) if not s.slots and len(s.text) > 20]
            if idx:
                i = rng.choice(idx)
                segs[i] = Seg(_typo(segs[i].text, rng))
        if rng.random() < 0.06:
            tags.append("html_residue")
            segs.insert(1, Seg("&nbsp;<br>"))
        if rng.random() < 0.08:
            tags.append("lowercase")
        if rng.random() < 0.06:
            tags.append("no_accents")
        return self._transform("".join(s.text for s in segs), tags)

    def _transform(self, text: str, tags: list[str]) -> str:
        # Character-wise maps only: a transformed quote stays a substring of the body.
        if "lowercase" in tags:
            text = "".join(ch.lower() if len(ch.lower()) == 1 else ch for ch in text)
        if "no_accents" in tags:
            text = _strip_accents(text)
        return text

    def _quotes(self, segs: list[Seg], tags: list[str]) -> dict[str, str]:
        quotes: dict[str, str] = {}
        for seg in segs:
            for slot in seg.slots:
                if slot != "health":
                    quotes.setdefault(slot, self._transform(seg.text, tags))
        return quotes


def verify(email: GoldEmail) -> None:
    """Every gold quote must occur verbatim in the source; values need quotes and vice versa."""
    source = email.source
    for name, gold in email.fields.items():
        value, quote = gold["value"], gold["quote"]
        if (value is None) != (quote is None):
            raise ValueError(f"{email.id}: {name} has value={value!r} but quote={quote!r}")
        if quote is not None and quote not in source:
            raise ValueError(f"{email.id}: quote of {name} not in source: {quote!r}")
    for item in email.health:
        if item["quote"] not in source:
            raise ValueError(f"{email.id}: health quote not in source: {item['quote']!r}")


def generate(seed: int = 42) -> list[GoldEmail]:
    """The full dataset: 60 emails per language, split dev / validation / test (15/15/30)."""
    emails: list[GoldEmail] = []
    for lang_no, lang in enumerate(LANGUAGES):
        plan = [cat for cat, n in CATEGORY_PLAN for _ in range(n)]
        Random(f"{seed}:{lang}:plan").shuffle(plan)
        for i, category in enumerate(plan[:PER_LANGUAGE], start=1):
            emails.append(generate_one(seed, lang, i, category, lang_no * PER_LANGUAGE + i - 1))
    return emails


def generate_one(
    seed: int, lang: str, index: int, category: RequestCategory, position: int
) -> GoldEmail:
    """One email, from its own random stream: the same arguments always give the same email.

    ``position`` (0-based rank in the whole dataset) only picks the block of dossier numbers
    the email may use, so references stay unique across the dataset.
    """
    rng = Random(f"{seed}:{lang}:{index:03d}")
    email = _Builder(rng, ref_base=40 + position * 40).email(index, lang, category)
    email.split = split_of(index)
    return email


def split_of(index: int) -> str:
    """Split of the ``index``-th email of a language (1-based, plan already shuffled)."""
    bound = 0
    for name, size in SPLITS:
        bound += size
        if index <= bound:
            return name
    raise ValueError(f"index {index} beyond the {bound} emails per language")


def write_jsonl(emails: list[GoldEmail], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for split, _ in SPLITS:
        path = out_dir / f"{split}.jsonl"
        lines = [e.to_json() for e in emails if e.split == split]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        paths[split] = path
    return paths


def read_jsonl(path: Path) -> Iterator[GoldEmail]:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            yield GoldEmail(**json.loads(line))
