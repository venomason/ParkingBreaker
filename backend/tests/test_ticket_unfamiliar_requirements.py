"""Previously unseen requirements, with and without related customer context."""

import json
from collections.abc import Callable

import pytest

from parkingbreaker.case_state import ResearchComplete
from parkingbreaker.customer_checkout import _advance_unasked_questions
from parkingbreaker.research.questions import FactKey
from parkingbreaker.research.resolution import (
    ResearchAnswers,
    VehicleRelationship,
    resolution_event,
)
from test_research_fulfilment import with_requirement


@pytest.mark.parametrize("owner", [True, False], ids=["owner", "driver"])
@pytest.mark.parametrize(
    "instruction",
    [
        "Include a certified translation of the attached evidence.",
        "Include an original embossed accessibility eligibility certificate.",
        "Include a lunar-green certification slip from the issuing office.",
    ],
    ids=["translation", "access-certificate", "unseen-slip"],
)
def test_uncatalogued_mandatory_item(
    instruction: str, owner: bool, record_property: Callable[[str, str], None]
) -> None:
    result = with_requirement(FactKey.REQUIRED_ITEMS, instruction, instruction)
    answers = ResearchAnswers(
        vehicle_relationship=VehicleRelationship.REGISTERED_OWNER
        if owner
        else VehicleRelationship.DRIVER_NOT_OWNER
    )
    resolution = result.resolve(_advance_unasked_questions(result, answers))
    assert not resolution.research_complete
    assert not isinstance(resolution_event(resolution), ResearchComplete)
    assert not any(f.key is FactKey.REQUIRED_ITEMS for f in resolution.fulfilled_requirements)
    record_property(
        "observed",
        json.dumps(
            {
                "ready": resolution.ready,
                "event": type(resolution_event(resolution)).__name__,
                "pending": [p.fact.value for p in resolution.pending],
            }
        ),
    )
