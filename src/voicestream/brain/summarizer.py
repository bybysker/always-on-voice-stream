"""End-of-meeting consolidation: a stronger-model pass over the whole meeting, in parts, so that one part
that fails never costs the others:

    transcript ─┬─ the notes (WireSummary) ───────────────┐
                └─ the item review (WireReview) ─ applied ┴─ the to-do plans (WireTodoPlans,
                                                             ``brain.todo_prompts``)

The notes and the review are asked for side by side; each part's schema stays small enough for the API to
compile (:mod:`.schema`)."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime
from typing import TypeVar

from .. import known_people
from ..config import Config
from ..models import AiPlan, Classification, FollowUpEmail, Item, ItemKind, ItemStatus, Meeting, Recap, fmt_ts, utcnow
from ..models import _name_key as name_key
from ..transcribe.echo import words
from .llm import LLM, Block, LLMError, text_block
from .people import finalize, name_voice, other_side, speaker_label, voice_labels
from .prompts import SUMMARY_SYSTEM, business_context, meeting_context, render_items, render_screen, render_segment
from .schema import (
    WireReview,
    WireSummary,
    WireTodoPlan,
    WireTodoPlans,
    wire_new_to_item,
    wire_to_classification,
    wire_update_to_update,
)
from .templates import GENERAL, Template, choose, fields_for, prompt_block
from .tracker import ExtractionResult, ItemTracker

log = logging.getLogger(__name__)

MAX_SUMMARY_CHARS = 600_000  # ~150k tokens


def full_transcript(meeting: Meeting, others_label: str = "Others") -> str:
    """The whole meeting as the summary reads it. With one other person in the meeting, the meeting
    audio's lines carry their name instead of ``others_label`` (the stored transcript keeps the label)."""
    other, voices = other_side(meeting, sure=True), voice_labels(meeting)
    events = [(s.t_start, render_segment(i, s, speaker_label(s, other, others_label, voices)))
              for i, s in enumerate(meeting.segments)]
    events += [(n.t, render_screen(n)) for n in meeting.screen_notes]
    events.sort(key=lambda e: e[0])
    text = "\n".join(t for _, t in events)
    if len(text) > MAX_SUMMARY_CHARS:
        head = text[: MAX_SUMMARY_CHARS // 4]
        tail = text[-(MAX_SUMMARY_CHARS * 3 // 4) :]
        text = head + "\n[… middle of a very long meeting omitted …]\n" + tail
    return text


async def summarize(
    cfg: Config,
    meeting: Meeting,
    tracker: ItemTracker,
    llm: LLM | None,
    today: date | None = None,
    budget_ok: bool = True,
) -> str:
    """Consolidate items and set ``meeting.summary_markdown``. Returns the notes markdown."""
    today = today or date.today()
    if llm is not None and budget_ok and meeting.segments:
        others = cfg.capture.system.label
        other = other_side(meeting, sure=True)
        named = (f"\nThe other side of the meeting ('{others}' lines) is {other}: their lines carry that name."
                 if other and voice_labels(meeting) is None else "")
        template, templates = choose(cfg.brain, meeting.template_choice)
        transcript = text_block(f"<transcript>\n{full_transcript(meeting, others)}\n</transcript>", cache=True)
        context = text_block(
            meeting_context(meeting, cfg.user_name, today, cfg.brain.attendees, cfg.brain.language)
            + named
            + (f"\n{business}" if (business := business_context(cfg.brain.business)) else "")
            + f"\n\n{prompt_block(template, templates, cfg.brain)}"
            + f"\n\nItems captured live:\n{render_items([i for i in meeting.items.values() if not i.dismissed])}"
        )
        summary, review = await asyncio.gather(
            _ask(cfg, llm, WireSummary, [transcript, context, text_block(SUMMARY_PART)],
                 max_tokens=12000),  # the notes, the follow-up email and the summary to send
            _ask(cfg, llm, WireReview, [transcript, context, text_block(REVIEW_PART)], max_tokens=8000),
        )
        if isinstance(summary, LLMError):
            log.warning("summary failed (%s); writing basic notes", summary)
        if isinstance(review, LLMError) and str(review) != str(summary):  # one problem, one warning
            log.warning("item review failed (%s); the live items are kept as they are", review)
        if not isinstance(review, LLMError):
            apply_review(cfg, meeting, tracker, review)
        if not isinstance(summary, LLMError):
            apply_summary(cfg, meeting, summary, template or templates.get(summary.template.strip()) or templates[GENERAL])
            if cfg.brain.todo_prompts:
                await plan_todos(cfg, meeting, llm, transcript, today)
    if not meeting.language:  # no model summary (offline, over budget, failed): still French notes for a French meeting
        meeting.language = detect_language(" ".join(s.text for s in meeting.segments))
    return rerender(meeting, cfg.user_name)


SUMMARY_PART = ("This request is only for the notes: title, tldr, template, notes_markdown, fields, speakers, language, "
                "the follow-up email, the summary to send (recap_*) and the classification. The live items are "
                "reviewed in another request.")
REVIEW_PART = ("This request is only for the review of the items captured live: updates, missing_items and "
               "participants. The notes are written in another request.")

W = TypeVar("W", WireSummary, WireReview)


async def _ask(cfg: Config, llm: LLM, schema: type[W], content: list[Block], max_tokens: int) -> W | LLMError:
    """One part of the wrap-up; its failure comes back as a value, so that the other part still counts."""
    try:
        return await llm.structured(model=cfg.brain.summary_model, system=SUMMARY_SYSTEM, content=content,
                                    schema=schema, max_tokens=max_tokens, effort=cfg.brain.summary_effort)
    except LLMError as exc:
        return exc


def apply_review(cfg: Config, meeting: Meeting, tracker: ItemTracker, wire: WireReview) -> None:
    """The live items, corrected and completed by the whole meeting, and who took part."""
    tracker.apply(
        ExtractionResult(
            # found after the fact: never a live voice command that may auto-run an agent
            new_items=[wire_new_to_item(i).model_copy(update={"explicit_request": False}) for i in wire.missing_items],
            updates=[wire_update_to_update(u) for u in wire.updates],
        ),
        {i: s.id for i, s in enumerate(meeting.segments)},
    )
    if wire.participants:
        # the whole meeting tells who took part better than the live pass, which may have kept
        # someone who was only mentioned (and sinks like HubSpot file the notes on these people);
        # names you added, or known ones you clearly spoke to, stay (brain.people.finalize)
        known = [*cfg.brain.attendees, *known_people.known_before(cfg.data_path, meeting.id)]
        finalize(meeting, wire.participants, cfg.user_name, known)
        tracker.publish_people()


def apply_summary(cfg: Config, meeting: Meeting, wire: WireSummary, used: Template) -> None:
    """The notes and what goes with them. ``used``: the template you chose, else the one Claude picked (one
    that doesn't exist: the general one). After :func:`apply_review`: the classification's to-dos are the
    reviewed ones."""
    for sp in wire.speakers:
        # "Speaker 2" → voice 2: a voice you named keeps your name (name_voice), one already named keeps it
        number = re.fullmatch(r"\s*speaker\s+(\d+)\s*", sp.speaker, flags=re.IGNORECASE)
        if number and sp.name.strip() and number.group(1) not in meeting.voices:
            name_voice(meeting, int(number.group(1)), sp.name, by_you=False)
    meeting.template = used.id
    answers = {f.name.strip().casefold(): " ".join(f.value.split())[:300] for f in wire.fields}
    meeting.fields = {f.name: answers.get(f.name.casefold(), "") for f in fields_for(used, cfg.brain)}
    if wire.title.strip():
        meeting.title = wire.title.strip()[:120]
    meeting.tldr = wire.tldr.strip() or None
    meeting.notes_body = wire.notes_markdown.strip() or None
    if cfg.brain.language == "auto":  # a forced language stays, whatever was spoken
        meeting.language = (wire.language or "").strip().lower()[:5] or meeting.language
    if wire.followup_subject.strip() and wire.followup_body.strip():
        meeting.followup_email = FollowUpEmail(
            subject=wire.followup_subject.strip()[:200], body_markdown=wire.followup_body.strip()
        )
    # written again: Claude's text replaces yours (the page asks first), the items you left out stay out
    meeting.recap = Recap(
        overview=" ".join(wire.recap_overview.split())[:1200],
        discussed=recap_points(wire.recap_discussed),
        next_steps=recap_points(wire.recap_next_steps),
        hidden=meeting.recap.hidden if meeting.recap else [],
    )
    actions = [i.id for i in meeting.items_of(ItemKind.ACTION)]
    meeting.classification = keep_yours(meeting.classification, wire_to_classification(wire.classification, actions))


MAX_PROMPT_CHARS = 4000
PLAN_TOKENS_PER_TODO = 1200  # a prompt of up to MAX_PROMPT_CHARS, its "you do" line and the JSON around them


def open_todos(meeting: Meeting, user_name: str) -> list[Item]:
    """The to-dos a plan is for: open, not dismissed, and the user's (see :func:`is_yours`)."""
    return [i for i in meeting.items_of(ItemKind.ACTION)
            if not i.dismissed and i.status == ItemStatus.OPEN and is_yours(i, user_name)]


def render_todos(todos: list[Item]) -> str:
    lines = []
    for i in todos:
        extra = [f"owner: {i.owner}" if i.owner else "", f"due: {i.due_text}" if i.due_text else "",
                 " ".join(i.detail.split())[:300] if i.detail else ""]
        lines.append(f"- {i.id}: {i.title}" + "".join(f" — {x}" for x in extra if x))
    return "\n".join(lines)


async def plan_todos(cfg: Config, meeting: Meeting, llm: LLM, transcript: Block, today: date) -> None:
    """The second request of the wrap-up: a plan per open to-do of the user's (:class:`AiPlan`). It reuses the
    summary's system prompt and transcript block, so the prompt cache serves them. It never touches the
    notes: when it fails, the to-dos just have no plan, and the warning says why."""
    todos = open_todos(meeting, cfg.user_name)
    if not todos:
        return
    request = (
        meeting_context(meeting, cfg.user_name, today, cfg.brain.attendees, cfg.brain.language)
        + (f"\n{business}" if (business := business_context(cfg.brain.business)) else "")
        + "\n\nThis request is only for the to-do plans (TO-DO PLANS in your instructions): the notes are written. "
        + f"Write the prompts in the meeting's language ({meeting.language or 'the language spoken'}). "
        + f"One plan per to-do below, by its id:\n{render_todos(todos)}"
    )
    try:
        wire = await llm.structured(
            model=cfg.brain.summary_model,
            system=SUMMARY_SYSTEM,
            content=[transcript, text_block(request)],
            schema=WireTodoPlans,
            max_tokens=min(16000, 1000 + PLAN_TOKENS_PER_TODO * len(todos)),
            effort=cfg.brain.summary_effort,
        )
    except LLMError as exc:
        log.warning("to-do plans failed (%s); the notes are kept, the to-dos have no plan", exc)
        return
    apply_plans(meeting, wire.plans, cfg.user_name)


def is_yours(item: Item, user_name: str) -> bool:
    """A to-do the user does or hands to an AI: theirs, the Assistant's, or nobody's (not another participant's)."""
    return not (item.owner or "").strip() or item.is_mine(user_name) or name_key(item.owner or "") == "assistant"


def apply_plans(meeting: Meeting, plans: list[WireTodoPlan], user_name: str) -> None:
    """Each open to-do of yours that Claude planned gets its :class:`AiPlan` (found by id, or by title for one
    it added at the wrap-up). A to-do already in your tools is updated there too: its task carries the plan."""
    titles = {name_key(i.title): i for i in meeting.items_of(ItemKind.ACTION)}
    for w in plans:
        item = meeting.items.get(w.item.strip()) or titles.get(name_key(w.item))
        if item is None or item.kind != ItemKind.ACTION or item.dismissed or item.status != ItemStatus.OPEN:
            continue
        if not is_yours(item, user_name):
            continue
        prompt = w.prompt.strip()[:MAX_PROMPT_CHARS] if w.who != "you" else ""
        who = w.who if prompt else "you"  # an AI part with no prompt to give it is no AI part
        plan = AiPlan(who=who, prompt=prompt, you_do=" ".join(w.you_do.split())[:400] if who != "ai" else "")
        if item.ai_plan != plan:
            item.ai_plan = plan
            if item.pushed:  # synced like any edit: the task's body changes
                item.revision += 1
                item.updated_at = utcnow()


def keep_yours(previous: Classification | None, new: Classification) -> Classification:
    """A summary written again keeps the kind and company you set in the app (and your contacts when it
    found none); the sales step and the deal's to-dos are the new reading's."""
    if previous is None or not previous.by_you:
        return new
    contacts = new.contacts if new.contacts else previous.contacts
    if previous.company and new.company and name_key(new.company) != name_key(previous.company):
        contacts = previous.contacts  # the people Claude found work somewhere else than where you said
    business = previous.kind in ("client", "prospect")
    return new.model_copy(update={
        "kind": previous.kind, "company": previous.company, "company_ref": previous.company_ref,
        "confidence": 1.0, "by_you": True,
        "contacts": contacts if business else [],
        **({} if business else {"step": "none", "proposal_item": "", "followup_items": []}),
    })
MAX_RECAP_POINTS = 30


def recap_points(points: list[str]) -> list[str]:
    """A summary's points as one line each: blank ones dropped, a bullet the model typed taken off."""
    out = []
    for p in points:
        line = " ".join(p.split()).lstrip("-*•· ").strip()
        if line:
            out.append(line[:400])
    return out[:MAX_RECAP_POINTS]


def is_short_clip(cfg: Config, meeting: Meeting) -> bool:
    """Too little speech to be a meeting (``always_on.short_clip_speech_s`` / ``short_clip_lines``):
    listening all day, a line from a video or a word with a colleague opens a "meeting" too, and it
    isn't worth a summary-model call or notes in every tool."""
    ao = cfg.always_on
    return meeting.speech_seconds() < ao.short_clip_speech_s and len(meeting.segments) < ao.short_clip_lines


def known_language(cfg: Config) -> str | None:
    """The meeting language when the config fixes it (``brain.language``, else ``transcription.language``)."""
    for lang in (cfg.brain.language, cfg.transcription.language):
        if lang and lang.lower() != "auto":
            return lang.lower()[:5]
    return None


_STOPWORDS = {
    "fr": {"le", "la", "les", "un", "une", "des", "et", "est", "je", "tu", "nous", "vous", "on", "que", "qui",
           "pas", "pour", "dans", "avec", "sur", "ce", "c'est", "il", "elle", "du", "de", "au", "mais", "oui"},
    "en": {"the", "a", "an", "and", "is", "are", "i", "you", "we", "they", "that", "this", "to", "of", "in",
           "for", "with", "on", "it", "not", "be", "will", "can", "but", "yes", "so", "have", "do"},
}  # fmt: skip


def detect_language(text: str) -> str | None:
    """French or English by stop-word counts (enough to label the notes); ``None`` when unclear."""
    ws = words(text)
    counts = {lang: sum(w in stop for w in ws) for lang, stop in _STOPWORDS.items()}
    best = max(counts, key=lambda k: counts[k])
    other = min(counts.values())
    return best if counts[best] >= 3 and counts[best] > 1.5 * other else None


def rerender(meeting: Meeting, user_name: str) -> str:
    """Rebuild the notes from the stored summary parts + current items (e.g. after a late agent result)."""
    meeting.summary_markdown = render_notes(meeting, meeting.tldr or "", meeting.notes_body or "", user_name)
    return meeting.summary_markdown


_LABELS = {
    "en": {
        "meeting": "Meeting", "recorded": "recorded", "with": "with", "actions": "Action items",
        "decisions": "Decisions", "questions": "Open questions", "notes": "Notes",
        "agents": "Work done by agents during the meeting", "due": "due", "agent": "agent",
        "fields": "At a glance",
    },
    "fr": {
        "meeting": "Réunion", "recorded": "enregistrées", "with": "avec", "actions": "Actions",
        "decisions": "Décisions", "questions": "Questions ouvertes", "notes": "Notes",
        "agents": "Travail réalisé par les agents pendant la réunion", "due": "échéance", "agent": "agent",
        "fields": "En bref",
    },
}  # fmt: skip
_FR_DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_FR_MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
              "octobre", "novembre", "décembre"]  # fmt: skip


_FR_HEADINGS = {"summary": "Résumé", "key points": "Points clés", "decisions": "Décisions",
                "open questions": "Questions ouvertes", "notes": "Notes"}  # fmt: skip


def _localize_headings(body: str, lang: str) -> str:
    """The model sometimes keeps the prompt's English section names in French notes."""
    if lang != "fr":
        return body
    out = []
    for line in body.split("\n"):
        if line.startswith("#") and (name := line.lstrip("#").strip().lower()) in _FR_HEADINGS:
            line = f"{line[: len(line) - len(line.lstrip('#'))]} {_FR_HEADINGS[name]}"
        out.append(line)
    return "\n".join(out)


def _lang(meeting: Meeting) -> str:
    return "fr" if (meeting.language or "").startswith("fr") else "en"


def _long_date(dt: datetime, lang: str) -> str:
    if lang == "fr":  # independent of the OS locale
        return f"{_FR_DAYS[dt.weekday()]} {dt.day} {_FR_MONTHS[dt.month - 1]} {dt.year}, {dt:%H:%M}"
    return f"{dt:%A %d %B %Y, %H:%M}"


def render_notes(meeting: Meeting, tldr: str, body: str, user_name: str) -> str:
    lang = _lang(meeting)
    t = _LABELS[lang]
    started = meeting.started_at.astimezone()
    title = meeting.title or f"{t['meeting']} {started:%Y-%m-%d %H:%M}"
    dur = meeting.segments[-1].t_end if meeting.segments else 0.0
    lines = [f"# {title}", ""]
    meta = f"*{_long_date(started, lang)}* · {fmt_ts(dur)} {t['recorded']}"
    if meeting.participants:
        meta += f" · {t['with']} {', '.join(meeting.participants)}"
    lines += [meta, ""]
    if (line := classification_line(meeting)) is not None:
        lines += [line, ""]
    if tldr:
        lines += [f"> {tldr}", ""]
    answered = [(name, value) for name, value in meeting.fields.items() if value.strip()]
    if answered:
        lines += [f"## {t['fields']}", ""] + [f"- **{name}:** {value}" for name, value in answered] + [""]

    actions = [i for i in meeting.items_of(ItemKind.ACTION) if i.status != ItemStatus.CANCELLED]
    if actions:
        lines += [f"## {t['actions']}", ""]
        mine = [i for i in actions if i.is_mine(user_name)]
        others = [i for i in actions if not i.is_mine(user_name)]
        for it in mine + others:
            lines.append(_action_line(it, t))
        lines.append("")

    if body:
        lines += [_localize_headings(body, lang), ""]
    else:
        for kind, key in ((ItemKind.DECISION, "decisions"), (ItemKind.QUESTION, "questions"), (ItemKind.NOTE, "notes")):
            its = meeting.items_of(kind)
            if its:
                lines += [f"## {t[key]}", ""] + [f"- {i.title}" for i in its] + [""]

    agent_items = [i for i in meeting.items.values() if i.agent and i.agent.result_summary]
    if agent_items:
        lines += [f"## {t['agents']}", ""]
        for it in agent_items:
            assert it.agent is not None
            lines.append(f"### {it.id}: {it.title}")
            lines.append("")
            lines.append(it.agent.result_summary or "")
            if it.agent.result_files:
                lines.append("")
                lines += [f"- `{f}`" for f in it.agent.result_files]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


KIND_LABELS = {
    "en": {"client": "Client meeting", "prospect": "Prospect", "partner": "Partner", "internal": "Internal",
           "other": "Other"},
    "fr": {"client": "Rendez-vous client", "prospect": "Prospect", "partner": "Partenaire", "internal": "Interne",
           "other": "Autre"},
}  # fmt: skip
STEP_LABELS = {
    "en": {"first_call": "first call", "discovery": "discovery", "proposal": "proposal", "won": "won", "lost": "lost"},
    "fr": {"first_call": "premier appel", "discovery": "découverte", "proposal": "proposition", "won": "gagné",
           "lost": "perdu"},
}  # fmt: skip


def classification_line(meeting: Meeting) -> str | None:
    """``**Prospect** · GAIA · discovery`` under the notes' title: only for a client or prospect meeting (the
    others aren't worth a line in every tool)."""
    c = meeting.classification
    if c is None or not c.is_business:
        return None
    lang = _lang(meeting)
    bits = [f"**{KIND_LABELS[lang][c.kind]}**", c.company, STEP_LABELS[lang].get(c.step, "")]
    return " · ".join(b for b in bits if b)


def _action_line(it: Item, t: dict[str, str] = _LABELS["en"]) -> str:
    box = "x" if it.status == ItemStatus.DONE else " "
    bits = [f"- [{box}] **{it.title}**"]
    if it.owner:
        bits.append(f"— {it.owner}")
    if it.due_date or it.due_text:
        bits.append(f"· {t['due']} {it.due_date or it.due_text}")
    if it.agent and it.agent.status.value in ("done", "running", "queued"):
        bits.append(f"· 🤖 {t['agent']} {it.agent.status.value}")
    line = " ".join(bits)
    if it.detail:
        line += f"\n  {it.detail}"
    return line
