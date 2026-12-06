"""End-of-meeting pass: consolidation of the live items, the notes text and late re-rendering."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from helpers import NO_REVIEW, OTHER_MEETING, WEDNESDAY, seg
from voicestream.brain import summarizer as summarizer_mod
from voicestream.brain.llm import ClaudeLLM, LLMError, ScriptedLLM
from voicestream.brain.prompts import SUMMARY_SYSTEM
from voicestream.brain.schema import (
    WireClassification,
    WireContact,
    WireNewItem,
    WireReview,
    WireSummary,
    WireTodoPlan,
    WireTodoPlans,
    WireUpdate,
)
from voicestream.brain.summarizer import full_transcript, keep_yours, rerender, summarize
from voicestream.brain.tracker import ExtractedItem, ExtractionResult, ItemTracker
from voicestream.config import Config
from voicestream.models import AgentStatus, Classification, ClientContact, ItemStatus, Meeting


def _meeting() -> tuple[Meeting, ItemTracker]:
    m = Meeting(title="live title")
    tracker = ItemTracker(m, None, "Alex", today=WEDNESDAY)
    m.segments += [
        seg("Sam will update the roadmap.", "system", t=0.0),
        seg("I'll send the deck by Friday.", "mic", t=65.0),
        seg("Sarah, please book the offsite venue.", "mic", t=70.0),
    ]
    tracker.apply(ExtractionResult(new_items=[
        ExtractedItem(kind="action", title="Update the roadmap", owner="Sam"),
        ExtractedItem(kind="action", title="Send the deck", owner="me", due_text="by Friday", delegate=True),
        ExtractedItem(kind="decision", title="Use annual billing"),
        ExtractedItem(kind="question", title="Who owns the migration"),
    ]))
    return m, tracker


def _update(item_id: str, **kw: object) -> WireUpdate:
    base: dict[str, object] = dict(title="", detail="", owner="", due_text="", due_date="", status="unchanged",
                                   dismiss=False, delegate="unchanged", agent_prompt="", segment_refs=[])
    return WireUpdate(id=item_id, **{**base, **kw})


def _missing(title: str, **kw: object) -> WireNewItem:
    base: dict[str, object] = dict(kind="action", detail="", owner="Sarah", due_text="", due_date="", priority="none",
                                   confidence=0.8, evidence="book the offsite venue", segment_refs=[2], delegate=False,
                                   agent_prompt="", explicit_request=False)
    return WireNewItem(title=title, **{**base, **kw})


def _summary(**kw: object) -> WireSummary:
    base: dict[str, object] = dict(title="Q4 planning", tldr="We planned Q4.", notes_markdown="## Summary\n- Planned Q4",
                                   speakers=[], language="en",
                                   followup_subject="", followup_body="", template="general", fields=[],
                                   recap_overview="", recap_discussed=[], recap_next_steps=[], classification=OTHER_MEETING)
    return WireSummary(**{**base, **kw})


def _review(**kw: object) -> WireReview:
    return WireReview(**{"updates": [], "missing_items": [], "participants": [], **kw})


async def test_summary_applies_corrections_and_writes_notes(cfg: Config) -> None:
    m, tracker = _meeting()
    llm = ScriptedLLM([_summary(), _review(
        updates=[_update("A1", due_text="next week", segment_refs=[0])],
        missing_items=[_missing("Book the offsite venue")],
        participants=["Sam", "Sarah", "Alex"],
    )])
    notes = await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    assert notes == m.summary_markdown
    assert (m.title, m.tldr, m.notes_body) == ("Q4 planning", "We planned Q4.", "## Summary\n- Planned Q4")
    assert m.items["A1"].due_date == "2026-10-19" and m.items["A1"].segment_ids == [m.segments[0].id]
    assert (m.items["A3"].title, m.items["A3"].owner, m.items["A3"].segment_ids) == ("Book the offsite venue", "Sarah", [m.segments[2].id])
    assert m.participants == ["Sam", "Sarah"]  # the user isn't listed as a participant

    lines = notes.splitlines()
    assert lines[0] == "# Q4 planning"
    assert "01:13 recorded · with Sam, Sarah" in lines[2]
    assert "> We planned Q4." in lines
    actions = [line for line in lines if line.startswith("- [")]
    # the user's own items come first
    assert actions == ["- [ ] **Send the deck** — Alex · due 2026-10-16", "- [ ] **Update the roadmap** — Sam · due 2026-10-19",
                       "- [ ] **Book the offsite venue** — Sarah"]
    assert "## Summary" in lines and "## Decisions" not in lines  # the model's notes replace the item sections


async def test_summary_request_layout(cfg: Config) -> None:
    m, tracker = _meeting()
    llm = ScriptedLLM([_summary(), NO_REVIEW, WireTodoPlans(plans=[])])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    call, review, plans = llm.calls
    # the notes and the item review: two requests side by side, each schema small enough for the API to compile
    # (one held both until 0.7.0: "The compiled grammar is too large"); they differ only in their last block
    assert (call["model"], call["system"], call["schema"]) == (cfg.brain.summary_model, SUMMARY_SYSTEM, WireSummary)
    assert (review["model"], review["system"], review["schema"]) == (cfg.brain.summary_model, SUMMARY_SYSTEM, WireReview)
    assert review["content"][:2] == call["content"][:2]
    assert "only for the notes" in call["content"][2]["text"] and "only for the review" in review["content"][2]["text"]
    assert {"updates", "missing_items", "participants"}.isdisjoint(WireSummary.model_fields)
    # the to-do plans: their own request after the notes, on the same system prompt and transcript block (cached)
    assert (plans["model"], plans["system"], plans["schema"]) == (cfg.brain.summary_model, SUMMARY_SYSTEM, WireTodoPlans)
    assert plans["content"][0] is call["content"][0]
    asked = plans["content"][1]["text"]
    assert "- A2: Send the deck" in asked and "A1:" not in asked and "D1:" not in asked  # yours, open, to-dos only
    transcript, context, _ = call["content"]
    assert transcript["cache_control"] == {"type": "ephemeral"}
    assert transcript["text"] == f"<transcript>\n{full_transcript(m)}\n</transcript>"
    assert "[#1 01:05 Me] I'll send the deck by Friday." in transcript["text"]
    assert "cache_control" not in context
    assert "Today: 2026-10-14 (Wednesday)" in context["text"]
    assert "A2 [action, owner=Alex, due=2026-10-16, agent=suggested] Send the deck" in context["text"]


async def test_items_found_afterwards_never_count_as_live_commands(cfg: Config) -> None:
    m, tracker = _meeting()
    llm = ScriptedLLM([_summary(), _review(missing_items=[_missing("Draft the offsite agenda", owner="Assistant", delegate=True,
                                                                  agent_prompt="Draft it", explicit_request=True)])])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    agent = m.items["A3"].agent
    assert agent is not None and agent.explicit is False


async def test_empty_summary_parts_fall_back_to_item_sections(cfg: Config) -> None:
    m, tracker = _meeting()
    notes = await summarize(cfg, m, tracker, ScriptedLLM([_summary(title="  ", tldr="", notes_markdown=""), NO_REVIEW]), today=WEDNESDAY)
    assert m.title == "live title" and m.tldr is None and m.notes_body is None
    assert "## Decisions\n\n- Use annual billing" in notes and "## Open questions\n\n- Who owns the migration" in notes
    assert "> " not in notes


async def test_without_llm_notes_are_built_from_items(cfg: Config) -> None:
    m, tracker = _meeting()
    m.title = None
    notes = await summarize(cfg, m, tracker, None, today=WEDNESDAY)
    assert notes.startswith("# Meeting ")
    assert "## Action items" in notes and "## Decisions" in notes and "## Open questions" in notes


@pytest.mark.parametrize(
    "case", ["llm_error", "over_budget", "no_segments"],
)
async def test_summary_falls_back_without_touching_items(cfg: Config, case: str) -> None:
    m, tracker = _meeting()
    if case == "no_segments":
        m.segments.clear()
    llm = ScriptedLLM([LLMError("overloaded")] * 2 if case == "llm_error" else [_summary(), NO_REVIEW])
    before = {k: i.model_dump() for k, i in m.items.items()}
    notes = await summarize(cfg, m, tracker, llm, today=WEDNESDAY, budget_ok=case != "over_budget")
    assert len(llm.calls) == (2 if case == "llm_error" else 0)
    assert {k: i.model_dump() for k, i in m.items.items()} == before
    assert m.title == "live title" and "## Decisions" in notes


async def test_a_part_of_the_wrap_up_that_fails_costs_only_that_part(cfg: Config, caplog: pytest.LogCaptureFixture) -> None:
    m, tracker = _meeting()
    review = _review(missing_items=[_missing("Book the offsite venue")], participants=["Sam"])
    notes = await summarize(cfg, m, tracker, ScriptedLLM([LLMError("APITimeoutError: Request timed out."), review]),
                            today=WEDNESDAY)
    assert m.title == "live title" and "## Decisions" in notes  # basic notes…
    assert "Book the offsite venue" in notes and m.participants == ["Sam"]  # …with the reviewed items and people
    assert all(i.ai_plan is None for i in m.items.values())  # no plans without the notes

    m, tracker = _meeting()
    notes = await summarize(cfg, m, tracker, ScriptedLLM([_summary(), LLMError("APITimeoutError: Request timed out."),
                                                          WireTodoPlans(plans=[])]), today=WEDNESDAY)
    assert m.title == "Q4 planning" and "Planned Q4" in notes and len(m.items) == 4  # the notes, the live items
    assert "item review failed (APITimeoutError: Request timed out.); the live items are kept" in caplog.text

    caplog.clear()  # one problem, one warning (0.7.0 showed two banners for one): not the review's too
    m, tracker = _meeting()
    await summarize(cfg, m, tracker, ScriptedLLM([LLMError("Claude rejected the request: x")] * 2), today=WEDNESDAY)
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == [
        "summary failed (Claude rejected the request: x); writing basic notes"]


async def test_notes_survive_a_schema_too_large_for_the_api(cfg: Config, caplog: pytest.LogCaptureFixture) -> None:
    """0.7.0: the API refused the notes' schema ("The compiled grammar is too large"), the meeting got basic
    notes, and two banners said so in raw JSON. Now the notes are asked for in the prompt, and no banner shows."""
    import httpx
    from anthropic import BadRequestError

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "The compiled grammar is too large, "
                                       "which would cause performance issues."}}
    answers: list[object] = [
        BadRequestError("Error code: 400", response=httpx.Response(400, request=request), body=body),
        _summary(followup_subject="Q4 recap", followup_body="Thanks all.").model_dump_json(),
        NO_REVIEW.model_dump_json(),
        WireTodoPlans(plans=[_plan("A2", "you", you_do="Send it.")]).model_dump_json(),
    ]
    sent: list[dict[str, object]] = []

    class Messages:
        async def create(self, **kw: object) -> object:
            sent.append(kw)
            nxt = answers.pop(0)
            if isinstance(nxt, BaseException):
                raise nxt
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=nxt)], stop_reason="end_turn", usage=None)

    m, tracker = _meeting()
    notes = await summarize(cfg, m, tracker, ClaudeLLM(client=SimpleNamespace(messages=Messages())), today=WEDNESDAY)
    assert m.title == "Q4 planning" and "Planned Q4" in notes
    assert m.followup_email is not None and m.followup_email.subject == "Q4 recap"
    assert m.items["A2"].ai_plan is not None and m.items["A2"].ai_plan.you_do == "Send it."
    # the notes: refused, then asked in the prompt; the review's and the plans' schemas compile
    assert [("format" in kw.get("output_config", {})) for kw in sent] == [True, False, True, True]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


async def test_notes_skip_cancelled_and_dismissed_and_tick_done(cfg: Config) -> None:
    m, tracker = _meeting()
    tracker.apply(ExtractionResult(new_items=[
        ExtractedItem(kind="action", title="Order the cake"), ExtractedItem(kind="action", title="Email the vendor list"),
    ]))
    tracker.edit("A1", status=ItemStatus.DONE)
    tracker.edit("A3", status=ItemStatus.CANCELLED)
    tracker.set_dismissed("A4")
    notes = await summarize(cfg, m, tracker, None, today=WEDNESDAY)
    assert "- [x] **Update the roadmap** — Sam" in notes
    assert "Order the cake" not in notes and "Email the vendor list" not in notes


async def test_rerender_adds_late_agent_results(cfg: Config) -> None:
    m, tracker = _meeting()
    await summarize(cfg, m, tracker, ScriptedLLM([_summary(), NO_REVIEW]), today=WEDNESDAY)
    assert "Work done by agents" not in (m.summary_markdown or "")
    agent = m.items["A2"].agent
    assert agent is not None
    agent.status = AgentStatus.DONE
    agent.result_summary = "Drafted the deck outline."
    agent.result_files = ["deck.md", "notes/sources.md"]
    notes = rerender(m, "Alex")
    assert notes == m.summary_markdown
    assert "> We planned Q4." in notes and "## Summary" in notes  # stored summary parts are reused
    assert "- [ ] **Send the deck** — Alex · due 2026-10-16 · 🤖 agent done" in notes
    section = notes[notes.index("## Work done by agents during the meeting"):]
    assert section.splitlines()[2:] == [
        "### A2: Send the deck", "", "Drafted the deck outline.", "", "- `deck.md`", "- `notes/sources.md`"
    ]


def test_full_transcript_keeps_head_and_tail_of_very_long_meetings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(summarizer_mod, "MAX_SUMMARY_CHARS", 400)
    m = Meeting()
    m.segments += [seg(f"line number {i} of the long meeting", t=float(i)) for i in range(100)]
    text = full_transcript(m)
    assert text.startswith("[#0 00:00 Me] line number 0")
    assert text.endswith("line number 99 of the long meeting")
    assert "[… middle of a very long meeting omitted …]" in text and "line number 50 " not in text


async def test_summary_sets_language_and_followup_email(cfg, tmp_path) -> None:
    from voicestream.brain.llm import ScriptedLLM
    from voicestream.brain.summarizer import summarize
    from voicestream.brain.tracker import ItemTracker
    from voicestream.models import Meeting, TranscriptSegment

    cfg.brain.provider = "anthropic"
    m = Meeting(segments=[TranscriptSegment(source="system", speaker="Others", text="On valide le devis.", t_start=0, t_end=2)])
    wire = _summary(title="Point devis", language="fr", followup_subject="Récap : point devis",
                    followup_body="Bonjour,\n\n- Devis validé\n\nAlex")
    notes = await summarize(cfg, m, ItemTracker(m, None, "Alex"), ScriptedLLM([wire, NO_REVIEW]))
    assert m.language == "fr" and "Réunion" not in notes and notes.startswith("# Point devis")
    assert m.followup_email is not None and m.followup_email.subject == "Récap : point devis"
    assert "enregistrées" in notes  # French labels for a French meeting


def test_french_notes_get_french_section_headings() -> None:
    m = Meeting(title="Point devis", language="fr")
    body = "## Summary\n- Devis validé\n\n### Key points\n- Envoi vendredi\n\n## Summary of costs\n- 3 k€"
    notes = summarizer_mod.render_notes(m, "", body, "Alex")
    assert "## Résumé\n" in notes and "### Points clés\n" in notes
    assert "## Summary of costs" in notes  # only the standard headings are translated
    assert summarizer_mod.render_notes(Meeting(language="en"), "", body, "Alex").count("## Summary") == 2


def test_summary_prompt_asks_for_headings_in_the_notes_language() -> None:
    assert "Points clés" in SUMMARY_SYSTEM


def _classified(**kw: object) -> WireClassification:
    return OTHER_MEETING.model_copy(update=kw)


async def test_the_wrap_up_classifies_a_prospect_meeting(cfg: Config) -> None:
    cfg.brain.business = "Social Creative Agency: video creation for French SMBs"
    m, tracker = _meeting()  # A1 update the roadmap (Sam), A2 send the deck (you)
    llm = ScriptedLLM([_summary(language="fr", classification=_classified(
        kind="prospect", confidence=0.92, company=" GAIA ", step="discovery", proposal_item="A2",
        followup_items=["A1", "A2", "Z9", "A1"],
        contacts=[WireContact(name="Julie  Martin", email="julie@gaia.fr", role="directrice"), WireContact(name=" ", email="", role="")],
        reason="Julie découvre l'offre Identité.")), NO_REVIEW])
    notes = await summarize(cfg, m, tracker, llm, today=WEDNESDAY)

    c = m.classification
    assert c is not None and (c.kind, c.confidence, c.company, c.step) == ("prospect", 0.92, "GAIA", "discovery")
    assert c.proposal_item == "A2" and c.followup_items == ["A1"]  # real to-dos only, the proposal never a follow-up
    assert [(x.name, x.email, x.role) for x in c.contacts] == [("Julie Martin", "julie@gaia.fr", "directrice")]
    assert not c.by_you
    call = llm.calls[0]
    assert "The user's business: Social Creative Agency: video creation for French SMBs" in call["content"][1]["text"]
    lines = notes.splitlines()
    assert lines[4] == "**Prospect** · GAIA · découverte"  # under the date line
    assert "classification" in SUMMARY_SYSTEM and '"prospect"' in SUMMARY_SYSTEM and "proposal_item" in SUMMARY_SYSTEM

    llm = ScriptedLLM([_summary(classification=_classified(kind="prospect", confidence=0.9, proposal_item="D1")), NO_REVIEW])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    assert m.classification is not None and m.classification.proposal_item == ""  # a decision is no to-do


async def test_other_kinds_carry_no_company_and_no_notes_line(cfg: Config) -> None:
    m, tracker = _meeting()
    llm = ScriptedLLM([_summary(classification=_classified(kind="partner", confidence=0.8, company="Studio Lumen",
                                                           step="proposal", proposal_item="A2", followup_items=["A1"],
                                                           contacts=[WireContact(name="Léo", email="", role="")])), NO_REVIEW])
    notes = await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    c = m.classification
    assert c is not None and (c.kind, c.company, c.step, c.contacts) == ("partner", "", "none", [])
    assert (c.proposal_item, c.followup_items) == ("", [])
    assert "**Partner**" not in notes and "Studio Lumen" not in notes


async def test_a_rewritten_summary_keeps_the_kind_and_company_you_set(cfg: Config) -> None:
    m, tracker = _meeting()
    m.classification = Classification(kind="client", confidence=1.0, company="Gaïa", by_you=True,
                                      contacts=[ClientContact(name="Julie Martin")])
    llm = ScriptedLLM([_summary(classification=_classified(kind="internal", confidence=0.9, reason="Team talk.")), NO_REVIEW])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    c = m.classification
    assert c is not None and (c.kind, c.company, c.by_you, c.confidence) == ("client", "Gaïa", True, 1.0)
    assert [x.name for x in c.contacts] == ["Julie Martin"]

    m.classification = Classification(kind="internal", confidence=1.0, by_you=True)
    llm = ScriptedLLM([_summary(classification=_classified(kind="prospect", confidence=0.9, company="Acme", step="proposal",
                                                           contacts=[WireContact(name="Bob", email="", role="")])), NO_REVIEW])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    c = m.classification
    assert c is not None and (c.kind, c.company, c.step, c.contacts) == ("internal", "", "none", [])


def test_keep_yours_keeps_your_contacts_when_claude_names_another_company() -> None:
    yours = Classification(kind="prospect", company="Gaïa", company_ref="twenty:companies/x", by_you=True,
                           contacts=[ClientContact(name="Julie")])
    new = Classification(kind="prospect", company="Acme", confidence=0.8, contacts=[ClientContact(name="Bob")], step="proposal")
    kept = keep_yours(yours, new)
    assert (kept.company, [c.name for c in kept.contacts], kept.step) == ("Gaïa", ["Julie"], "proposal")
    assert kept.company_ref == "twenty:companies/x"  # the CRM record you picked stays with your company
    assert keep_yours(None, new) is new
    assert keep_yours(new, yours) is yours  # Claude's own earlier reading is replaced
async def test_the_summary_for_the_participants_is_kept_with_the_items_you_left_out() -> None:
    from voicestream.models import Recap

    cfg = Config()
    cfg.brain.provider = "anthropic"
    m, tracker = _meeting()
    m.recap = Recap(overview="old", discussed=["old"], hidden=["A1"], edited=True)
    wire = _summary(recap_overview="  We planned Q4\n and agreed on billing. ",
                    recap_discussed=["- Q4 roadmap", "  ", "• Annual billing", "x" * 500],
                    recap_next_steps=["Board review on 3 Dec"])
    await summarize(cfg, m, tracker, ScriptedLLM([wire, NO_REVIEW]))
    assert m.recap is not None
    assert m.recap.overview == "We planned Q4 and agreed on billing."
    assert m.recap.discussed == ["Q4 roadmap", "Annual billing", "x" * 400]  # one plain line each, typed bullets off
    assert m.recap.next_steps == ["Board review on 3 Dec"]
    assert m.recap.hidden == ["A1"] and not m.recap.edited  # Claude's text replaces yours; what you left out stays out


def test_the_summary_prompt_keeps_private_assessments_out_of_what_participants_get() -> None:
    assert "recap_discussed" in SUMMARY_SYSTEM and "never addressed to the user" in SUMMARY_SYSTEM
    for private in ("budget guesses", "competitors", "salary", "said only among the user's side"):
        assert private in SUMMARY_SYSTEM


def _plan(item: str, who: str, prompt: str = "", you_do: str = "") -> WireTodoPlan:
    return WireTodoPlan(item=item, who=who, prompt=prompt, you_do=you_do)  # type: ignore[arg-type]


async def test_each_of_your_to_dos_gets_a_plan_with_ai(cfg: Config) -> None:
    m, tracker = _meeting()  # A1 update the roadmap (Sam), A2 send the deck (Alex: you)
    m.items["A2"].pushed["twenty"] = "twenty:tasks/x"
    rev = m.items["A2"].revision
    llm = ScriptedLLM([
        _summary(),
        _review(missing_items=[_missing("Draft the offsite agenda", owner="Alex")]),
        WireTodoPlans(plans=[
            _plan("A1", "ai", "Write Sam's roadmap."),  # Sam's: not yours to plan
            _plan("A2", "both", "  Draft a deck on Q4 pricing for Acme. [to fill in: prices]  ", "Check the figures and  send it."),
            _plan("A3", "ai", "Draft a one-day offsite agenda.", "ignored for an AI-only to-do"),
            _plan("D1", "ai", "Decide."),  # a decision is no to-do
            _plan("Z9", "you", "", "Nothing"),
        ]),
    ])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)

    added = next(i for i in m.items.values() if i.title == "Draft the offsite agenda")
    assert added.id == "A3" and f"- A3: Draft the offsite agenda" in llm.calls[2]["content"][1]["text"]  # found at the wrap-up
    assert m.items["A1"].ai_plan is None and m.items["D1"].ai_plan is None
    plan = m.items["A2"].ai_plan
    assert plan is not None and (plan.who, plan.you_do) == ("both", "Check the figures and send it.")
    assert plan.prompt == "Draft a deck on Q4 pricing for Acme. [to fill in: prices]"
    assert m.items["A2"].revision == rev + 1  # already in a tool: its task body is updated with the plan
    assert added.ai_plan is not None and (added.ai_plan.who, added.ai_plan.you_do) == ("ai", "")
    assert "TO-DO PLANS" in SUMMARY_SYSTEM and "[à compléter]" in SUMMARY_SYSTEM
    assert "todo_plans" not in WireSummary.model_fields  # never in the notes' own reply again (0.5.0)

    llm = ScriptedLLM([_summary(), NO_REVIEW, WireTodoPlans(plans=[_plan("A2", "ai", "  ", "")])])  # an AI part without a prompt is yours
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    assert m.items["A2"].ai_plan is not None and m.items["A2"].ai_plan.who == "you"


async def test_the_notes_and_the_follow_up_email_survive_failed_plans(cfg: Config, caplog: pytest.LogCaptureFixture) -> None:
    """0.5.0 asked for the plans in the notes' own reply: a long one failed, and the meeting got basic notes
    and no follow-up email. Now a plan that fails costs only the plans."""
    m, tracker = _meeting()
    wire = _summary(followup_subject="Q4 recap", followup_body="Thanks all.\n- Deck on Friday")
    notes = await summarize(cfg, m, tracker, ScriptedLLM([wire, NO_REVIEW, LLMError("APITimeoutError: Request timed out.")]), today=WEDNESDAY)
    assert m.followup_email is not None and m.followup_email.subject == "Q4 recap"
    assert m.template == "general" and "Planned Q4" in notes
    assert all(i.ai_plan is None for i in m.items.values())
    assert "to-do plans failed (APITimeoutError: Request timed out.); the notes are kept" in caplog.text


async def test_no_plan_request_without_an_open_to_do_of_yours(cfg: Config) -> None:
    m, tracker = _meeting()
    m.items["A2"].status = ItemStatus.DONE  # the only to-do of yours is done; Sam's isn't yours to plan
    llm = ScriptedLLM([_summary(), NO_REVIEW])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    assert [c["schema"] for c in llm.calls] == [WireSummary, WireReview]


async def test_no_plans_when_you_turn_them_off(cfg: Config) -> None:
    cfg.brain.todo_prompts = False
    m, tracker = _meeting()
    llm = ScriptedLLM([_summary(), NO_REVIEW])
    await summarize(cfg, m, tracker, llm, today=WEDNESDAY)
    assert m.items["A2"].ai_plan is None
    assert [c["schema"] for c in llm.calls] == [WireSummary, WireReview]


def test_a_task_body_carries_the_plan() -> None:
    from voicestream.models import AiPlan, Item, ItemKind
    from voicestream.sinks.base import item_markdown

    item = Item(id="A1", kind=ItemKind.ACTION, title="Envoyer la proposition", owner="Alex",
                ai_plan=AiPlan(who="both", prompt="Rédige la proposition ```Identité```.", you_do="Relire et l'envoyer"))
    body = item_markdown(item, Meeting(language="fr", title="RDV GAIA"))
    assert "**Avec l'IA : elle prépare, vous finalisez**" in body and "**Vous:** Relire et l'envoyer" in body
    assert "~~~~text\nRédige la proposition ```Identité```.\n~~~~" in body  # a fence the prompt can't close
    item.ai_plan = AiPlan(who="you", you_do="Call Julie")
    body = item_markdown(item, Meeting(language="en"))
    assert "**With AI: yours to do**" in body and "Prompt" not in body
