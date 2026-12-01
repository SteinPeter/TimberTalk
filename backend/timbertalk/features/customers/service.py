# Die Logik des Features „Kunden“ als einfache Funktionen.
# Jede Funktion bekommt als ersten Parameter die Datenbank-Sitzung: session: Session.
# Andere Features benutzen dieses Feature nur über die Funktionen in dieser Datei.
#
# Für F3 (Projekte) wichtig: get_customer() und list_customers() liefern Kunden mit `id` (ganze
# Zahl) und `name`; get_customer() gibt bei unbekannter Nummer None zurück.
# Die KI-Werkzeuge (S-09) und die Bestätigung (S-10) sind noch nicht angeschlossen; die Funktionen
# hier sind so geschnitten, dass ein Werkzeug sie später direkt aufrufen kann (Steckbrief F2).

import csv
import io
import re

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlmodel import Session, func, select, text

from timbertalk.features.customers.models import (
    Customer,
    CustomerInput,
    CustomerRead,
    CustomerUpdate,
    now_utc,
)

# Einfache Prüfung einer E-Mail-Adresse: genau ein @, davor etwas; danach mindestens zwei durch
# Punkte getrennte Teile, keiner leer (also kein „..“ und kein Punkt am Ende); keine Leerzeichen
# und keine spitzen Klammern. Mehr prüft sie bewusst nicht – ob es die Adresse gibt, weiß nur der
# Mailserver. Der Reiter (customers.js) benutzt dasselbe Muster; ein Test vergleicht beide.
EMAIL_PATTERN = re.compile(r"^[^@\s<>]+@[^@\s<>.]+(\.[^@\s<>.]+)+$")


# So oft versucht create_customer(), eine freie Kundennummer zu bekommen, wenn mehrere Personen
# im selben Moment Kunden anlegen.
CREATE_ATTEMPTS = 20


class CustomerError(ValueError):
    """Ein fachlicher Fehler mit kurzem Code (für API und Werkzeuge) und deutscher Meldung."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --- Hilfen ---------------------------------------------------------------------------


def _clean(data: CustomerInput) -> CustomerInput:
    """Entfernt Leerzeichen am Anfang und Ende jedes Textfelds."""
    values = data.model_dump()
    for field, value in values.items():
        if isinstance(value, str):
            values[field] = value.strip()
    return CustomerInput(**values)


def _display_name(data: CustomerInput) -> str:
    """Der Anzeigename: Firmenname bei Firmen, sonst „Vorname Nachname“."""
    if data.customer_type == "business":
        return data.company_name
    return f"{data.first_name} {data.last_name}".strip()


def _search_text(customer: Customer) -> str:
    """Der Text, in dem die Suche sucht – kleingeschrieben, auch für Umlaute (casefold)."""
    parts = [customer.name, customer.zip, customer.city, customer.phone, customer.email]
    return " ".join(part for part in parts if part).casefold()


def _apply(customer: Customer, data: CustomerInput) -> None:
    """Überträgt geprüfte Angaben auf den Kunden und bildet Name und Suchtext neu."""
    for field, value in data.model_dump().items():
        setattr(customer, field, value)
    customer.name = _display_name(data)
    customer.search_text = _search_text(customer)


def require_customer(session: Session, customer_id: int) -> Customer:
    """Holt den Kunden oder meldet mit CustomerError „nicht_gefunden“, dass es ihn nicht gibt.

    Anders als get_customer() gibt diese Funktion nie None zurück – für die API (404).
    """
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise CustomerError("nicht_gefunden", f"Kunde {customer_id} gibt es nicht.")
    return customer


def _highest_project_customer_id(session: Session) -> int:
    """Die höchste Kundennummer, an der ein Projekt hängt (F3), auch bei archivierten Projekten.

    Fragt F3 nur über dessen service.py. Der Import steht hier in der Funktion, weil F3 beim Laden
    schon dieses Modul importiert – oben in der Datei gäbe das einen Kreis. Gibt es F3 nicht, 0.
    """
    try:
        from timbertalk.features.projects import service as projects
    except ImportError:
        return 0
    numbers = [p.customer_id for p in projects.list_projects(session, include_archived=True)]
    return max(numbers, default=0)


def _count_projects(session: Session, customer_id: int) -> int:
    """Wie viele Projekte (F3) der Kunde hat, auch archivierte. Gibt es F3 nicht, 0.

    Import in der Funktion aus demselben Grund wie oben.
    """
    try:
        from timbertalk.features.projects import service as projects
    except ImportError:
        return 0
    return len(projects.list_projects_for_customer(session, customer_id, include_archived=True))


def _highest_used_customer_id(session: Session) -> int:
    """Die höchste je vergebene Kundennummer laut SQLite (AUTOINCREMENT), sonst 0.

    SQLite führt sie in der eigenen Tabelle sqlite_sequence – nur bei Tabellen mit AUTOINCREMENT.
    Ältere Tabellen ohne diesen Zusatz haben dort keinen Eintrag.
    """
    try:
        statement = text("SELECT seq FROM sqlite_sequence WHERE name = :name")
        row = session.exec(statement, params={"name": Customer.__tablename__}).first()
    except OperationalError:  # sqlite_sequence gibt es erst mit der ersten AUTOINCREMENT-Tabelle
        return 0
    return int(row[0]) if row else 0


def _next_customer_id(session: Session) -> int:
    """Die Nummer für einen neuen Kunden: größer als jede, die je vergeben wurde oder an einem
    Projekt hängt. So erbt ein neuer Kunde nie Projekte eines gelöschten Kunden oder Projekte aus
    der Zeit vor F2 (Review PR #11, Punkt 1).
    """
    highest_now = session.exec(select(func.max(Customer.id))).one() or 0
    return (
        max(
            highest_now,
            _highest_used_customer_id(session),
            _highest_project_customer_id(session),
        )
        + 1
    )


def _save(session: Session, customer: Customer) -> Customer:
    """Speichert den Kunden und liest ihn frisch aus der Datenbank zurück."""
    session.add(customer)
    session.commit()
    session.refresh(customer)
    return customer


# --- Prüfen ---------------------------------------------------------------------------


def check_customer_input(data: CustomerInput, check_email: bool = True) -> CustomerInput:
    """Prüft die Angaben, ohne etwas zu speichern, und gibt sie bereinigt zurück.

    Pflicht ist bei Privatkunden der Nachname, bei Firmen der Firmenname (Steckbrief D7).
    Die E-Mail-Adresse ist freiwillig; ist sie angegeben, muss sie wie eine Adresse aussehen.
    check_email=False lässt die E-Mail aus – beim Bearbeiten, wenn sie sich nicht ändert.
    Gedacht auch als Vorschau für eine spätere Bestätigung (S-10).
    """
    cleaned = _clean(data)
    if cleaned.customer_type == "business" and not cleaned.company_name:
        raise CustomerError("ungueltig", "Bei einer Firma ist der Firmenname Pflicht.")
    if cleaned.customer_type == "private" and not cleaned.last_name:
        raise CustomerError("ungueltig", "Bei einem Privatkunden ist der Nachname Pflicht.")
    if check_email and cleaned.email and not EMAIL_PATTERN.match(cleaned.email):
        raise CustomerError(
            "ungueltig",
            "Die E-Mail-Adresse ist ungültig. Bitte im Format name@example.com angeben.",
        )
    return cleaned


# --- Lesen ----------------------------------------------------------------------------


def get_customer(session: Session, customer_id: int) -> Customer | None:
    """Ein Kunde nach Nummer – auch archivierte. Unbekannte Nummer: None."""
    return session.get(Customer, customer_id)


def list_customers(
    session: Session, query: str | None = None, include_archived: bool = False
) -> list[Customer]:
    """Kunden alphabetisch nach Name, ohne archivierte, außer include_archived ist gesetzt.

    query sucht in Name, PLZ, Ort, Telefon und E-Mail, ohne Rücksicht auf Groß- und
    Kleinschreibung. Mehrere Wörter müssen alle vorkommen („beispiel musterstadt“).
    """
    statement = select(Customer)
    if not include_archived:
        statement = statement.where(Customer.archived == False)  # noqa: E712
    for word in (query or "").casefold().split():
        # autoescape: % und _ im Suchwort sind normale Zeichen, keine Platzhalter.
        statement = statement.where(Customer.search_text.contains(word, autoescape=True))
    customers = session.exec(statement).all()
    return sorted(customers, key=lambda customer: (customer.name.casefold(), customer.id))


# Notizen und archivierte Kunden sieht nur, wer Kunden pflegen darf (Steckbrief D11). Die API fragt
# deshalb über diese beiden Funktionen; sees_all sagt, ob das Konto alles sehen darf.


def _read(customer: Customer, sees_all: bool) -> CustomerRead:
    """Der Kunde für die API, ohne sees_all ohne Notiz."""
    result = CustomerRead.model_validate(customer, from_attributes=True)
    if not sees_all:
        result.note = None
    return result


def read_customer(session: Session, customer_id: int, sees_all: bool) -> CustomerRead:
    """Ein Kunde für die API. Ohne sees_all gibt es archivierte Kunden nicht (nicht_gefunden)."""
    customer = require_customer(session, customer_id)
    if customer.archived and not sees_all:
        # Dieselbe Meldung wie bei einer unbekannten Nummer, damit sie nichts verrät.
        raise CustomerError("nicht_gefunden", f"Kunde {customer_id} gibt es nicht.")
    return _read(customer, sees_all)


def read_customers(
    session: Session, sees_all: bool, query: str | None = None, include_archived: bool = False
) -> list[CustomerRead]:
    """Die Kundenliste für die API. Ohne sees_all nie archivierte Kunden und ohne Notizen."""
    customers = list_customers(session, query, include_archived=include_archived and sees_all)
    return [_read(customer, sees_all) for customer in customers]


# --- Schreiben ------------------------------------------------------------------------


def create_customer(session: Session, data: CustomerInput) -> Customer:
    """Legt einen Kunden an und gibt ihn mit seiner neuen Nummer zurück.

    Legt im selben Moment jemand anderes einen Kunden an, ist die berechnete Nummer beim Speichern
    schon vergeben (IntegrityError). Dann wird mit der nächsten Nummer erneut gespeichert.
    """
    cleaned = check_customer_input(data)
    for attempt in range(1, CREATE_ATTEMPTS + 1):
        customer = Customer(id=_next_customer_id(session), name="")
        _apply(customer, cleaned)
        try:
            return _save(session, customer)
        except IntegrityError:
            session.rollback()
            if attempt == CREATE_ATTEMPTS:
                raise


def check_customer_update(
    session: Session, customer_id: int, changes: CustomerUpdate
) -> CustomerInput:
    """Wie sähe der Kunde nach der Änderung aus? Prüft alles, speichert aber nichts.

    Die E-Mail wird nur geprüft, wenn sie sich ändert. Eine früher gespeicherte ungültige
    Adresse (vor der E-Mail-Prüfung) sperrt so keine anderen Änderungen (Review PR #11, Punkt 3).
    Gedacht auch als Vorschau für eine spätere Bestätigung (S-10).
    """
    customer = require_customer(session, customer_id)
    current = CustomerInput.model_validate(customer, from_attributes=True).model_dump()
    new_values = changes.model_dump(exclude_unset=True, exclude_none=True)
    email_changed = new_values.get("email", customer.email).strip() != customer.email
    current.update(new_values)
    return check_customer_input(CustomerInput(**current), check_email=email_changed)


def update_customer(session: Session, customer_id: int, changes: CustomerUpdate) -> Customer:
    """Ändert die mitgeschickten Felder. Danach müssen die Pflichtangaben noch stimmen."""
    cleaned = check_customer_update(session, customer_id, changes)
    customer = require_customer(session, customer_id)
    _apply(customer, cleaned)
    customer.updated_at = now_utc()
    return _save(session, customer)


def archive_customer(session: Session, customer_id: int) -> Customer:
    """Blendet den Kunden aus. Seine Daten bleiben unverändert erhalten."""
    customer = require_customer(session, customer_id)
    customer.archived = True
    customer.updated_at = now_utc()
    return _save(session, customer)


def restore_customer(session: Session, customer_id: int) -> Customer:
    """Holt einen archivierten Kunden zurück in die Liste."""
    customer = require_customer(session, customer_id)
    customer.archived = False
    customer.updated_at = now_utc()
    return _save(session, customer)


def delete_customer(session: Session, customer_id: int) -> None:
    """Löscht einen Kunden endgültig.

    Nur archivierte Kunden ohne Projekte (Steckbrief D3): Sonst blieben Projekte ohne Kunden
    zurück. Auch archivierte Projekte zählen. Wie eine DSGVO-Löschung abläuft, ist noch offen.
    """
    customer = require_customer(session, customer_id)
    if not customer.archived:
        raise CustomerError(
            "nicht_archiviert",
            "Nur archivierte Kunden lassen sich löschen. Bitte erst archivieren.",
        )
    count = _count_projects(session, customer_id)
    if count:
        projects_text = "1 Projekt" if count == 1 else f"{count} Projekte"
        raise CustomerError(
            "hat_projekte",
            f"„{customer.name}“ hat noch {projects_text} (auch archivierte zählen) und lässt sich "
            "deshalb nicht löschen. Der Kunde bleibt archiviert.",
        )
    session.delete(customer)
    session.commit()


# --- Exportieren ----------------------------------------------------------------------

# Spalten der CSV-Datei: Überschrift → Wert je Kunde. Vorläufig, bis S-11 geklärt ist (D4).
EXPORT_COLUMNS = {
    "Kundennummer": lambda c: str(c.id),
    "Art": lambda c: "Firma" if c.customer_type == "business" else "Privat",
    "Name": lambda c: c.name,
    "Firma": lambda c: c.company_name,
    "Vorname": lambda c: c.first_name,
    "Nachname": lambda c: c.last_name,
    "Straße": lambda c: c.street,
    "PLZ": lambda c: c.zip,
    "Ort": lambda c: c.city,
    "Telefon": lambda c: c.phone,
    "E-Mail": lambda c: c.email,
    "Notiz": lambda c: c.note,
    "Archiviert": lambda c: "ja" if c.archived else "nein",
}

# Beginnt ein Wert mit einem dieser Zeichen, würde Excel ihn als Formel ausführen.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: str) -> str:
    """Setzt ein ' vor Werte, die Excel sonst als Formel lesen würde (z. B. „=…“)."""
    return f"'{value}" if value.startswith(_FORMULA_START) else value


def export_customers_csv(
    session: Session, include_archived: bool = False, sees_all: bool = True
) -> bytes:
    """Die Kundenliste als CSV-Datei für Excel: Semikolon, UTF-8 mit BOM (für Umlaute).

    Ohne sees_all fehlen archivierte Kunden, und die Spalte „Notiz“ bleibt leer (Steckbrief D11).
    """
    columns = dict(EXPORT_COLUMNS)
    if not sees_all:
        include_archived = False
        columns["Notiz"] = lambda c: ""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(columns.keys())
    for customer in list_customers(session, include_archived=include_archived):
        writer.writerow(_safe_cell(column(customer)) for column in columns.values())
    return buffer.getvalue().encode("utf-8-sig")
