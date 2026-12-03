"""Interpret historical notice dates against the immutable confirmed intake."""

from dataclasses import replace

from parkingbreaker.api.schemas import SubmitIntake
from parkingbreaker.intake_store import IntakeRecord, SavedResearch
from parkingbreaker.research.resolution import ResearchAnswers, printed_instruction_digest
from parkingbreaker.research_records import decode_answers


def instruction_check(intake: SubmitIntake) -> str | None:
    review = intake.printed_instructions
    if review is None or review.state == "NONE":
        return None
    return "UNREADABLE" if review.state == "UNREADABLE" else printed_instruction_digest(review.text)


def filing_answers(saved: SavedResearch, intake: IntakeRecord) -> ResearchAnswers:
    answers = decode_answers(saved.answers_json)
    submitted = SubmitIntake.model_validate_json(intake.intake_json)
    answers = replace(answers, printed_instruction_check=instruction_check(submitted))
    if answers.notice_issue_date is not None:
        ticket = submitted.ticket
        # Earlier versions copied the issue date into an absent notice date.
        # The immutable intake distinguishes a genuine same-day notice.
        if ticket.notice_date is None and answers.notice_issue_date == ticket.issue_date:
            return replace(answers, notice_issue_date=None)
    return answers
