"""Render Cloud Monitoring requests for ParkingBreaker's public HTTPS check."""

import argparse
import json
import re
from pathlib import Path

PROJECT = "neuraldraft-parkingbreaker"
PROJECT_NUMBER = "1096198865501"
PROJECT_RESOURCE = rf"projects/(?:{PROJECT}|{PROJECT_NUMBER})"
HOST = "parkingbreaker.com"
DRILL_HOST = "qual.parkingbreaker.com"
HEALTH_PATH = "/api/health"
CHECK_NAME = "ParkingBreaker public API health"
DRILL_SUFFIX = " (outage drill)"


def uptime_request(*, drill=False):
    return {
        "displayName": CHECK_NAME + (DRILL_SUFFIX if drill else ""),
        "monitoredResource": {
            "type": "uptime_url",
            "labels": {"host": DRILL_HOST if drill else HOST},
        },
        "httpCheck": {
            "requestMethod": "GET",
            "useSsl": True,
            "validateSsl": True,
            "path": HEALTH_PATH,
            "port": 443,
            "acceptedResponseStatusCodes": [{"statusValue": 200}],
        },
        "period": "60s",
        "timeout": "10s",
        "checkerType": "STATIC_IP_CHECKERS",
        "selectedRegions": ["USA"],
        "contentMatchers": [
            {
                "content": "ok",
                "matcher": "MATCHES_JSON_PATH",
                "jsonPathMatcher": {
                    "jsonPath": "$.status",
                    "jsonMatcher": "EXACT_MATCH",
                },
            }
        ],
    }


def policy_request(check, channels, *, drill=False):
    name = check.get("name", "")
    match = re.fullmatch(
        rf"{PROJECT_RESOURCE}/uptimeCheckConfigs/([a-zA-Z0-9_-]+)", name
    )
    if match is None:
        raise ValueError("Expected a readback from the approved Monitoring project.")
    desired = uptime_request(drill=drill)
    resource = check.get("monitoredResource", {})
    http = check.get("httpCheck", {})
    if (
        resource.get("type") != desired["monitoredResource"]["type"]
        or resource.get("labels", {}).get("host")
        != desired["monitoredResource"]["labels"]["host"]
        or check.get("disabled", False) is not False
        or check.get("isInternal", False) is not False
        or bool(check.get("internalCheckers"))
        or any(http.get(key) != value for key, value in desired["httpCheck"].items())
        or any(
            http.get(key)
            for key in ("authInfo", "serviceAgentAuthentication", "body", "headers")
        )
        or any(
            check.get(key) != desired[key]
            for key in (
                "displayName",
                "period",
                "timeout",
                "checkerType",
                "selectedRegions",
                "contentMatchers",
            )
        )
    ):
        raise ValueError(
            "The uptime check differs from the approved public health request."
        )

    channel_names = []
    for channel in channels:
        channel_name = channel.get("name", "")
        if (
            not re.fullmatch(
                rf"{PROJECT_RESOURCE}/notificationChannels/[1-9][0-9]*", channel_name
            )
            or channel.get("type") != "email"
            or channel.get("enabled") is not True
            or channel.get("verificationStatus") != "VERIFIED"
        ):
            raise ValueError(
                "Expected enabled and verified email channel readbacks in this project."
            )
        channel_names.append(channel_name)
    if not channel_names or len(channel_names) != len(set(channel_names)):
        raise ValueError("Supply at least one distinct verified responder channel.")

    return {
        "displayName": "ParkingBreaker public API unavailable"
        + (DRILL_SUFFIX if drill else ""),
        "combiner": "OR",
        "enabled": True,
        "notificationChannels": channel_names,
        "alertStrategy": {"notificationPrompts": ["OPENED", "CLOSED"]},
        "conditions": [
            {
                "displayName": "Two locations report failed public health checks",
                "conditionThreshold": {
                    "filter": 'metric.type="monitoring.googleapis.com/uptime_check/check_passed"'
                    f' AND metric.label.check_id="{match[1]}" AND resource.type="uptime_url"',
                    "aggregations": [
                        {
                            "alignmentPeriod": "120s",
                            "perSeriesAligner": "ALIGN_NEXT_OLDER",
                            "crossSeriesReducer": "REDUCE_COUNT_FALSE",
                            "groupByFields": ["resource.label.*"],
                        }
                    ],
                    "comparison": "COMPARISON_GT",
                    "duration": "60s",
                    "thresholdValue": 1,
                    "trigger": {"count": 1},
                },
            }
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    uptime = commands.add_parser("uptime")
    policy = commands.add_parser("policy")
    for command in (uptime, policy):
        command.add_argument(
            "--drill", action="store_true", help=f"Use {DRILL_HOST} only."
        )
    policy.add_argument("--check-readback", type=Path, required=True)
    policy.add_argument("--channel-readback", type=Path, required=True, action="append")
    args = parser.parse_args()
    if args.action == "uptime":
        request = uptime_request(drill=args.drill)
    else:
        request = policy_request(
            json.loads(args.check_readback.read_bytes()),
            [json.loads(path.read_bytes()) for path in args.channel_readback],
            drill=args.drill,
        )
    print(json.dumps(request, indent=2))


if __name__ == "__main__":
    main()
