"""Only a correctly completed, officially scoped form may enter an approved packet."""

from dataclasses import replace

import pytest

from item2_helpers import agency_form, form_case
from parkingbreaker.appeal.adoption import adopt
from parkingbreaker.appeal.letter import enclosure_line
from parkingbreaker.appeal.packet import PacketError, approval_gate, build_packet
from parkingbreaker.research.fakes import fixed_clock
from parkingbreaker.research.sources import AuthorityClass
from test_appeal_packet import AT, CITATION, EVIDENCE, letter_text


@pytest.mark.parametrize("issuer", ["matched", "other"])
@pytest.mark.parametrize("stage", ["initial", "later"])
@pytest.mark.parametrize("source", ["verified", "secondary", "changed-hash"])
@pytest.mark.parametrize("fields", ["complete", "blank", "different-citation"])
@pytest.mark.parametrize("exhibits", [False, True], ids=["ticket-only", "with-exhibits"])
def test_exact_form_in_customer_packet(
    issuer: str, stage: str, source: str, fields: str, exhibits: bool
) -> None:
    research, plan, form = form_case()
    if issuer == "other":
        research = replace(research, ticket=replace(research.ticket, jurisdiction="US-CA-Oakland"))
    if stage == "later":
        research = replace(
            research, ticket=replace(research.ticket, stage="administrative hearing")
        )
    page = research.sources[-1]
    if source == "secondary":
        page = replace(page, authority_class=AuthorityClass.SECONDARY)
    elif source == "changed-hash":
        page = replace(page, sha256="0" * 64)
    research = replace(research, sources=(*research.sources[:-1], page))
    if fields == "blank":
        form = agency_form(filled=False)
    elif fields == "different-citation":
        plan = replace(plan, customer_fields=(("citation_number", "SF-112233"),))
    attachments = EVIDENCE if exhibits else []
    text = (
        letter_text()
        + "\n\n"
        + str(
            enclosure_line(
                True, len(attachments), required_forms=("Parking Citation Initial Review Form",)
            )
        )
    )
    eligible = (issuer, stage, source, fields) == ("matched", "initial", "verified", "complete")
    if not eligible:
        with pytest.raises(PacketError, match="field mapping"):
            build_packet(
                text,
                CITATION,
                attachments,
                AT,
                research=research,
                packet_plan=plan,
                completed_forms=[form],
            )
        return
    packet = build_packet(
        text, CITATION, attachments, AT, research=research, packet_plan=plan, completed_forms=[form]
    )
    assert packet.page_count == 3 + len(attachments)
    approval_gate(
        adopt(text, "customer", fixed_clock(AT)), packet, research=research, packet_plan=plan
    )
