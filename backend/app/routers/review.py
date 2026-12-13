from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_client import RESULT_FOR_DECISION, latest_report, run_verification, start_verification
from app.audit import log_action
from app.database import get_db
from app.deps import require_staff
from app.models import Application, ApplicationStatus, Decision, DecisionType, User
from app.routers.applications import to_detail, to_out
from app.schemas import ApplicationDetailOut, ApplicationOut, DecisionIn

router = APIRouter(prefix="/api/review", tags=["review"])

OPEN_STATUSES = [ApplicationStatus.submitted, ApplicationStatus.in_review]

DECISION_TO_STATUS = {
    DecisionType.accept: ApplicationStatus.accepted,
    DecisionType.reject: ApplicationStatus.rejected,
    DecisionType.request_documents: ApplicationStatus.needs_documents,
}

SORT_OPTIONS = {
    "oldest": Application.submitted_at.asc(),
    "newest": Application.submitted_at.desc(),
    "programme": Application.programme.asc(),
}


@router.get("/queue", response_model=list[ApplicationOut])
def review_queue(
    status_filter: ApplicationStatus | None = Query(default=None, alias="status"),
    programme: str | None = None,
    mine: bool = False,
    sort: str = "oldest",
    db: Session = Depends(get_db),
    user: User = Depends(require_staff),
):
    """Work queue for reviewers. Without a status filter it shows all open applications."""
    query = select(Application)
    if status_filter:
        query = query.where(Application.status == status_filter)
    else:
        query = query.where(Application.status.in_(OPEN_STATUSES))
    if programme:
        query = query.where(Application.programme.ilike(f"%{programme}%"))
    if mine:
        query = query.where(Application.reviewer_id == user.id)
    query = query.order_by(SORT_OPTIONS.get(sort, SORT_OPTIONS["oldest"]), Application.id)
    applications = [to_out(a, include_ai=True) for a in db.scalars(query).all()]
    if sort == "ai":  # problems first: rejected, needs review, not checked yet, verified
        order = {"rejected": 0, "needs_review": 1, None: 2, "verified": 3}
        applications.sort(key=lambda a: order.get(a.ai_result, 2))
    return applications


def get_open_application(db: Session, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    if app.status not in OPEN_STATUSES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This application is not open for review")
    return app


@router.post("/applications/{app_id}/start", response_model=ApplicationDetailOut)
def start_review(app_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    """Assigns the application to the current reviewer, so others see it is in progress."""
    app = get_open_application(db, app_id)
    if app.reviewer_id and app.reviewer_id != user.id and app.status == ApplicationStatus.in_review:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Already in review by {app.reviewer.full_name}")
    app.reviewer_id = user.id
    app.status = ApplicationStatus.in_review
    log_action(db, user.id, "review_started", "application", app.id, commit=False)
    db.commit()
    return to_detail(db, app, include_ai=True)


@router.post("/applications/{app_id}/decision", response_model=ApplicationDetailOut)
def make_decision(app_id: int, data: DecisionIn, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    app = get_open_application(db, app_id)
    comment = data.comment.strip()
    if data.decision != DecisionType.accept and not comment:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please write a comment for the applicant")

    # the reviewer can always decide differently from the AI, but has to say why (US-10)
    report = latest_report(app)
    ai_result = report.result if report and report.status == "done" else None
    if ai_result and ai_result != RESULT_FOR_DECISION[data.decision.value]:
        if not comment:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"The AI result was '{ai_result.replace('_', ' ')}'. Please explain why you decide differently.",
            )
        log_action(
            db,
            user.id,
            "ai_override",
            "application",
            app.id,
            f"AI: {ai_result}, reviewer: {data.decision.value}. {comment}",
            commit=False,
        )

    db.add(Decision(application_id=app.id, reviewer_id=user.id, decision=data.decision, comment=comment))
    app.status = DECISION_TO_STATUS[data.decision]
    app.reviewer_id = user.id
    log_action(db, user.id, f"decision_{data.decision.value}", "application", app.id, comment, commit=False)
    db.commit()
    db.refresh(app)
    return to_detail(db, app, include_ai=True)


@router.post("/applications/{app_id}/verify", response_model=ApplicationDetailOut)
def rerun_ai_verification(
    app_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_staff),
):
    """Runs the AI check again, e.g. after the knowledge base or the prompts were changed."""
    app = db.get(Application, app_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    if not app.documents:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The application has no documents")
    report = latest_report(app)
    if report and report.status == "running":
        raise HTTPException(status.HTTP_409_CONFLICT, "The AI check is already running")
    log_action(db, user.id, "ai_verification_requested", "application", app.id, commit=False)
    background_tasks.add_task(run_verification, start_verification(db, app).id)
    db.refresh(app)
    return to_detail(db, app, include_ai=True)
