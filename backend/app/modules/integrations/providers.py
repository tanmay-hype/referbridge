from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from urllib.parse import quote

import httpx


class ProfileProvider(str, Enum):
    GITHUB = "github"
    LEETCODE = "leetcode"
    HACKERRANK = "hackerrank"
    HACKEREARTH = "hackerearth"


PROVIDER_LABELS = {
    ProfileProvider.GITHUB: "GitHub",
    ProfileProvider.LEETCODE: "LeetCode",
    ProfileProvider.HACKERRANK: "HackerRank",
    ProfileProvider.HACKEREARTH: "HackerEarth",
}
MAX_PROFILE_RESPONSE_BYTES = 256 * 1024
PROFILE_TIMEOUT_SECONDS = 5.0
USERNAME_PATTERNS = {
    ProfileProvider.GITHUB: re.compile(
        r"^(?!.*--)[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$"
    ),
    ProfileProvider.LEETCODE: re.compile(r"^[A-Za-z0-9_-]{1,30}$"),
    ProfileProvider.HACKERRANK: re.compile(r"^[A-Za-z0-9_]{1,30}$"),
    ProfileProvider.HACKEREARTH: re.compile(r"^[A-Za-z0-9_-]{1,40}$"),
}
PROFILE_URL_TEMPLATES = {
    ProfileProvider.GITHUB: "https://github.com/{username}",
    ProfileProvider.LEETCODE: "https://leetcode.com/u/{username}/",
    ProfileProvider.HACKERRANK: "https://www.hackerrank.com/profile/{username}",
    ProfileProvider.HACKEREARTH: "https://www.hackerearth.com/@{username}/",
}
GITHUB_API_URL = "https://api.github.com/users/{username}"
LEETCODE_API_URL = "https://leetcode.com/graphql"
LEETCODE_QUERY = """
query publicProfileSummary($username: String!) {
  matchedUser(username: $username) {
    profile { ranking }
    submitStats { acSubmissionNum { difficulty count } }
  }
}
"""


class ProfileUsernameInvalid(ValueError):
    pass


class ProfileNotFound(Exception):
    pass


class ProfileProviderUnavailable(Exception):
    pass


class InvalidProfileProviderResponse(Exception):
    pass


@dataclass(frozen=True)
class ProfileSnapshot:
    provider: ProfileProvider
    username: str
    profile_url: str
    public_repositories: int | None = None
    followers: int | None = None
    ranking: int | None = None
    solved_count: int | None = None


class ProfileFetcher(Protocol):
    async def fetch(
        self, provider: ProfileProvider, username: str
    ) -> ProfileSnapshot: ...


def validate_username(provider: ProfileProvider, username: str) -> None:
    if USERNAME_PATTERNS[provider].fullmatch(username) is None:
        raise ProfileUsernameInvalid(
            f"Enter a valid {PROVIDER_LABELS[provider]} username."
        )


def profile_url(provider: ProfileProvider, username: str) -> str:
    return PROFILE_URL_TEMPLATES[provider].format(username=quote(username, safe=""))


def _integer(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _json_object(body: bytes) -> dict[str, object]:
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidProfileProviderResponse from exc
    if not isinstance(payload, dict):
        raise InvalidProfileProviderResponse
    return payload


class PublicProfileFetcher:
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def fetch(self, provider: ProfileProvider, username: str) -> ProfileSnapshot:
        validate_username(provider, username)
        url = profile_url(provider, username)
        try:
            async with httpx.AsyncClient(
                timeout=PROFILE_TIMEOUT_SECONDS,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers={
                    "Accept-Encoding": "identity",
                    "User-Agent": "ReferBridge/0.1",
                },
            ) as client:
                if provider is ProfileProvider.GITHUB:
                    body = await self._read_response(
                        client,
                        "GET",
                        GITHUB_API_URL.format(username=quote(username, safe="")),
                        accept="application/vnd.github+json",
                    )
                    return self._github_snapshot(username, url, body)
                if provider is ProfileProvider.LEETCODE:
                    body = await self._read_response(
                        client,
                        "POST",
                        LEETCODE_API_URL,
                        accept="application/json",
                        json_body={
                            "query": LEETCODE_QUERY,
                            "variables": {"username": username},
                        },
                    )
                    return self._leetcode_snapshot(username, url, body)
                await self._read_response(client, "GET", url, accept="text/html")
        except httpx.HTTPError as exc:
            raise ProfileProviderUnavailable from exc
        return ProfileSnapshot(provider=provider, username=username, profile_url=url)

    async def _read_response(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        accept: str,
        json_body: dict[str, object] | None = None,
    ) -> bytes:
        request = client.build_request(
            method,
            url,
            headers={"Accept": accept},
            json=json_body,
        )
        response = await client.send(request, stream=True)
        try:
            if response.status_code == 404:
                raise ProfileNotFound
            if response.status_code != 200:
                raise ProfileProviderUnavailable
            content_length = response.headers.get("content-length", "")
            if (
                content_length.isdigit()
                and int(content_length) > MAX_PROFILE_RESPONSE_BYTES
            ):
                raise ProfileProviderUnavailable
            if response.is_stream_consumed:
                consumed_body = response.content
                if len(consumed_body) > MAX_PROFILE_RESPONSE_BYTES:
                    raise ProfileProviderUnavailable
                return consumed_body
            chunks = bytearray()
            async for chunk in response.aiter_raw():
                if len(chunks) + len(chunk) > MAX_PROFILE_RESPONSE_BYTES:
                    raise ProfileProviderUnavailable
                chunks.extend(chunk)
            return bytes(chunks)
        finally:
            await response.aclose()

    def _github_snapshot(self, username: str, url: str, body: bytes) -> ProfileSnapshot:
        payload = _json_object(body)
        return ProfileSnapshot(
            provider=ProfileProvider.GITHUB,
            username=username,
            profile_url=url,
            public_repositories=_integer(payload.get("public_repos")),
            followers=_integer(payload.get("followers")),
        )

    def _leetcode_snapshot(
        self, username: str, url: str, body: bytes
    ) -> ProfileSnapshot:
        payload = _json_object(body)
        data = payload.get("data")
        if not isinstance(data, dict):
            raise InvalidProfileProviderResponse
        matched_user = data.get("matchedUser")
        if matched_user is None:
            raise ProfileNotFound
        if not isinstance(matched_user, dict):
            raise InvalidProfileProviderResponse
        profile = matched_user.get("profile")
        ranking = (
            _integer(profile.get("ranking")) if isinstance(profile, dict) else None
        )
        submit_stats = matched_user.get("submitStats")
        submissions = (
            submit_stats.get("acSubmissionNum")
            if isinstance(submit_stats, dict)
            else None
        )
        solved_count = None
        if isinstance(submissions, list):
            all_problems = next(
                (
                    item
                    for item in submissions
                    if isinstance(item, dict) and item.get("difficulty") == "All"
                ),
                None,
            )
            if isinstance(all_problems, dict):
                solved_count = _integer(all_problems.get("count"))
        return ProfileSnapshot(
            provider=ProfileProvider.LEETCODE,
            username=username,
            profile_url=url,
            ranking=ranking,
            solved_count=solved_count,
        )
