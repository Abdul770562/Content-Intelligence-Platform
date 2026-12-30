"""The HTTP API. Routes translate between HTTP and the service; they hold no rules of their own."""

import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.exc import NoResultFound
from starlette.middleware.trustedhost import TrustedHostMiddleware

from groundwork import niche, verifier
from groundwork.agent.records import (
    AuthorDecision,
    DraftProblem,
    LengthCheck,
    Revision,
    Step,
    StopReason,
    StoredSentence,
    VerificationState,
    asked_limits,
    check_length,
    draft_problems,
)
from groundwork.brief import Brief, Goal, tone_notes
from groundwork.config import (
    Limits,
    Shape,
    SpeechSettings,
    WordLimits,
    injection_settings_from_env,
    model_settings_from_env,
    verifier_settings_from_env,
)
from groundwork.db import Conflict, Database, DraftEdit
from groundwork.emoji import Preference
from groundwork.ingest import MAX_CHARS, MAX_FILE_BYTES, IngestError
from groundwork.llm import ChatModel, ModelError
from groundwork.media import MEDIA_TYPES, MediaReader
from groundwork.niche import NicheProfile
from groundwork.platforms import PLATFORMS, EmojiLimits
from groundwork.service import Worker
from groundwork.sources import EvidenceUnit, Ownership, Source
from groundwork.textcheck import name_hints
from groundwork.verify import Judge
from groundwork.voice import (
    NotEnough,
    Sample,
    Trait,
    VoiceMatch,
    VoiceProfile,
    edited,
    learn,
    sample_key,
)
from groundwork.voice import examples as voice_examples
from groundwork.voice import match as voice_match
from groundwork.writer import Writer

LOCAL_HOSTS = ["127.0.0.1", "localhost"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TextSource(BaseModel):
    title: Title
    text: str = Field(min_length=1, max_length=MAX_CHARS)
    ownership: Ownership


class SourceDetail(Source):
    evidence: list[EvidenceUnit]


Wish = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class RunRequest(BaseModel):
    objective: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1_000)
    ]
    source_ids: list[str] = Field(min_length=1, max_length=20)
    # Replaces the format's default as a whole: a bound that is left out doesn't apply.
    word_limits: WordLimits | None = None
    platform: str = "linkedin"
    format: str | None = None  # the platform's first format
    goal: Goal = ""
    audience: Wish = ""
    tone: Wish = ""  # comes before the voice profile
    hashtags: bool = False
    use_voice: bool = False  # write in the author's voice profile
    use_niche: bool = False  # use the author's niche profile for word choice (D-044)
    emoji: Preference = "match_voice"  # follows the voice's measured habit, else "few"
    min_parts: int | None = Field(default=None, ge=1, le=20)  # posts or slides asked for
    max_parts: int | None = Field(default=None, ge=1, le=20)


class BriefView(BaseModel):
    platform: str
    format: str
    label: str
    goal: Goal
    audience: str
    tone: str
    hashtags: bool
    voice: bool
    niche: bool = False
    emoji: Preference = "match_voice"
    emoji_level: str = "few"  # what the preference meant for this run
    tone_notes: list[str] = Field(default_factory=list)  # how conflicting wishes were settled
    min_parts: int | None = None
    max_parts: int | None = None


class RunCreated(BaseModel):
    id: int


class RunStatus(BaseModel):
    id: int
    status: Literal["queued", "running", "finished"]
    objective: str
    source_ids: list[str]
    stop_reason: StopReason | None
    limit_hit: str | None
    error: str | None
    verification: VerificationState
    steps: int
    flagged_sentences: int  # still to resolve
    confirmed_by_author: int
    ready: bool  # see Draft
    seconds: float
    # The agent's own words about its work. Not verified.
    agent_summary: str
    agent_open_issues: list[str]
    brief: BriefView
    # How close the draft's measurable style is to the author's current samples (D-047), for a
    # run in the author's voice. Counted by code; it says nothing about the facts.
    voice_match: VoiceMatch | None = None


class RunSummary(BaseModel):
    """A run in the list of recent drafts. Every value comes from `RunStatus`."""

    id: int
    objective: str
    started_at: datetime
    status: Literal["queued", "running", "finished"]
    stop_reason: StopReason | None
    verification: VerificationState
    label: str
    flagged_sentences: int
    ready: bool


class Draft(BaseModel):
    """`ready` is about the text: every sentence is settled and the length fits. Whether the
    agent met the objective is the run's stop reason."""

    run_id: int
    verification: VerificationState
    sentences: list[StoredSentence]
    length: LengthCheck
    ready: bool
    problems: list[DraftProblem]  # what keeps it from being ready


class DraftUpdate(BaseModel):
    sentences: list[DraftEdit] = Field(max_length=50)


class DecisionRequest(BaseModel):
    decision: Literal["confirmed", "rejected"]
    text: str  # the sentence as the author saw it, so a changed one is never confirmed by accident


class EvidenceReference(BaseModel):
    """A passage behind a sentence, with its source and exact location."""

    role: Literal["supports", "contradicts", "cited"]  # cited: named by the agent, not confirmed
    quote: str | None
    passage: EvidenceUnit
    source: Source


class SentenceEvidence(BaseModel):
    """What sources say, and separately what the author said."""

    sentence: StoredSentence
    evidence: list[EvidenceReference]


class FormatView(BaseModel):
    key: str
    label: str
    words: WordLimits
    shape: Shape
    max_hashtags: int
    emoji_limits: EmojiLimits


class PlatformView(BaseModel):
    key: str
    name: str
    formats: list[FormatView]


class SampleRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    text: str = Field(min_length=1, max_length=20_000)


class Voice(BaseModel):
    """The author's samples and the profile learnt from them. `stale`: the samples changed
    since. The profile is how the author writes, never evidence."""

    samples: list[Sample]
    profile: VoiceProfile | None
    stale: bool


class ProfileUpdate(BaseModel):
    traits: list[Trait] = Field(max_length=40)


class Niche(BaseModel):
    """What the author writes about, learnt from their samples (D-044). Never evidence.
    `stale`: the samples changed since; `to_confirm`: what the author should look at."""

    profile: NicheProfile | None
    stale: bool
    complete: bool
    to_confirm: list[str]


Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class NicheUpdate(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""
    terms: list[Term] = Field(default_factory=list, max_length=niche.MAX_TERMS)


class Health(BaseModel):
    ok: bool
    model: str


class Setup(BaseModel):
    """What this installation is configured to use, for the settings page. Read only: settings
    change through environment variables, never through the API."""

    ready: bool
    problem: str | None
    model: str  # the agent, writer and checker
    context_tokens: int
    verifier_mode: str
    verifier_model: str
    speech_model: str
    injection_classifier: bool
    limits: Limits


router = APIRouter()


def _db(request: Request) -> Database:
    return request.app.state.db


def _worker(request: Request) -> Worker:
    return request.app.state.worker


@router.get("/health")
def health(request: Request) -> Health:
    """Whether the local model is ready."""
    problem = request.app.state.model_problem()
    return Health(ok=problem is None, model=problem or "ready")


@router.get("/setup")
def setup(request: Request) -> Setup:
    """The configured models and limits, and whether the local model is ready."""
    problem = request.app.state.model_problem()
    model = model_settings_from_env()
    return Setup(
        ready=problem is None,
        problem=problem,
        model=model.name,
        context_tokens=model.num_ctx,
        verifier_mode=verifier_settings_from_env().mode,
        verifier_model=f"{verifier.REPO} @ {verifier.REVISION[:8]}",
        speech_model=f"faster-whisper {SpeechSettings().name}",
        injection_classifier=injection_settings_from_env().classifier,
        limits=Limits(),
    )


# --- sources


@router.post("/sources/file", status_code=201)
async def add_file(
    request: Request,
    name: Annotated[str, Query(min_length=1, max_length=255)],
    ownership: Ownership,
    title: Annotated[Title | None, Query()] = None,
    name_sources: Annotated[str | None, Query(max_length=2_000)] = None,
) -> Source:
    """Add a document, an image or a recording. The request body is the file itself.

    `name_sources`, comma-separated source IDs chosen with a recording, give the speech model the
    names to expect (Step 16). Other sources are never used for this. Opt-in, and not used by the
    interface: on the development recordings it added errors and corrected none (D-042)."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, f"The file is larger than {MAX_FILE_BYTES // 1_000_000} MB.")
    media = request.app.state.media
    db = _db(request)
    names = []
    if ids := list(dict.fromkeys(i.strip() for i in (name_sources or "").split(",") if i.strip())):
        if not all(re.fullmatch(r"S\d+", i) for i in ids) or len(db.sources(ids)) != len(ids):
            raise HTTPException(404, "A source in name_sources doesn't exist.")
        names = name_hints(db.source_text(i) for i in ids)
    return await run_in_threadpool(db.add_file, bytes(data), name, ownership, title, media, names)


@router.post("/sources/text", status_code=201)
def add_text(request: Request, body: TextSource) -> Source:
    return _db(request).add_text(body.title, body.text, body.ownership)


@router.get("/sources")
def list_sources(request: Request) -> list[Source]:
    return _db(request).sources()


@router.get("/sources/{source_id}")
def get_source(request: Request, source_id: str) -> SourceDetail:
    """A source with its passages and their locations."""
    db = _db(request)
    try:
        source = db.sources([source_id])[0]
    except (ValueError, IndexError) as error:
        raise HTTPException(404, "There is no such source.") from error
    return SourceDetail(**source.model_dump(), evidence=db.evidence([source_id]))


@router.get("/sources/{source_id}/file")
def get_source_file(request: Request, source_id: str) -> FileResponse:
    """The original image or recording, so that the author can compare it with its passages."""
    source = get_source(request, source_id)
    path = _db(request).file_path(source)
    if not path or path.suffix not in MEDIA_TYPES or not path.is_file():
        raise HTTPException(404, "This source has no image or recording.")
    headers = {"X-Content-Type-Options": "nosniff"}
    return FileResponse(path, media_type=MEDIA_TYPES[path.suffix], headers=headers)


# --- runs


@router.get("/platforms")
def platforms() -> list[PlatformView]:
    """Where a post can be published, with each format's default length and limits."""
    return [
        PlatformView(
            key=p.key,
            name=p.name,
            formats=[
                FormatView(**f.model_dump(include=set(FormatView.model_fields))) for f in p.formats
            ],
        )
        for p in PLATFORMS.values()
    ]


@router.post("/runs", status_code=202)
def start_run(request: Request, body: RunRequest) -> RunCreated:
    """Queue a run. Follow it with GET /runs/{id}."""
    try:
        platform = PLATFORMS[body.platform]
    except KeyError as error:
        raise HTTPException(422, f"Unknown platform {body.platform!r}.") from error
    voice = None
    if body.use_voice and not (voice := _db(request).voice()):
        raise HTTPException(409, "There is no voice profile yet. Learn it from your writing first.")
    subject = None
    if body.use_niche and not (subject := _db(request).niche()):
        raise HTTPException(409, "There is no niche profile yet. Learn it from your writing first.")
    try:
        brief = Brief(
            platform=body.platform,
            format=body.format or platform.formats[0].key,
            goal=body.goal,
            audience=body.audience,
            tone=body.tone,
            hashtags=body.hashtags,
            voice=voice,
            voice_examples=voice_examples(_db(request).samples()) if voice else [],
            niche=subject,
            emoji=body.emoji,
            min_parts=body.min_parts,
            max_parts=body.max_parts,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    limits = brief.words if body.word_limits is None else body.word_limits
    try:
        return RunCreated(
            id=_worker(request).submit_run(body.objective, body.source_ids, limits, brief)
        )
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/runs")
def list_runs(
    request: Request, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[RunSummary]:
    """The newest runs first. Read only."""
    summaries = []
    for run_id, started_at in _db(request).recent_runs(limit):
        run = get_run(request, run_id)
        summaries.append(
            RunSummary(
                **run.model_dump(include={"id", "objective", "status", "stop_reason"}),
                **run.model_dump(include={"verification", "flagged_sentences", "ready"}),
                started_at=started_at,
                label=run.brief.label,
            )
        )
    return summaries


@router.get("/runs/{run_id}")
def get_run(request: Request, run_id: int) -> RunStatus:
    run = _db(request).run(run_id)
    draft = get_draft(request, run_id)
    status = "finished"
    if run.stop_reason is None:
        status = "running" if _worker(request).running == run_id else "queued"
    same = ("objective", "source_ids", "stop_reason", "limit_hit", "error", "verification")
    texts = [s.text for s in draft.sentences]
    matched = voice_match(texts, _db(request).samples()) if run.brief.voice else None
    return RunStatus(
        **{name: getattr(run, name) for name in same},
        id=run_id,
        status=status,
        steps=len(run.steps),
        flagged_sentences=sum(s.check is not None and s.unresolved for s in draft.sentences),
        confirmed_by_author=sum(
            s.decision is not None and not s.unresolved for s in draft.sentences
        ),
        ready=draft.ready,
        seconds=run.seconds,
        agent_summary=run.summary,
        agent_open_issues=run.open_issues,
        brief=BriefView(
            **run.brief.model_dump(
                include={"platform", "format", "goal", "audience", "tone", "min_parts", "max_parts"}
            ),
            label=run.brief.label,
            hashtags=run.brief.hashtags,
            voice=run.brief.voice is not None,
            niche=run.brief.niche is not None,
            emoji=run.brief.emoji,
            emoji_level=run.brief.emoji_level,
            tone_notes=tone_notes(run.brief.tone, run.brief.voice),
        ),
        voice_match=matched,
    )


@router.get("/runs/{run_id}/steps")
def get_steps(request: Request, run_id: int, after: Annotated[int, Query(ge=0)] = 0) -> list[Step]:
    """The trace so far. `after` skips steps that were already read."""
    return [s for s in _db(request).run(run_id).steps if s.number > after]


@router.get("/runs/{run_id}/revisions")
def get_revisions(request: Request, run_id: int) -> list[Revision]:
    """Every change to a sentence by the agent or the author, with its check."""
    return _db(request).revisions(run_id)


@router.post("/runs/{run_id}/cancel", status_code=202)
def cancel_run(request: Request, run_id: int) -> RunStatus:
    _db(request).run(run_id)
    _worker(request).cancel(run_id)
    return get_run(request, run_id)


# --- drafts


@router.get("/runs/{run_id}/draft")
def get_draft(request: Request, run_id: int) -> Draft:
    """The draft with each sentence's verification result. Empty until the run finishes."""
    db = _db(request)
    run, sentences = db.run(run_id), db.draft(run_id)
    limits, most = asked_limits(run.objective, run.word_limits)
    length = check_length(
        (s.text for s in sentences),
        limits,
        run.brief.shape,
        (s.starts_paragraph for s in sentences),
        most,
    )
    problems = draft_problems(sentences, run.verification, length)
    return Draft(
        run_id=run_id,
        verification=run.verification,
        sentences=sentences,
        length=length,
        ready=not problems,
        problems=problems,
    )


@router.put("/runs/{run_id}/draft")
def save_draft(request: Request, run_id: int, body: DraftUpdate) -> Draft:
    """Save the author's version. Changed sentences are checked again in the background."""
    _worker(request).save_draft(run_id, body.sentences)
    return get_draft(request, run_id)


@router.post("/sentences/{sentence_id}/decision")
def decide(request: Request, sentence_id: int, body: DecisionRequest) -> StoredSentence:
    """Confirm a flagged personal claim as the author's own, or reject a flagged sentence.

    This never changes the check. A sentence that a source contradicts stays unresolved, and a
    rejected one stays in the draft until it is edited or removed.
    """
    return _db(request).decide(sentence_id, body.decision, body.text)


@router.get("/runs/{run_id}/decisions")
def get_decisions(request: Request, run_id: int) -> list[AuthorDecision]:
    """Every decision by the author, including those that no longer apply."""
    return _db(request).decisions(run_id)


@router.get("/sentences/{sentence_id}/evidence")
def get_evidence(request: Request, sentence_id: int) -> SentenceEvidence:
    """The passages that support or contradict a sentence, and any other the agent cited.

    A confirmation by the author is part of the sentence, never of the evidence.
    """
    db = _db(request)
    run_id, sentence = db.sentence(sentence_id)
    source_ids = db.run(run_id).source_ids
    sources = {s.id: s for s in db.sources(source_ids)}
    units = {u.id: u for u in db.evidence(source_ids)}
    check = sentence.check
    found = [("supports", q.evidence_id, q.quote) for q in (check.supporting if check else [])]
    found += [("contradicts", q.evidence_id, q.quote) for q in (check.conflicting if check else [])]
    known = {evidence_id for _, evidence_id, _ in found}
    found += [("cited", i, None) for i in sentence.evidence_ids if i not in known]
    evidence = [
        EvidenceReference(
            role=role, quote=quote, passage=units[i], source=sources[units[i].source_id]
        )
        for role, i, quote in found
    ]
    return SentenceEvidence(sentence=sentence, evidence=evidence)


# --- the author's voice


@router.get("/voice")
def get_voice(request: Request) -> Voice:
    db = _db(request)
    samples, profile = db.samples(), db.voice()
    stale = profile is not None and profile.sample_key != sample_key(samples)
    return Voice(samples=samples, profile=profile, stale=stale)


@router.post("/voice/samples", status_code=201)
def add_sample(request: Request, body: SampleRequest) -> Voice:
    """Add a piece of the author's own writing. It is never used as evidence."""
    db = _db(request)
    try:
        db.add_sample(body.title or f"Sample {len(db.samples()) + 1}", body.text)
    except NotEnough as error:
        raise HTTPException(422, str(error)) from error
    return get_voice(request)


@router.delete("/voice/samples/{sample_id}")
def remove_sample(request: Request, sample_id: int) -> Voice:
    try:
        _db(request).remove_sample(sample_id)
    except NoResultFound as error:
        raise HTTPException(404, "There is no such sample.") from error
    return get_voice(request)


@router.post("/voice/profile")
async def learn_voice(request: Request) -> Voice:
    """Learn the profile from all samples with the local model. What the author wrote or
    changed in the profile stays."""
    db = _db(request)
    model = request.app.state.model
    try:
        profile = await run_in_threadpool(learn, db.samples(), model, 120, db.voice())
    except NotEnough as error:
        raise HTTPException(422, str(error)) from error
    except ModelError as error:
        raise HTTPException(503, f"The local model couldn't read your samples: {error}") from error
    db.save_voice(profile)
    return get_voice(request)


@router.put("/voice/profile")
def edit_voice(request: Request, body: ProfileUpdate) -> Voice:
    """The author's own version of the traits. Changed and new ones count as theirs."""
    db = _db(request)
    profile = db.voice()
    if profile is None:
        raise HTTPException(409, "There is no voice profile yet. Learn it from your writing first.")
    db.save_voice(edited(profile, body.traits))
    return get_voice(request)


# --- the author's niche (D-044)


def _niche_view(db: Database) -> Niche:
    profile = db.niche()
    stale = profile is not None and profile.sample_key != sample_key(db.samples())
    return Niche(
        profile=profile,
        stale=stale,
        complete=bool(profile and profile.complete),
        to_confirm=profile.to_confirm if profile else [],
    )


@router.get("/niche")
def get_niche(request: Request) -> Niche:
    return _niche_view(_db(request))


@router.post("/niche/profile")
async def learn_niche(request: Request) -> Niche:
    """Learn the niche from the author's samples only, never from a run's sources. What the
    author wrote in the profile stays."""
    db = _db(request)
    model = request.app.state.model
    try:
        profile = await run_in_threadpool(niche.learn, db.samples(), model, 120, db.niche())
    except NotEnough as error:
        raise HTTPException(422, str(error)) from error
    except ModelError as error:
        raise HTTPException(503, f"The local model couldn't read your samples: {error}") from error
    db.save_niche(profile)
    return _niche_view(db)


@router.put("/niche/profile")
def edit_niche(request: Request, body: NicheUpdate) -> Niche:
    """The author's label and terms. New or changed ones count as theirs."""
    db = _db(request)
    profile = db.niche() or NicheProfile()
    texts = [s.text for s in db.samples()]
    db.save_niche(niche.edited(profile, body.label or None, body.terms, texts))
    return _niche_view(db)


# --- application


def create_app(
    db: Database,
    model: ChatModel,
    judge: Judge,
    model_problem: Callable[[], str | None] = lambda: None,
    media: MediaReader | None = None,
    writer: Writer | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.worker.start()
        yield
        await run_in_threadpool(app.state.worker.stop)
        db.close()

    app = FastAPI(title="Contigence", lifespan=lifespan)
    app.state.db = db
    app.state.model = model
    app.state.worker = Worker(db, model, judge, writer)
    app.state.model_problem = model_problem
    app.state.media = media
    app.include_router(router)

    # There is no login, so a web page open in the same browser must not be able to use the API.
    # The host check stops DNS rebinding, and the origin check stops cross-site requests.
    @app.middleware("http")
    async def local_pages_only(request: Request, call_next: Any) -> Any:
        origin = request.headers.get("origin")
        if origin and urlparse(origin).hostname not in LOCAL_HOSTS:
            return JSONResponse({"detail": "Only local pages may use this API."}, 403)
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)

    def answer(status: int, message: str | None = None) -> Callable[..., JSONResponse]:
        return lambda _, error: JSONResponse({"detail": message or str(error)}, status)

    app.add_exception_handler(IngestError, answer(422))
    app.add_exception_handler(Conflict, answer(409))
    app.add_exception_handler(NoResultFound, answer(404, "There is no such item."))
    return app
