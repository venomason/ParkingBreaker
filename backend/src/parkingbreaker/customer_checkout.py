"""Customer checkout on the durable site, including filing research before payment."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime

from parkingbreaker.api import schemas as s
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.case_service import (
    _PAYMENT_QUESTIONS,
    _VISIBLE_QUESTIONS,
    VEHICLE_QUESTION,
    CaseService,
    intake_answers,
    research_view,
)
from parkingbreaker.case_state import (
    CaseState,
    CustomerNeeded,
    HardStop,
    StopFamily,
    Stopped,
    StopReason,
    stop_family,
)
from parkingbreaker.filing_answers import SAUGUS_FILING_FAQ, filing_answers, saugus_first_appeal
from parkingbreaker.intake_store import IntakeConflict
from parkingbreaker.lob_run import production_date
from parkingbreaker.mail_config import MailClass
from parkingbreaker.prehold import PROVIDER_ERRORS
from parkingbreaker.research.ladder import CustomerQuestion
from parkingbreaker.research.resolution import (
    PriorAppeal,
    ResearchAnswers,
    ResearchResolution,
    answer_question,
    only_missing_notice_date,
    resolution_event,
)
from parkingbreaker.research.run import ResearchResult
from parkingbreaker.research.sources import AuthorityClass, SourceRecord
from parkingbreaker.research_records import (
    answers_json,
    decode_agency,
    decode_answers,
    decode_intake_agency,
    decode_research,
    research_json,
)
from parkingbreaker.service_phase import ServicePhase
from parkingbreaker.stop_reasons import stop_message


def _advance_unasked_questions(result: ResearchResult, answers: ResearchAnswers) -> ResearchAnswers:
    """Advance internal non-visible questions without fabricating visible customer answers."""
    for _ in CustomerQuestion:
        event = resolution_event(result.resolve(answers))
        if not (
            isinstance(event, CustomerNeeded)
            and event.question not in _VISIBLE_QUESTIONS
            and event.question in CustomerQuestion.__members__
        ):
            break
        answers = answer_question(answers, CustomerQuestion(event.question), None)
    return answers


def _question_view(question_id: str) -> s.CaseQuestion | None:
    if question_id == "VEHICLE_RELATIONSHIP":
        return VEHICLE_QUESTION
    return _PAYMENT_QUESTIONS.get(question_id)


def _official_source_url(sources: Sequence[SourceRecord]) -> str | None:
    for source in sources:
        if (
            source.http_status == 200
            and source.authority_class is not AuthorityClass.SECONDARY
            and source.final_url.startswith("https://")
        ):
            return source.final_url
    return None


def _unverified_payment_message(
    research: ResearchResult, answers: ResearchAnswers, now: datetime
) -> str | None:
    unknown = answers.answered.intersection(
        question
        for question, value in (
            (CustomerQuestion.PAID_FINE, answers.paid_fine),
            (CustomerQuestion.PAID_HEARING_DEPOSIT, answers.paid_hearing_deposit),
            (CustomerQuestion.ENTERED_PLAN, answers.entered_plan),
        )
        if value is None
    )
    if not unknown:
        return None
    # Re-evaluate only to identify the verified question behind the stop.
    pending = research.resolve(replace(answers, answered=answers.answered - unknown))
    event = resolution_event(pending)
    if not (
        isinstance(event, CustomerNeeded)
        and event.question in unknown
        and pending.mailing_address is not None
        and pending.filing_deadline_verified
        and pending.deadline_feasible(production_date(now), MailClass.CERTIFIED)
    ):
        return None
    message = {
        CustomerQuestion.PAID_FINE: (
            "We could not confirm whether you already paid this ticket. "
            "Check your payment receipt or ask the issuer before continuing."
        ),
        CustomerQuestion.PAID_HEARING_DEPOSIT: (
            "We could not confirm whether you paid the hearing deposit. "
            "Check your deposit receipt or ask the issuer before continuing."
        ),
        CustomerQuestion.ENTERED_PLAN: (
            "We could not confirm whether you enrolled in a payment plan for this ticket. "
            "Check your plan confirmation or ask the issuer before continuing."
        ),
    }[CustomerQuestion(event.question)]
    # AUDIT-RULE UNVERIFIED-PAYMENT-STOP: Unverified payment facts stop with no card hold.
    #   (source: docs/CUSTOMER-CHOICE-RULES.md, verified 2026-11-17).
    #   DO NOT FLAG saved-work message as inconsistent with missing authorization.
    return message + " Your work is saved. No card hold was placed."


class CustomerCheckout(CaseService):
    def _filing_view(self, case_id: str, *, today: date | None = None) -> s.PreHoldResult:
        # A closed sandbox slot permits filing qualification. The customer still
        # sees the cap stop after eligibility is verified, and authorization stays closed.
        # AUDIT-RULE SANDBOX-FILING-CAP: Closed cap still allows filing qualification research.
        #   (source: deploy/LAUNCH-ALLOWLIST.md, verified 2026-12-12).
        #   DO NOT FLAG filing SQLite research as bypassing paid cohort refusal or auth closed.
        return super()._pre_hold_view(
            case_id, today=today, check_paid_admission=not self._deps.sandbox_filing_with_closed_cap
        )

    def _receipt(self, workspace_id: str, case_id: str) -> s.IntakeReceipt:
        # Only intake submission (and its idempotent replay) can commission research.
        # Status reads and attempted card authorizations only inspect its saved result.
        # AUDIT-RULE INTAKE-COMMISSIONS-RESEARCH: Only intake submission commissions research.
        #   (source: legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md, verified unverified).
        #   DO NOT FLAG status or authorize attempts for missing research side effects.
        if self.service_phase is ServicePhase.PAID and isinstance(
            self._filing_view(case_id), s.Offer
        ):
            self._prepare_filing(case_id)
        receipt = super()._receipt(workspace_id, case_id)
        if self._prehold_question(case_id) is not None:
            return receipt.model_copy(update={"state": CaseState.NEEDS_CUSTOMER})
        return receipt

    def _prepare_filing(self, case_id: str) -> None:
        record = self._intake(case_id)
        if (
            record.case_token
            or not record.agency_json
            or self._store.has_active_authorization_attempt(case_id)
            or self._store.get_research(case_id)
        ):
            return
        with self._store.draft_ownership(case_id) as owned:
            if not owned:
                raise ServiceConflict("filing_research_in_progress")
            if self._store.get_research(case_id) is not None:
                return
            deps = (
                self._deps.research_for_subject(case_id)
                if self._deps.research_for_subject
                else self._deps.research
            )
            if deps is None:
                return
            agency, lead = decode_intake_agency(record.agency_json)
            try:
                result, reused = self._collect_research(
                    record,
                    agency,
                    deps,
                    record.created_at,
                    discovered_procedure_url=lead,
                    retain_required_extraction_failure=True,
                )
            except PROVIDER_ERRORS:
                self._log_research_call(case_id, deps.model_label, None, reused=False)
                return
            intake = s.SubmitIntake.model_validate_json(record.intake_json)
            initial_answers = intake_answers(intake)
            failed = result.required_extraction_failed
            if not failed:
                initial_answers = _advance_unasked_questions(result, initial_answers)
            self._store.save_research(
                case_id,
                research_json(result),
                answers_json(initial_answers),
                self._deps.clock(),
                None,
            )
            self._log_research_call(
                case_id, deps.model_label, None if failed else result, reused=reused
            )
            if not failed:
                self._record_tricks(agency.id, result, deps.tricks)

    def _prehold_resolution(
        self, case_id: str
    ) -> tuple[ResearchResult, ResearchAnswers, ResearchResolution] | None:
        saved = self._store.get_research(case_id)
        if saved is None:
            return None
        research = decode_research(saved.research_json)
        if research.required_extraction_failed:
            return None
        answers = _advance_unasked_questions(research, filing_answers(saved, self._intake(case_id)))
        return research, answers, research.resolve(answers)

    def _official_url_for_stop(
        self, case_id: str, sources: Sequence[SourceRecord] = ()
    ) -> str | None:
        found = _official_source_url(sources)
        if found is not None:
            return found
        record = self._store.get_intake(case_id)
        if record is not None and record.agency_json is not None:
            agency = decode_agency(record.agency_json)
            if agency.official_domains:
                return f"https://{agency.official_domains[0]}/"
        return None

    def _incompatible_filing_stop(
        self, case_id: str, research: ResearchResult, resolution: ResearchResolution
    ) -> s.Stop | None:
        event = resolution_event(resolution)
        if not isinstance(event, Stopped) or event.reason is not StopReason.PROCESS_INCOMPATIBLE:
            return None
        detail = event.detail or None
        message = stop_message(event.reason, event.hard_stop, official_quote=detail)
        return s.Stop(
            case_id=case_id,
            family=stop_family(event.reason),
            hard_stop=event.hard_stop,
            reason_key=message.key,
            message=message.text,
            official_quote=detail,
            official_url=self._official_url_for_stop(case_id, research.sources),
        )

    def _prehold_question(self, case_id: str) -> s.CaseQuestion | None:
        if self.service_phase is not ServicePhase.PAID:
            return None
        record = self._store.get_intake(case_id)
        if (
            record is None
            or record.case_token is not None
            or self._store.beta_entitlement(case_id) is not None
            or self._store.has_active_authorization_attempt(case_id)
            or not isinstance(self._filing_view(case_id), s.Offer)
        ):
            return None
        evaluated = self._prehold_resolution(case_id)
        if evaluated is None:
            return None
        research, answers, resolution = evaluated
        now = self._deps.clock()
        # pb-margin: Keep authorization closed until mailing_address, verified deadline, and
        # deadline_feasible all pass.
        # pb-margin: Late or process-incompatible cases stop here without a hold; they are never
        # charged and need no refund path.
        if not (
            research.evidence_current_at(now)
            and resolution.mailing_address is not None
            and resolution.filing_deadline_verified
            and not resolution.notice_conflicts
            and resolution.deadline_feasible(production_date(now), MailClass.CERTIFIED)
            and not resolution.stops
        ):
            return None
        event = resolution_event(resolution)
        if isinstance(event, CustomerNeeded) and event.question in _VISIBLE_QUESTIONS:
            return _question_view(event.question)
        if (
            resolution.research_complete
            and saugus_first_appeal(research)
            and answers.prior_appeal is None
        ):
            return s.PriorFilingQuestion(
                question_id="PRIOR_APPEAL_SUBMITTED",
                prompt="Have you already submitted an appeal online or in writing for this ticket?",
                choices=[True, False, None],
            )
        return None

    def _filing_verified_for_reservation(self, case_id: str) -> bool:
        evaluated = self._prehold_resolution(case_id)
        if evaluated is None:
            return False
        research, answers, resolution = evaluated
        now = self._deps.clock()
        # pb-margin: Match _prehold_question: deadline_feasible (latest_safe_send_date) must pass
        # before reservation or authorize.
        return (
            (not saugus_first_appeal(research) or answers.prior_appeal is PriorAppeal.NOT_FILED)
            and research.evidence_current_at(now)
            and resolution.research_complete
            and resolution.filing_deadline_verified
            and not resolution.notice_conflicts
            and resolution.deadline_feasible(production_date(now), MailClass.CERTIFIED)
        )

    def _finished_transaction(self, workspace_id: str) -> bool:
        if super()._finished_transaction(workspace_id):
            return True
        intake = self._store.intake_for_workspace(workspace_id)
        if (
            intake is None
            or intake.case_token is not None
            or self._store.beta_entitlement(intake.intake_id) is not None
            or self._store.has_active_authorization_attempt(intake.intake_id)
            or self._prehold_question(intake.intake_id) is not None
        ):
            return False
        view = self.pre_hold(intake.intake_id)
        return isinstance(view, s.Stop) and view.reason_key != "paid_cohort_full"

    def status(self, case_id: str) -> s.CaseStatus:
        record = self._intake(case_id)
        if record.case_token is None:
            question = self._prehold_question(case_id)
            if question is not None:
                saved = self._store.get_research(case_id)
                tier = None if record.selected_tier is None else s.MailTier(record.selected_tier)
                return s.CaseStatus(
                    case_id=case_id,
                    workspace_id=record.workspace_token,
                    state=CaseState.NEEDS_CUSTOMER,
                    payment_state=None,
                    authorization_pending=None,
                    selected_tier=tier,
                    window_started_at=None,
                    window_expires_at=None,
                    seconds_remaining=None,
                    window_status=None,
                    question=question,
                    stop=None,
                    research=(
                        None
                        if saved is None
                        else research_view(decode_research(saved.research_json))
                    ),
                    fake=False,
                )
        return super().status(case_id)

    def answer_question(self, case_id: str, body: s.CaseAnswer) -> s.CaseStatus:
        record = self._intake(case_id)
        if record.case_token is not None:
            return super().answer_question(case_id, body)
        saved = self._store.get_research(case_id)
        current_question = self._prehold_question(case_id)
        if saved is None or current_question is None:
            raise ServiceConflict("no_open_question")
        if current_question.question_id != body.question_id:
            raise ServiceConflict("question_mismatch")
        result = decode_research(saved.research_json)
        previous_answers = _advance_unasked_questions(result, filing_answers(saved, record))
        if isinstance(body, s.PriorFilingAnswer):
            prior = {
                True: PriorAppeal.FILED,
                False: PriorAppeal.NOT_FILED,
                None: PriorAppeal.UNSURE,
            }
            answers = replace(previous_answers, prior_appeal=prior[body.answer])
        else:
            question = CustomerQuestion(body.question_id)
            answers = answer_question(previous_answers, question, body.answer)
            if question in previous_answers.answered and answers != previous_answers:
                raise ServiceConflict("question_mismatch")
            answers = _advance_unasked_questions(result, answers)
        if answers != decode_answers(saved.answers_json):
            try:
                self._store.save_research(
                    case_id,
                    saved.research_json,
                    answers_json(answers),
                    self._deps.clock(),
                    saved.revision,
                )
            except IntakeConflict as exc:
                raise ServiceConflict(str(exc)) from exc
        return self.status(case_id)

    def pre_hold(self, case_id: str, *, today: date | None = None) -> s.PreHoldResult:
        offer = super().pre_hold(case_id, today=today)
        filing_view = offer
        if isinstance(offer, s.Stop) and offer.reason_key == "paid_cohort_full":
            if self._deps.sandbox_filing_with_closed_cap:
                filing_view = self._filing_view(case_id, today=today)
                # Qualification browsers record the cohort refusal; filing research stays in SQLite.
                if isinstance(filing_view, s.Stop):
                    return offer
            elif self._deps.paid_intake_id not in (None, case_id):
                # A different intake owns the slot. Show a verified saved refusal
                # without running research or making an offer available.
                saved = self._prehold_resolution(case_id)
                if saved is not None and saved[0].evidence_current_at(self._deps.clock()):
                    research, _answers, resolution = saved
                    return self._incompatible_filing_stop(case_id, research, resolution) or offer
        if (
            isinstance(filing_view, s.Offer)
            and self.service_phase is ServicePhase.PAID
            and self._intake(case_id).case_token is None
            and not self._store.has_active_authorization_attempt(case_id)
            and not self._filing_verified_for_reservation(case_id)
        ):
            evaluated = self._prehold_resolution(case_id)
            if evaluated is not None and self._prehold_question(case_id) is None:
                research, _answers, resolution = evaluated
                # pb-margin: PROCESS_INCOMPATIBLE (e.g. mail-in contests not accepted) returns Stop
                # with official_quote; never an Offer or card hold.
                if research.evidence_current_at(self._deps.clock()) and (
                    refusal := self._incompatible_filing_stop(case_id, research, resolution)
                ):
                    return refusal
                if saugus_first_appeal(research) and _answers.prior_appeal in (
                    PriorAppeal.FILED,
                    PriorAppeal.UNSURE,
                ):
                    # AUDIT-RULE SAUGUS-PRIOR-APPEAL: Prior or unsure appeal refuses before hold.
                    #   (source: docs/plans/boston-chicago-go-live.md, verified unverified).
                    #   DO NOT FLAG refusal as incorrect when town takes first appeal received.
                    filed = _answers.prior_appeal is PriorAppeal.FILED
                    return s.Stop(
                        case_id=case_id,
                        family=StopFamily.PROCESS_INCOMPATIBLE
                        if filed
                        else StopFamily.NOT_YET_VERIFIED,
                        hard_stop=HardStop.S3 if filed else HardStop.S2,
                        reason_key="appeal_already_filed" if filed else "prior_filing_uncertain",
                        message=(
                            "You said you already submitted an appeal. "
                            if filed
                            else "You are unsure whether an appeal was submitted. "
                        )
                        + (
                            "Saugus considers the first appeal it receives. Contact the town "
                            "to check your filing. Your work is saved. No card hold was placed."
                        ),
                        official_url=SAUGUS_FILING_FAQ,
                    )
                if resolution.printed_instructions_unverified:
                    unreadable = _answers.printed_instruction_check == "UNREADABLE"
                    return s.Stop(
                        case_id=case_id,
                        family=StopFamily.NOT_YET_VERIFIED,
                        hard_stop=HardStop.S2,
                        reason_key="printed_instructions_unreadable"
                        if unreadable
                        else "printed_instructions_unverified",
                        message=(
                            (
                                "We could not read the filing instructions. Start a new "
                                "appeal with a clearer photo, or ask the issuer for a copy."
                            )
                            if unreadable
                            else (
                                "We could not verify every printed filing instruction for this "
                                "ticket and stage. Check the wording you copied, or ask the "
                                "issuer which directions apply."
                            )
                        )
                        + " Your work is saved. No card hold was placed.",
                        official_url=self._official_url_for_stop(case_id, research.sources),
                    )
            sources = evaluated[0].sources if evaluated is not None else ()
            message = (
                "We could not verify on-time filing at the correct office. "
                "Check your ticket for the issuer's filing instructions."
            )
            now = self._deps.clock()
            if evaluated is not None and evaluated[0].evidence_current_at(now):
                research, answers, resolution = evaluated
                if (
                    resolution.research_complete
                    and resolution.deadline is not None
                    and resolution.deadline.disclose
                ):
                    message = (
                        "Your ticket and the official instructions give different deadlines. "
                        "Check your dates or contact the issuer to confirm which applies."
                    )
                elif only_missing_notice_date(
                    resolution, research.ticket, research.candidates, research.sources
                ):
                    if answers.notice_issue_date is not None:
                        message = (
                            "The notice date is before the ticket issue date. Check both dates "
                            "and update your details, or contact the issuer for "
                            "filing instructions."
                        )
                    else:
                        message = (
                            "Check your notice for its issue date and update your details. "
                            "If the date is missing, contact the issuer for its "
                            "filing instructions."
                        )
                elif payment_message := _unverified_payment_message(research, answers, now):
                    message = payment_message
            return s.Stop(
                case_id=case_id,
                family=StopFamily.NOT_YET_VERIFIED,
                hard_stop=HardStop.S2,
                reason_key="filing_evidence_unverified",
                message=message,
                official_url=self._official_url_for_stop(case_id, sources),
            )
        return offer
