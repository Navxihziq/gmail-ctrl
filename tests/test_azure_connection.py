"""
Tests for Azure OpenAI connectivity.

These are integration tests that hit the real API — requires a .env file with valid credentials.
Run with: python -m pytest tests/test_azure_connection.py -v
"""

import os

import pytest
from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()


@pytest.fixture(scope="module")
def client() -> AzureOpenAI:
    endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    api_key = os.environ.get("AZURE_OPENAI_API_KEY")
    api_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-01")

    if not endpoint or not api_key:
        pytest.skip("AZURE_OPENAI_ENDPOINT or AZURE_OPENAI_API_KEY not set in .env")

    return AzureOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version=api_version,
    )


@pytest.fixture(scope="module")
def deployment() -> str:
    name = os.environ.get("AZURE_OPENAI_DEPLOYMENT")
    if not name:
        pytest.skip("AZURE_OPENAI_DEPLOYMENT not set in .env")
    return name


def test_basic_response(client: AzureOpenAI, deployment: str) -> None:
    """Model responds to a simple prompt."""
    response = client.responses.create(
        model=deployment,
        input="Say exactly: hello",
        temperature=0,
    )
    assert response.output_text.strip().lower() == "hello"


def test_json_output(client: AzureOpenAI, deployment: str) -> None:
    """Model returns parseable JSON when asked."""
    import json

    response = client.responses.create(
        model=deployment,
        instructions='You return only valid JSON. No markdown, no explanation.',
        input='Return a JSON object with key "status" and value "ok".',
        temperature=0,
    )
    raw = response.output_text.strip()
    # Strip code fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    data = json.loads(raw)
    assert data.get("status") == "ok"


def test_email_categorization(client: AzureOpenAI, deployment: str) -> None:
    """Model correctly categorizes a sample email batch."""
    import json

    from gmail_ctrl.summarize import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE

    today = "2026-02-25"
    email_list = """\
ID: abc123
From: meetup@example.com
Subject: Reminder: Python Meetup - April 5, 2025
Date: Mon, 1 Apr 2025 09:00:00 +0000
Snippet: Don't forget to join us for the Python meetup next week at 6pm.

ID: def456
From: boss@company.com
Subject: Q1 report due Friday
Date: Mon, 23 Feb 2026 08:00:00 +0000
Snippet: Please have the Q1 report on my desk by Friday EOD."""

    response = client.responses.create(
        model=deployment,
        instructions=SYSTEM_PROMPT.format(today=today),
        input=USER_PROMPT_TEMPLATE.format(count=2, email_list=email_list),
        temperature=0,
    )

    raw = response.output_text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    results = json.loads(raw)
    if isinstance(results, dict):
        results = next(v for v in results.values() if isinstance(v, list))

    by_id = {r["id"]: r for r in results}

    # Past meetup should be archived
    assert "abc123" in by_id
    assert by_id["abc123"]["should_archive"] is True

    # Upcoming deadline should NOT be archived and require action
    assert "def456" in by_id
    assert by_id["def456"]["should_archive"] is False
    assert by_id["def456"]["category"] in ("Action Required", "Reply Needed")
