"""Boston + Chicago paid launch allowlist at intake."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from parkingbreaker.agencies import ResolvedAgency
from parkingbreaker.case_state import HardStop, StopFamily
from parkingbreaker.launch_cities import is_saugus_qualification_agency
from parkingbreaker.service_policy import (
    LAUNCH_ALLOWLIST,
    LAUNCH_EXCLUSION_DETAIL,
    SERVICE_CONTROL,
    STATE_BASIS,
    IntakeSupport,
    IntakeSupportResult,
    IssuerKind,
    intake_support_check,
    on_launch_allowlist,
)
from samples import SAN_FRANCISCO

TODAY = date(2026, 10, 15)
ISSUED = date(2026, 10, 10)
BOSTON = replace(
    SAN_FRANCISCO,
    id="MA:boston.gov",
    name="City of Boston",
    state="MA",
    official_domains=("boston.gov",),
    deciding_body="Boston Parking Clerk",
    basis_key="MA",
)
CHICAGO = replace(
    SAN_FRANCISCO,
    id="IL:chicago.gov",
    name="City of Chicago",
    state="IL",
    official_domains=("chicago.gov",),
    deciding_body="Department of Administrative Hearings",
    basis_key="IL",
)
SAUGUS = replace(
    SAN_FRANCISCO,
    id="MA:saugus-ma.gov",
    name="Town of Saugus",
    state="MA",
    official_domains=("saugus-ma.gov",),
    deciding_body="Parking Officer",
    basis_key="MA",
)
LADOT = replace(
    SAN_FRANCISCO,
    id="CA:ladot.lacity.gov",
    name="Los Angeles Department of Transportation",
    official_domains=("lacity.gov",),
    deciding_body="LADOT Parking Violations Bureau",
)


def check(
    agency: ResolvedAgency | None,
    kind: IssuerKind = IssuerKind.GOVERNMENT,
    allowlist: frozenset[str] = LAUNCH_ALLOWLIST,
) -> IntakeSupportResult:
    return intake_support_check(
        agency, kind, STATE_BASIS, SERVICE_CONTROL, ISSUED, None, TODAY, launch_allowlist=allowlist
    )


@pytest.mark.parametrize("agency", [BOSTON], ids=["boston"])
def test_paid_launch_cities_are_served(agency: ResolvedAgency) -> None:
    assert check(agency).status is IntakeSupport.SUPPORTED


def test_chicago_is_excluded_until_its_address_is_verified() -> None:
    """Chicago is paused with an unverified address, so it is never served."""
    assert not on_launch_allowlist(CHICAGO, LAUNCH_ALLOWLIST)
    result = check(CHICAGO)
    assert result.status is IntakeSupport.BUSINESS_EXCLUSION
    assert result.detail == LAUNCH_EXCLUSION_DETAIL


def test_saugus_is_qualification_only_not_on_paid_allowlist() -> None:
    assert is_saugus_qualification_agency(SAUGUS)
    assert not on_launch_allowlist(SAUGUS, LAUNCH_ALLOWLIST)
    assert check(SAUGUS).detail == LAUNCH_EXCLUSION_DETAIL


def test_other_agencies_get_launch_exclusion() -> None:
    result = check(LADOT)
    assert result.status is IntakeSupport.BUSINESS_EXCLUSION
    assert result.family is StopFamily.BUSINESS_EXCLUSION
    assert result.detail == LAUNCH_EXCLUSION_DETAIL


def test_allowlist_runs_before_state_basis_check() -> None:
    result = intake_support_check(
        LADOT,
        IssuerKind.GOVERNMENT,
        {},
        SERVICE_CONTROL,
        ISSUED,
        None,
        TODAY,
        launch_allowlist=LAUNCH_ALLOWLIST,
    )
    assert result.detail == LAUNCH_EXCLUSION_DETAIL
    assert result.hard_stop is not HardStop.S6
