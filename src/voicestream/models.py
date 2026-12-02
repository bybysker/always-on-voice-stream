"""Core data types shared by every stage of the pipeline.

Audio flows as int16 mono PCM at ``SAMPLE_RATE`` between sources, the VAD and
transcribers. Everything downstream of transcription is plain pydantic models
so it can be persisted to JSON and streamed to the dashboard unchanged.
"""

from __future__ import annotations

import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

SAMPLE_RATE = 16_000
"""Internal sample rate (Hz). Sources resample to this; backends resample from it."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:10]}"


# --------------------------------------------------------------------------- audio


@dataclass(slots=True)
class AudioFrame:
    """A block of captured audio from one source.

    ``t_start`` is seconds since the meeting clock started (see ``Clock``), so
    frames from different sources can be aligned in time.
    """

    source: str
    samples: np.ndarray  # int16, mono, SAMPLE_RATE
    t_start: float

    @property
    def duration(self) -> float:
        return len(self.samples) / SAMPLE_RATE

    @property
    def t_end(self) -> float:
        return self.t_start + self.duration


@dataclass(slots=True)
class Utterance:
    """A contiguous stretch of speech cut out by the VAD."""

    source: str
    samples: np.ndarray  # int16, mono, SAMPLE_RATE
    t_start: float
    t_end: float
    speech_seconds: float = 0.0

    @property
    def duration(self) -> float:
        return len(self.samples) / SAMPLE_RATE


# ---------------------------------------------------------------------- transcript


class TranscriptSegment(BaseModel):
    id: str = Field(default_factory=lambda: new_id("s_"))
    source: str
    """Capture source name, e.g. ``mic`` or ``system``."""
    speaker: str
    """Display label: ``Me`` for the mic, ``Others`` for system audio, or a diarized name."""
    text: str
    t_start: float
    t_end: float
    wall_time: datetime = Field(default_factory=utcnow)
    backend: str = ""
    confidence: float | None = None
    voice: int | None = None
    """Which voice on the meeting audio said it (1, 2…: :mod:`voicestream.voices`), ``None``: not told apart."""

    def render(self) -> str:
        return f"[{fmt_ts(self.t_start)}] {self.speaker}: {self.text}"


class ScreenNote(BaseModel):
    id: str = Field(default_factory=lambda: new_id("scr_"))
    t: float
    wall_time: datetime = Field(default_factory=utcnow)
    description: str
    image_path: str | None = None


# --------------------------------------------------------------------------- items


class ItemKind(str, Enum):
    ACTION = "action"
    DECISION = "decision"
    QUESTION = "question"
    NOTE = "note"


class ItemStatus(str, Enum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


class AgentStatus(str, Enum):
    SUGGESTED = "suggested"  # extractor thinks an agent could do this; waiting for approval
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    REJECTED = "rejected"


class AgentRun(BaseModel):
    prompt: str
    rationale: str = ""
    status: AgentStatus = AgentStatus.SUGGESTED
    explicit: bool = False
    """True when the user directly asked the assistant (wake phrase) for this."""
    started_at: datetime | None = None
    finished_at: datetime | None = None
    workspace: str | None = None
    result_summary: str | None = None
    result_files: list[str] = Field(default_factory=list)
    cost_usd: float = 0.0
    error: str | None = None


class AiPlan(BaseModel):
    """How one of your to-dos gets done with AI, written at the wrap-up: what an AI assistant can do, with a
    prompt ready to paste into it, and what only you can do (decide, send, call, sign…)."""

    who: Literal["ai", "both", "you"] = "you"
    """``ai``: an AI can do all of it from the prompt (you only review); ``both``: it prepares, you finish;
    ``you``: only you can."""
    prompt: str = ""
    """A self-contained prompt for the AI's part (it never saw the meeting); ``""`` when it is all yours."""
    you_do: str = ""
    """What only you can do, in a sentence; ``""`` when the AI can do all of it."""


class Item(BaseModel):
    """Anything worth remembering from a meeting: an action item, decision, open
    question or key note. Action items are what get pushed to task tools."""

    id: str
    kind: ItemKind
    title: str
    detail: str = ""
    owner: str | None = None
    due_text: str | None = None
    due_date: str | None = None  # ISO yyyy-mm-dd when resolvable
    priority: Literal["low", "medium", "high"] | None = None
    status: ItemStatus = ItemStatus.OPEN
    confidence: float = 0.8
    evidence: str | None = None
    """Short verbatim quote from the transcript that supports the item."""
    segment_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    revision: int = 1
    dismissed: bool = False
    agent: AgentRun | None = None
    ai_plan: AiPlan | None = None
    """For a to-do of yours: what an AI can do of it (with a prompt) and what you do, from the wrap-up."""
    pushed: dict[str, str] = Field(default_factory=dict)
    """Sink name -> external reference (URL or id) once pushed."""
    pushed_revision: dict[str, int] = Field(default_factory=dict)
    """Sink name -> item revision that was last pushed (to detect updates)."""

    def is_mine(self, user_name: str) -> bool:
        owner, me = _name_key(self.owner or ""), _name_key(user_name)
        if not owner:  # blank owners (hand-edited or imported meetings) are nobody's
            return False
        if owner in {"me", "i", "myself", "moi"}:
            return True
        if not me:
            return False
        # "Alex" is you when you're "Alex Martin"; "Alex Dupont" (a client) is not you when you're "Alex"
        return owner == me or (" " not in owner and owner == me.split()[0])

    def one_line(self) -> str:
        bits = [self.title]
        if self.owner:
            bits.append(f"@{self.owner}")
        if self.due_date or self.due_text:
            bits.append(f"due {self.due_date or self.due_text}")
        return " — ".join(bits)


def _name_key(name: str) -> str:
    """Case- and accent-insensitive form of a person's name ("Élodie " == "elodie")."""
    folded = unicodedata.normalize("NFKD", name.strip().lower())
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())


def next_item_id(kind: ItemKind, existing: set[str]) -> str:
    prefix = {"action": "A", "decision": "D", "question": "Q", "note": "N"}[kind.value]
    n = 1
    while f"{prefix}{n}" in existing:
        n += 1
    return f"{prefix}{n}"


# ------------------------------------------------------------------------- meeting


class FollowUpEmail(BaseModel):
    subject: str
    body_markdown: str
    to: list[str] = Field(default_factory=list)
    """Recipient e-mail addresses when known (otherwise left for you to fill in)."""


class Recap(BaseModel):
    """The summary you can send to the people you met (the meeting page's Summary tab, and its PDF): written
    for them, so without your notes' fields and private sections (objections, budget, competitors…).
    The to-dos, decisions and open questions in it are the meeting's items (:mod:`voicestream.exports`)."""

    overview: str = ""
    """Two or three sentences: what the meeting was for and where things stand."""
    discussed: list[str] = Field(default_factory=list)
    """What was discussed, a point each."""
    next_steps: list[str] = Field(default_factory=list)
    """What happens next, as agreed: milestones, meetings, decisions to come (the to-dos are the items)."""
    hidden: list[str] = Field(default_factory=list)
    """The items you left out of it (ids): kept when the notes are written again."""
    edited: bool = False
    """You changed its text (writing the notes again replaces it, so the page asks first)."""
    from_notes: bool = False
    """Made from the meeting's notes (it was summarized before these summaries existed), not by Claude."""


class ReviewDecision(BaseModel):
    """What you decided, at the end of the meeting, about the to-dos waiting for a tool that asks first
    (``review = true``): the approved ones are sent, the rejected ones never are."""

    approved: list[str] = Field(default_factory=list)
    rejected: list[str] = Field(default_factory=list)


class PersonInfo(BaseModel):
    """How a name came to be among a meeting's :attr:`Meeting.participants` (see :mod:`.brain.people`).

    A name with none of these set — or with no entry at all, as in meetings saved before this
    existed — came from Claude."""

    heard: bool = False
    """You addressed them by name ("Sam, can you…", "Merci Julie")."""
    strong: bool = False
    """…in a way that leaves little doubt (a greeting, a question put to them): kept even when
    Claude's final notes don't list them."""
    model: bool = False
    """Claude listed them."""
    you: bool = False
    """You added them by hand."""

    def confirmed(self) -> bool:
        """Claude or you agree: not just a guess from how you spoke."""
        return self.model or self.you or not self.heard


MeetingKind = Literal["client", "prospect", "partner", "internal", "other"]
"""What a meeting was, for your CRM: with a ``client`` of your business, a ``prospect`` (a sales
conversation), a ``partner`` (a supplier, a freelancer, any outside organization that buys nothing),
``internal`` (your own team only) or ``other`` (personal, another activity, a video…)."""
SalesStep = Literal["none", "first_call", "discovery", "proposal", "won", "lost"]
"""Where the deal stood after the meeting: a ``first_call`` to qualify (a call-back), a ``discovery``
meeting to learn the need, a ``proposal`` presented or negotiated, ``won`` (they said yes), ``lost``
(they said no); ``none``: not a sales step (a client's project meeting, a follow-up)."""


class ClientContact(BaseModel):
    """Someone from the client's side who took part, with what the meeting said about them."""

    name: str
    email: str = ""
    role: str = ""


class Classification(BaseModel):
    """Who a meeting was with, for your CRM: written by Claude at the wrap-up, correctable by you.

    Only ``client`` and ``prospect`` meetings carry a company, contacts and a sales step; the others
    leave them empty. What was said about the deal (budget, main doubt…) is in the meeting's AI fields
    (``Meeting.fields``). A CRM sink acts only on the kinds it is set for, and only when Claude is sure
    enough (``confidence``) or you said so (``by_you``)."""

    kind: MeetingKind = "other"
    confidence: float = 0.0
    company: str = ""
    """The client's or prospect's organization as named in the meeting ('' if it wasn't)."""
    company_ref: str = ""
    """The CRM record you picked for that company (``"twenty:companies/<id>"``): a CRM uses it as it is,
    without looking the name up. ``''`` when you typed the name, or Claude found it."""
    contacts: list[ClientContact] = Field(default_factory=list)
    step: SalesStep = "none"
    proposal_item: str = ""
    """The to-do that sends the proposal or quote (``"A2"``): done, it moves the deal to the proposal stage."""
    followup_items: list[str] = Field(default_factory=list)
    """To-dos that only chase the prospect for an answer on a proposal (a CRM's own follow-ups may cover them)."""
    reason: str = ""
    """Why Claude chose this kind, in a sentence."""
    by_you: bool = False
    """You set it in the app: a summary written again keeps your kind and company."""

    @property
    def is_business(self) -> bool:
        """A meeting with a client or a prospect."""
        return self.kind in ("client", "prospect")

    def set_by_you(self, kind: str, company: str, company_ref: str = "") -> Classification:
        """This classification with the kind and company you gave (a spelling you fix keeps its contacts and
        facts), and the CRM record you picked for it, if you did; any other kind than client or prospect has
        no company, contacts or deal facts."""
        if kind not in ("client", "prospect"):
            return Classification(kind=kind, confidence=1.0, reason=self.reason, by_you=True)  # type: ignore[arg-type]
        facts = self.model_dump() if self.is_business else {}  # its contacts, step and to-dos
        return Classification(**{**facts, "kind": kind, "company": " ".join(company.split())[:160],
                                 "company_ref": company_ref.strip()[:200], "confidence": 1.0, "by_you": True})


CrmNoticeCode = Literal["no_company", "company_not_found", "company_ambiguous"]


class CrmNotice(BaseModel):
    """Why a CRM filed nothing for a client or prospect meeting, for its page to say (not only the log)."""

    code: CrmNoticeCode
    company: str = ""


class Meeting(BaseModel):
    # microseconds: back-to-back meetings (always-on mode) can start within the same second, and
    # sinks key their refs and idempotency ids on this
    id: str = Field(default_factory=lambda: utcnow().strftime("%Y%m%d-%H%M%S-%f"))
    title: str | None = None
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: datetime | None = None
    participants: list[str] = Field(default_factory=list)
    """The people you met (you excepted): what the notes, the follow-up e-mail and your tools use."""
    people: dict[str, PersonInfo] = Field(default_factory=dict)
    """Participant name -> where it came from. The transcript keeps its raw speaker labels ("Others");
    the windows and notes put a name on them from here."""
    people_removed: list[str] = Field(default_factory=list)
    voices: dict[str, str] = Field(default_factory=dict)
    """The names given to the voices heard on the meeting audio (``{"2": "Julie"}``, keyed by voice number): by you,
    or by Claude at the wrap-up. Two voices may share a name (the same person, heard as two)."""
    voices_named_by_you: list[str] = Field(default_factory=list)
    """The voices you named (Claude's wrap-up never renames those)."""
    """Names you took out of :attr:`participants`: never added back to this meeting, by hearing them or by Claude."""
    segments: list[TranscriptSegment] = Field(default_factory=list)
    screen_notes: list[ScreenNote] = Field(default_factory=list)
    items: dict[str, Item] = Field(default_factory=dict)
    language: str | None = None
    """ISO-639-1 code of the meeting's main language (e.g. ``fr``), detected at wrap-up."""
    tldr: str | None = None
    notes_body: str | None = None
    """Model-written notes sections (the full notes are re-rendered from these + items)."""
    followup_email: FollowUpEmail | None = None
    """Ready-to-send recap for the other participants (sinks may create it as a draft)."""
    classification: Classification | None = None
    """Who the meeting was with, for your CRM (client, prospect…): set at the wrap-up, or by you."""
    crm_notices: dict[str, CrmNotice] = Field(default_factory=dict)
    """Per CRM (sink name): why the meeting is not filed there although it was sent (a company it doesn't
    have, or two of that name). Cleared once it is filed."""
    recap: Recap | None = None
    """The summary to send them as a PDF; ``None``: written before it existed (or without Claude)."""
    template: str | None = None
    """The notes template the notes were written with (:mod:`.brain.templates`); ``None``: basic notes."""
    template_choice: str | None = None
    """The template you picked on the meeting's page (``auto``: Claude picks); ``None``: the setting's."""
    fields: dict[str, str] = Field(default_factory=dict)
    """AI fields: name -> the meeting's answer in a few words (``""``: the meeting didn't say), in order."""
    summary_markdown: str | None = None
    notes_ref: dict[str, str] = Field(default_factory=dict)
    review: dict[str, ReviewDecision] = Field(default_factory=dict)
    """Sink name -> your decisions on its to-do list (sinks with ``review = true`` only)."""
    short_clip: bool = False
    """Too little speech to be a meeting (see ``always_on.short_clip_speech_s``): kept, not summarized or sent."""
    interrupted: bool = False
    """Its recording was cut off (a crash, a force quit, a power cut) before the wrap-up: ended afterwards
    at the last words heard, with basic notes and nothing sent (see ``app.meetings.finish_interrupted``)."""

    def items_of(self, kind: ItemKind, include_dismissed: bool = False) -> list[Item]:
        return [
            i
            for i in self.items.values()
            if i.kind == kind and (include_dismissed or not i.dismissed)
        ]

    def transcript_text(self, since: float | None = None) -> str:
        return "\n".join(s.render() for s in self.segments if since is None or s.t_end >= since)

    def speech_seconds(self) -> float:
        return sum(max(0.0, s.t_end - s.t_start) for s in self.segments)


# -------------------------------------------------------------------------- events


class Event(BaseModel):
    """Envelope published on the in-process bus and streamed to the dashboard."""

    type: str
    data: dict[str, Any] = Field(default_factory=dict)
    ts: datetime = Field(default_factory=utcnow)


def fmt_ts(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
