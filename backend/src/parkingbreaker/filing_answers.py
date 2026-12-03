"""Interpret historical notice dates against the immutable confirmed intake."""

from dataclasses import replace

from parkingbreaker.api.schemas import SubmitIntake
from parkingbreaker.intake_store import IntakeRecord, SavedResearch
from parkingbreaker.research.resolution import ResearchAnswers
from parkingbreaker.research_records import decode_answers


def filing_answers(saved: SavedResearch, intake: IntakeRecord) -> ResearchAnswers:
    answers = decode_answers(saved.answers_json)
    if answers.notice_issue_date is not None:
        ticket = SubmitIntake.model_validate_json(intake.intake_json).ticket
        # Earlier versions copied the issue date into an absent notice date.
        # The immutable intake distinguishes a genuine same-day notice.
        if ticket.notice_date is None and answers.notice_issue_date == ticket.issue_date:
            return replace(answers, notice_issue_date=None)
    return answers
