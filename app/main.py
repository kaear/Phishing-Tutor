"""The web server: page, API, and the rules about what order things happen in."""
import os
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import tutor
from .content import EMAILS, FORMS, SKILLS, public_email, public_quiz
from .db import Base, engine, get_db
from .models import EmailAnswer, PlaySession, QuizAnswer, now

STATIC = Path(__file__).parent / "static"
Phase = Literal["pre", "post"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="AI Phishing Awareness Tutor", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith(("/docs", "/openapi")):
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


class QuizSubmission(BaseModel):
    answers: list[int]


class EmailSubmission(BaseModel):
    said_phishing: bool
    explanation: str = Field(default="", max_length=600)


# ---------- helpers ----------

def find_session(session_id: str, db: Session) -> PlaySession:
    play = db.get(PlaySession, session_id)
    if play is None:
        raise HTTPException(404, "Session not found")
    return play


def form_for(play: PlaySession, phase: Phase) -> str:
    other = "B" if play.first_form == "A" else "A"
    return play.first_form if phase == "pre" else other


def stage_of(play: PlaySession) -> str:
    """Where the player is: pre, emails, post or done."""
    phases = {answer.phase for answer in play.quiz_answers}
    if "pre" not in phases:
        return "pre"
    if len(play.email_answers) < len(EMAILS):
        return "emails"
    return "done" if "post" in phases else "post"


def require_stage(play: PlaySession, *allowed: str) -> None:
    stage = stage_of(play)
    if stage not in allowed:
        raise HTTPException(409, f"This step isn't open. The current step is '{stage}'.")


def feedback_view(answer: EmailAnswer) -> dict:
    """What the player sees after answering. The answer key is safe to show now."""
    email = EMAILS[answer.email_id]
    return {
        "email_id": answer.email_id,
        "said_phishing": answer.said_phishing,
        "is_phishing": email["is_phishing"],
        "is_correct": answer.is_correct,
        "explanation": answer.explanation,
        "feedback": answer.feedback,
        "source": answer.feedback_source,
        "clues": [{"text": clue["text"], "found": i in answer.clues_found}
                  for i, clue in enumerate(email["clues"])],
    }


def ai_budget_left(db: Session) -> bool:
    """A daily cap, so a public link can't run up a large AI bill."""
    limit = int(os.getenv("MAX_AI_CALLS_PER_DAY") or 300)
    used = db.scalar(select(func.count()).select_from(EmailAnswer).where(
        EmailAnswer.feedback_source == "ai",
        EmailAnswer.created_at > now() - timedelta(days=1)))
    return used < limit


# ---------- API ----------

@app.post("/api/sessions", status_code=201)
def start_session(db: Session = Depends(get_db)):
    """Starts a game. Alternates which quiz comes first so each is used equally."""
    counts = dict(db.execute(
        select(PlaySession.first_form, func.count()).group_by(PlaySession.first_form)).all())
    play = PlaySession(first_form="A" if counts.get("A", 0) <= counts.get("B", 0) else "B")
    db.add(play)
    db.commit()
    return {"session_id": play.id, "stage": "pre"}


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str, db: Session = Depends(get_db)):
    """Lets a player refresh the page without losing their place."""
    play = find_session(session_id, db)
    return {
        "stage": stage_of(play),
        "answered": {a.email_id: feedback_view(a) for a in play.email_answers},
    }


@app.get("/api/sessions/{session_id}/quiz/{phase}")
def get_quiz(session_id: str, phase: Phase, db: Session = Depends(get_db)):
    play = find_session(session_id, db)
    require_stage(play, phase)
    return public_quiz(form_for(play, phase))


@app.post("/api/sessions/{session_id}/quiz/{phase}")
def submit_quiz(session_id: str, phase: Phase, body: QuizSubmission, db: Session = Depends(get_db)):
    play = find_session(session_id, db)
    require_stage(play, phase)
    questions = FORMS[form_for(play, phase)]
    if len(body.answers) != len(questions):
        raise HTTPException(422, "Answer every question")
    for i, (choice, q) in enumerate(zip(body.answers, questions)):
        if not 0 <= choice < len(q["options"]):
            raise HTTPException(422, "That option doesn't exist")
        db.add(QuizAnswer(session_id=play.id, phase=phase, question_index=i, skill=q["skill"],
                          choice=choice, is_correct=choice == q["answer"]))
    if phase == "post":
        play.completed_at = now()
    try:
        db.commit()
    except IntegrityError:  # double click: the first one already saved
        db.rollback()
        raise HTTPException(409, "This quiz was already submitted")
    return {"stage": "emails" if phase == "pre" else "done"}


@app.get("/api/sessions/{session_id}/emails")
def get_emails(session_id: str, db: Session = Depends(get_db)):
    require_stage(find_session(session_id, db), "emails", "post", "done")
    return [public_email(email) for email in EMAILS.values()]


@app.post("/api/sessions/{session_id}/emails/{email_id}")
def submit_email(session_id: str, email_id: int, body: EmailSubmission, db: Session = Depends(get_db)):
    play = find_session(session_id, db)
    email = EMAILS.get(email_id)
    if email is None:
        raise HTTPException(404, "Email not found")
    saved = next((a for a in play.email_answers if a.email_id == email_id), None)
    if saved:  # the first answer counts
        return feedback_view(saved)
    require_stage(play, "emails")

    explanation = body.explanation.strip()
    allow_ai = ai_budget_left(db)
    db.rollback()  # free the database connection while the AI is thinking
    result = tutor.grade(email, body.said_phishing, explanation, allow_ai)
    answer = EmailAnswer(
        session_id=session_id, email_id=email_id, said_phishing=body.said_phishing,
        explanation=explanation, is_correct=body.said_phishing == email["is_phishing"],
        clues_found=result.clues_found, feedback=result.feedback, feedback_source=result.source,
        mistake_type=tutor.mistake_type(email, body.said_phishing, result.clues_found))
    db.add(answer)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        answer = db.scalar(select(EmailAnswer).where(
            EmailAnswer.session_id == session_id, EmailAnswer.email_id == email_id))
    return feedback_view(answer)


@app.get("/api/sessions/{session_id}/results")
def get_results(session_id: str, db: Session = Depends(get_db)):
    play = find_session(session_id, db)
    require_stage(play, "done")
    by_phase = {"pre": {}, "post": {}}
    review = []
    for a in sorted(play.quiz_answers, key=lambda a: (a.phase != "pre", a.question_index)):
        by_phase[a.phase][a.skill] = a.is_correct
        if not a.is_correct:
            q = FORMS[form_for(play, a.phase)][a.question_index]
            review.append({"phase": a.phase, "question": q["question"],
                           "your_answer": q["options"][a.choice], "right_answer": q["options"][q["answer"]]})
    return {
        "quiz_total": len(FORMS["A"]),
        "pre_score": sum(by_phase["pre"].values()),
        "post_score": sum(by_phase["post"].values()),
        "email_score": sum(a.is_correct for a in play.email_answers),
        "email_total": len(EMAILS),
        "skills": [{"name": SKILLS[s], "pre": by_phase["pre"][s], "post": by_phase["post"][s]}
                   for s in by_phase["pre"]],
        "review": review,
    }


@app.get("/health")
def health():
    return {"ok": True, "ai_feedback": tutor.ai_available()}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")
