"""Keep the external alert tied to the actual HTTPS probe and verified recipients."""

from copy import deepcopy

import pytest
from parkingbreaker_uptime import (
    PROJECT,
    PROJECT_NUMBER,
    policy_request,
    uptime_request,
)


def readbacks():
    return (
        {
            **uptime_request(),
            "name": f"projects/{PROJECT}/uptimeCheckConfigs/fixture-check",
        },
        {
            "name": f"projects/{PROJECT}/notificationChannels/123",
            "type": "email",
            "enabled": True,
            "verificationStatus": "VERIFIED",
        },
    )


def test_alert_requires_two_failed_locations_and_notifies_recovery():
    check, channel = readbacks()
    assert check["httpCheck"] == {
        "requestMethod": "GET",
        "useSsl": True,
        "validateSsl": True,
        "path": "/api/health",
        "port": 443,
        "acceptedResponseStatusCodes": [{"statusValue": 200}],
    }
    assert check["contentMatchers"][0]["jsonPathMatcher"]["jsonPath"] == "$.status"
    policy = policy_request(check, [channel])
    (condition,) = policy["conditions"]
    rules = condition["conditionThreshold"]
    assert 'metric.label.check_id="fixture-check"' in rules["filter"]
    assert rules["comparison"] == "COMPARISON_GT" and rules["thresholdValue"] == 1
    assert rules["aggregations"][0]["crossSeriesReducer"] == "REDUCE_COUNT_FALSE"
    assert policy["notificationChannels"] == [channel["name"]]
    assert policy["alertStrategy"]["notificationPrompts"] == ["OPENED", "CLOSED"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("useSsl", False),
        ("validateSsl", False),
        ("path", "/"),
        ("requestMethod", "POST"),
        ("acceptedResponseStatusCodes", [{"statusValue": 202}]),
    ],
)
def test_wrong_effective_health_request_cannot_produce_alert_policy(key, value):
    check, channel = readbacks()
    check["httpCheck"][key] = value
    with pytest.raises(ValueError, match="uptime check differs"):
        policy_request(check, [channel])


@pytest.mark.parametrize(
    ("location", "value"),
    [
        ("host", "example.test"),
        ("regions", ["USA_OREGON"]),
        ("matcher", []),
        ("project", "projects/other/uptimeCheckConfigs/fixture-check"),
    ],
)
def test_wrong_check_cannot_produce_alert_policy(location, value):
    check, channel = readbacks()
    if location == "host":
        check["monitoredResource"]["labels"]["host"] = value
    else:
        key = {
            "regions": "selectedRegions",
            "matcher": "contentMatchers",
            "project": "name",
        }[location]
        check[key] = value
    with pytest.raises(ValueError):
        policy_request(check, [channel])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("enabled", False),
        ("verificationStatus", "UNVERIFIED"),
        ("type", "sms"),
        ("name", "projects/other/notificationChannels/123"),
    ],
)
def test_wrong_channel_cannot_receive_alert(key, value):
    check, channel = readbacks()
    with pytest.raises(ValueError, match="verified email"):
        policy_request(check, [{**channel, key: value}])


def test_missing_and_duplicate_channels_are_refused():
    check, channel = readbacks()
    for channels in ([], [channel, deepcopy(channel)]):
        with pytest.raises(ValueError, match="distinct verified"):
            policy_request(check, channels)


def test_parkingbreaker_project_number_from_api_is_equivalent():
    check, channel = readbacks()
    channel["name"] = channel["name"].replace(PROJECT, PROJECT_NUMBER)
    check["name"] = check["name"].replace(PROJECT, PROJECT_NUMBER)
    assert policy_request(check, [channel])["notificationChannels"] == [channel["name"]]


def test_hidden_authentication_changes_health_request():
    check, channel = readbacks()
    check["httpCheck"]["serviceAgentAuthentication"] = {"type": "OIDC_TOKEN"}
    with pytest.raises(ValueError, match="uptime check differs"):
        policy_request(check, [channel])
