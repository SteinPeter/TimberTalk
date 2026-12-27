# Die Logik des Features „Spracheingabe und Chat“ (F17) als einfache Funktionen: Gespräche je Konto
# speichern, Eingaben an den Agenten geben, Aktionskarten bestätigen oder verwerfen, Name des
# Assistenten. Was ein Satz bedeutet, entscheidet nicht diese Datei, sondern der Agent – bis AP-4.4
# ist das placeholder.py.
#
# Fehler: ValueError „die Angabe passt nicht“, LookupError „gibt es nicht“, CardClosedError „die
# Karte ist schon entschieden“, PermissionError „fehlendes Recht“. Alle mit deutschem Satz.

import uuid
from datetime import UTC, datetime

from sqlmodel import Session, col, select, update

from timbertalk.features.accounts import service as accounts
from timbertalk.features.accounts.models import Account
from timbertalk.features.agent import placeholder as agent
from timbertalk.features.agent import prompts
from timbertalk.features.agent.models import (
    CARD_DONE,
    CARD_OPEN,
    CARD_REJECTED,
    MAX_TEXT,
    AgentSetting,
    AgentState,
    Antwort,
    ChatMessage,
    ConfirmOut,
    Conversation,
    Kontext,
    MessageInfo,
    MessageOut,
    TranscribeOut,
)

NAME_KEY = "name"
MAX_NAME = 30
HISTORY_LIMIT = 100  # so viele Zeilen zeigt der Chat höchstens
BOOK_PERMISSION = "bookings.create"
NO_PERMISSION = "Dafür fehlt Ihnen das Recht „Material und Fahrten buchen“."


class CardClosedError(ValueError):
    """Die Karte gibt es nicht (für dieses Konto) oder sie ist schon entschieden."""


# --- Name des Assistenten ---------------------------------------------------------


def get_name(session: Session) -> str:
    stored = session.get(AgentSetting, NAME_KEY)
    return stored.value if stored else prompts.DEFAULT_NAME


def save_name(session: Session, name: str) -> str:
    """Speichert den Namen für den ganzen Betrieb."""
    name = " ".join(name.split())
    if not name or len(name) > MAX_NAME:
        raise ValueError(f"Der Name braucht 1 bis {MAX_NAME} Zeichen.")
    stored = session.get(AgentSetting, NAME_KEY) or AgentSetting(key=NAME_KEY, value=name)
    stored.value = name
    session.add(stored)
    session.commit()
    return name


# --- Gespräch ---------------------------------------------------------------------


def get_state(session: Session, account: Account) -> AgentState:
    """Begrüßung und das letzte Gespräch des Kontos – auf jedem Gerät dasselbe (OP-45)."""
    name = get_name(session)
    conversation = session.exec(
        select(Conversation)
        .where(Conversation.account_id == account.id)
        .order_by(col(Conversation.updated_at).desc())
    ).first()
    rows = []
    if conversation:
        rows = session.exec(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation.id)
            .order_by(col(ChatMessage.id).desc())
            .limit(HISTORY_LIMIT)
        ).all()
    return AgentState(
        name=name,
        begruessung=prompts.greeting(name),
        beispiele=prompts.EXAMPLES,
        hinweis=agent.NOTICE,
        gespraech_id=conversation.id if conversation else None,
        nachrichten=[
            MessageInfo(
                id=row.id,
                von_mir=row.from_user,
                text=row.text,
                art=row.kind,
                optionen=row.options,
                aenderungen=row.changes,
                karte=row.card_state,
            )
            for row in reversed(rows)
        ],
    )


def transcribe(audio: bytes) -> TranscribeOut:
    """Macht aus einer Aufnahme Text. Die Aufnahme wird nicht gespeichert."""
    if not audio:
        raise ValueError("Die Aufnahme ist leer.")
    text, notice = agent.transcribe(audio)
    return TranscribeOut(text=text, modus=agent.MODE, hinweis=notice)


def send_message(
    session: Session,
    account: Account,
    modul: str,
    text: str | None,
    audio: bytes | None,
    kontext: Kontext | None,
    conversation_id: str | None,
) -> MessageOut:
    """Nimmt eine Eingabe an, fragt den Agenten und speichert beides (S-17, message).

    Ohne conversation_id beginnt ein neues Gespräch.
    """
    said = (text or "").strip()
    if not said and audio:
        said = transcribe(audio).text
    if not said:
        raise ValueError("Bitte etwas sagen oder schreiben.")

    if conversation_id is None:
        conversation = Conversation(
            id=uuid.uuid4().hex, account_id=account.id, updated_at=datetime.now(UTC)
        )
        # Zuerst das Gespräch, damit die Nachrichten darauf verweisen können.
        session.add(conversation)
        session.flush()
    else:
        conversation = session.get(Conversation, conversation_id)
        if conversation is None or conversation.account_id != account.id:
            raise LookupError("Dieses Gespräch gibt es nicht.")

    if modul == "B":
        answer = agent.Reply("fehler", "Das CAD-Modul ist hier noch nicht angeschlossen.")
    elif not accounts.has_permission(session, account, BOOK_PERMISSION):
        answer = agent.Reply("info", NO_PERMISSION)
    else:
        project_id = kontext.projekt_id if kontext else None
        answer = agent.reply(session, said, project_id, conversation.pending)

    conversation.pending = answer.pending
    session.add(conversation)
    _add_message(session, conversation, from_user=True, text=said)
    row = _add_message(session, conversation, from_user=False, text=answer.text)
    row.kind = answer.art
    row.options = answer.options
    if answer.art == "entwurf":
        row.card_state = CARD_OPEN
        row.changes = answer.changes
        row.tool = answer.tool
        row.args = answer.args
    session.commit()
    session.refresh(row)
    is_card = row.card_state is not None
    return MessageOut(
        erkannter_text=said,
        antwort=Antwort(
            art=row.kind,
            text=row.text,
            entwurf_id=row.id if is_card else None,
            optionen=row.options,
            needs_confirmation=is_card,
            aenderungen=row.changes,
        ),
        gespraech_id=conversation.id,
        modus=agent.MODE,
    )


def _add_message(
    session: Session, conversation: Conversation, *, from_user: bool, text: str
) -> ChatMessage:
    """Legt eine Zeile in die Sitzung (ohne commit) und merkt, wann zuletzt gesprochen wurde."""
    now = datetime.now(UTC)
    row = ChatMessage(
        conversation_id=conversation.id, from_user=from_user, text=text[:MAX_TEXT], created_at=now
    )
    session.add(row)
    session.flush()  # damit die Reihenfolge der Nummern stimmt
    conversation.updated_at = now
    return row


# --- Aktionskarten ----------------------------------------------------------------


def decide_card(
    session: Session,
    account: Account,
    card_id: int,
    confirmed: bool,
    conversation_id: str | None = None,
) -> ConfirmOut:
    """Bestätigt oder verwirft eine Karte (S-17, confirm). Nur eigene, noch offene Karten."""
    card = session.get(ChatMessage, card_id)
    conversation = session.get(Conversation, card.conversation_id) if card else None
    if (
        card is None
        or conversation.account_id != account.id
        or conversation_id not in (None, conversation.id)
    ):
        raise CardClosedError("Diese Karte gibt es nicht.")
    if confirmed and not accounts.has_permission(session, account, BOOK_PERMISSION):
        raise PermissionError(NO_PERMISSION)
    tool, args = card.tool, card.args

    # In einem Schritt „ist sie noch offen?“ prüfen und sie schließen. So bucht auch ein doppelter
    # Tipp – oder Handy und PC gleichzeitig – nur einmal.
    closed = session.exec(
        update(ChatMessage)
        .where(col(ChatMessage.id) == card_id, col(ChatMessage.card_state) == CARD_OPEN)
        .values(card_state=CARD_DONE if confirmed else CARD_REJECTED)
    )
    if closed.rowcount != 1:
        session.rollback()
        raise CardClosedError("Diese Karte ist schon erledigt.")

    if confirmed:
        try:
            # Bucht und speichert – zusammen mit dem neuen Zustand der Karte.
            text = agent.execute(session, tool, args)
        except (ValueError, LookupError) as error:
            session.rollback()  # nichts gebucht, die Karte bleibt offen
            return ConfirmOut(status="fehler", text=str(error))
    else:
        text = "Verworfen. Es wurde nichts gebucht."

    _add_message(session, conversation, from_user=False, text=text)
    session.add(conversation)
    session.commit()
    return ConfirmOut(status=CARD_DONE if confirmed else CARD_REJECTED, text=text)
