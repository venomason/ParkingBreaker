"""An earlier fine, hearing deposit or plan can only have its own verified filing effect."""

from dataclasses import replace

import pytest

from parkingbreaker.research.payment_effects import (
    PaymentAction,
    PaymentCondition,
    PaymentEffect,
    PaymentOutcome,
    evaluate_payment_rule,
)
from parkingbreaker.research.sources import AuthorityClass
from samples import source
from test_t21_payment_policy import DEPOSIT, FINE, HEADING, PLAN, SCOPE, rule


@pytest.mark.parametrize("action", ["fine", "deposit", "installments"])
@pytest.mark.parametrize("answer", ["unanswered", "unknown", "yes", "no"])
@pytest.mark.parametrize("source_state", ["official", "secondary", "unmatched-bytes"])
@pytest.mark.parametrize("stage", ["same-stage", "other-stage"])
@pytest.mark.parametrize("issuer", ["same-issuer", "other-issuer"])
def test_only_matching_prior_action_changes_review(
    action: str, answer: str, source_state: str, stage: str, issuer: str
) -> None:
    quote, kind, effect, condition, question = {
        "fine": (
            FINE,
            PaymentAction.FINE_PAYMENT,
            PaymentEffect.EXPLICIT_REVIEW_BAR,
            PaymentCondition.ACTION_OCCURRED,
            "PAID_FINE",
        ),
        "deposit": (
            DEPOSIT,
            PaymentAction.HEARING_DEPOSIT,
            PaymentEffect.REQUIRED_DEPOSIT,
            PaymentCondition.ACTION_REQUIRED,
            "PAID_HEARING_DEPOSIT",
        ),
        "installments": (
            PLAN,
            PaymentAction.PLAN_ENROLLMENT,
            PaymentEffect.EXPLICIT_REVIEW_BAR,
            PaymentCondition.ACTION_OCCURRED,
            "ENTERED_PLAN",
        ),
    }[action]
    instruction = rule(quote, kind, effect, condition)
    page = source(HEADING + quote)
    if source_state == "secondary":
        page = replace(page, authority_class=AuthorityClass.SECONDARY)
    elif source_state == "unmatched-bytes":
        page = source(HEADING + "Revised instructions from a different version.")
    requested = SCOPE
    if stage == "other-stage":
        requested = replace(requested, stage="administrative hearing")
    if issuer == "other-issuer":
        requested = replace(requested, issuer="us-ca-oakland")
    value = {"yes": True, "no": False}.get(answer)
    outcome = evaluate_payment_rule(
        instruction, (page,), requested, action_occurred=value, answered=answer != "unanswered"
    )
    if (source_state, stage, issuer) != (
        "official",
        "same-stage",
        "same-issuer",
    ) or answer == "unknown":
        expected = PaymentOutcome.UNRESOLVED
    elif answer == "unanswered":
        expected = PaymentOutcome.ASK_CUSTOMER
    elif action == "deposit":
        expected = (
            PaymentOutcome.NO_ADDITIONAL_GATE if answer == "yes" else PaymentOutcome.UNRESOLVED
        )
    else:
        expected = (
            PaymentOutcome.REVIEW_BAR if answer == "yes" else PaymentOutcome.NO_ADDITIONAL_GATE
        )
    assert outcome.outcome is expected
    assert (outcome.question.value if outcome.question else None) == (
        question if expected is PaymentOutcome.ASK_CUSTOMER else None
    )
    assert outcome.official_quote == (quote if expected is PaymentOutcome.REVIEW_BAR else None)
