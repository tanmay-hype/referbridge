from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.modules.integrations.providers import (
    MAX_PROFILE_RESPONSE_BYTES,
    ProfileProvider,
    ProfileProviderUnavailable,
    ProfileUsernameInvalid,
    PublicProfileFetcher,
)


def test_github_fetch_uses_fixed_api_and_extracts_public_counts() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={"public_repos": 12, "followers": 4},
        )

    fetcher = PublicProfileFetcher(transport=httpx.MockTransport(handler))
    result = asyncio.run(fetcher.fetch(ProfileProvider.GITHUB, "candidate"))

    assert str(requests[0].url) == "https://api.github.com/users/candidate"
    assert requests[0].headers["accept"] == "application/vnd.github+json"
    assert result.profile_url == "https://github.com/candidate"
    assert result.public_repositories == 12
    assert result.followers == 4


def test_leetcode_fetch_uses_graphql_variables_and_extracts_summary() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "data": {
                    "matchedUser": {
                        "profile": {"ranking": 23},
                        "submitStats": {
                            "acSubmissionNum": [
                                {"difficulty": "All", "count": 87},
                            ]
                        },
                    }
                }
            },
        )

    fetcher = PublicProfileFetcher(transport=httpx.MockTransport(handler))
    result = asyncio.run(fetcher.fetch(ProfileProvider.LEETCODE, "candidate-name"))

    assert str(requests[0].url) == "https://leetcode.com/graphql"
    assert requests[0].method == "POST"
    assert json.loads(requests[0].content)["variables"] == {
        "username": "candidate-name"
    }
    assert result.profile_url == "https://leetcode.com/u/candidate-name/"
    assert result.ranking == 23
    assert result.solved_count == 87


def test_hackerearth_fetch_only_records_public_profile_url() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text="<html>public profile</html>")

    fetcher = PublicProfileFetcher(transport=httpx.MockTransport(handler))
    result = asyncio.run(fetcher.fetch(ProfileProvider.HACKEREARTH, "candidate"))

    assert str(requests[0].url) == ("https://www.hackerearth.com/@candidate/")
    assert result.profile_url == "https://www.hackerearth.com/@candidate/"
    assert result.public_repositories is None
    assert result.followers is None
    assert result.ranking is None
    assert result.solved_count is None


def test_provider_redirects_are_not_followed() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            302,
            headers={"Location": "http://127.0.0.1/private"},
        )

    fetcher = PublicProfileFetcher(transport=httpx.MockTransport(handler))
    with pytest.raises(ProfileProviderUnavailable):
        asyncio.run(fetcher.fetch(ProfileProvider.HACKERRANK, "candidate"))

    assert len(requests) == 1
    assert str(requests[0].url) == ("https://www.hackerrank.com/profile/candidate")


def test_profile_fetch_rejects_oversized_provider_response() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"x" * (MAX_PROFILE_RESPONSE_BYTES + 1),
        )

    fetcher = PublicProfileFetcher(transport=httpx.MockTransport(handler))
    with pytest.raises(ProfileProviderUnavailable):
        asyncio.run(fetcher.fetch(ProfileProvider.HACKEREARTH, "candidate"))


def test_provider_specific_username_validation_prevents_path_injection() -> None:
    fetcher = PublicProfileFetcher(
        transport=httpx.MockTransport(
            lambda _: pytest.fail("invalid usernames must not reach the network")
        )
    )

    with pytest.raises(ProfileUsernameInvalid):
        asyncio.run(fetcher.fetch(ProfileProvider.GITHUB, "../candidate"))
