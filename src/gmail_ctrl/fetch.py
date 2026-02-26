"""Fetch unread emails from Gmail using batch HTTP requests."""

import random
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from googleapiclient.errors import HttpError
from tqdm import tqdm


@dataclass
class Email:
    id: str
    subject: str
    sender: str
    date: str
    snippet: str
    gmail_url: str


# Max requests per Gmail batch HTTP call (Gmail limit is 100, we use 50 to be safe)
_FETCH_BATCH_SIZE = 50
# Seconds between batch calls — keeps us well under Gmail's quota
_BATCH_DELAY = 1.0


def iter_unread_emails(service, max_results: int = 2000, account_email: str = "0") -> Iterator[tuple[Email, int]]:
    """
    Yield (Email, total) as emails are fetched.
    Uses Gmail batch HTTP API with throttling and exponential backoff on 429s.
    """
    messages: list[dict] = []
    page_token = None

    # Phase 1: collect all message IDs
    while len(messages) < max_results:
        batch_size = min(500, max_results - len(messages))
        kwargs: dict[str, Any] = {
            "userId": "me",
            "q": "is:unread",
            "maxResults": batch_size,
        }
        if page_token:
            kwargs["pageToken"] = page_token

        result = _with_backoff(lambda: service.users().messages().list(**kwargs).execute())
        messages.extend(result.get("messages", []))

        page_token = result.get("nextPageToken")
        if not page_token:
            break

    total = len(messages)

    # Phase 2: fetch details in batches with throttling
    for chunk_start in range(0, total, _FETCH_BATCH_SIZE):
        chunk = messages[chunk_start : chunk_start + _FETCH_BATCH_SIZE]
        fetched = _fetch_batch(service, chunk, account_email=account_email)

        for email in fetched:
            yield email, total

        if chunk_start + _FETCH_BATCH_SIZE < total:
            time.sleep(_BATCH_DELAY)


def _fetch_batch(service, chunk: list[dict], max_retries: int = 5, account_email: str = "0") -> list[Email]:
    """Execute one batch HTTP request with exponential backoff on rate limit errors."""
    delay = 2.0

    for attempt in range(max_retries):
        fetched: list[Email] = []
        errors: list[tuple[str, Exception]] = []

        batch_request = service.new_batch_http_request()

        for msg in chunk:
            mid = msg["id"]

            def make_callback(message_id: str):
                def callback(request_id, response, exception):
                    if exception:
                        errors.append((message_id, exception))
                        return
                    headers = {h["name"]: h["value"] for h in response["payload"]["headers"]}
                    snippet = re.sub(r"\s+", " ", response.get("snippet", "")).strip()
                    fetched.append(Email(
                        id=message_id,
                        subject=headers.get("Subject", "(no subject)"),
                        sender=headers.get("From", "unknown"),
                        date=headers.get("Date", ""),
                        snippet=snippet[:500],
                        gmail_url=f"https://mail.google.com/mail/u/{account_email}/#all/{message_id}",
                    ))
                return callback

            batch_request.add(
                service.users().messages().get(
                    userId="me",
                    id=mid,
                    format="metadata",
                    metadataHeaders=["Subject", "From", "Date"],
                ),
                callback=make_callback(mid),
            )

        try:
            batch_request.execute()
        except HttpError as e:
            if e.resp.status in (429, 500, 503) and attempt < max_retries - 1:
                jitter = random.uniform(0, delay * 0.25)
                tqdm.write(f"  Rate limit on batch, waiting {delay:.0f}s... (attempt {attempt + 1})")
                time.sleep(delay + jitter)
                delay *= 2
                continue
            else:
                tqdm.write(f"  Batch failed permanently: {e}")
                return []

        # Check per-item rate limit errors and retry the whole batch if needed
        rate_limited = [mid for mid, ex in errors
                        if isinstance(ex, HttpError) and ex.resp.status in (429, 500, 503)]
        non_retryable = [(mid, ex) for mid, ex in errors
                         if not (isinstance(ex, HttpError) and ex.resp.status in (429, 500, 503))]

        for mid, ex in non_retryable:
            tqdm.write(f"  Warning: could not fetch {mid}: {ex}")

        if rate_limited and attempt < max_retries - 1:
            jitter = random.uniform(0, delay * 0.25)
            tqdm.write(f"  Rate limited on {len(rate_limited)} emails, waiting {delay:.0f}s... (attempt {attempt + 1})")
            time.sleep(delay + jitter)
            delay *= 2
            # Retry only the failed ones
            chunk = [{"id": mid} for mid in rate_limited]
            fetched.extend(_fetch_batch(service, chunk, max_retries - attempt - 1))
            return fetched

        return fetched

    return []


def _with_backoff(fn, max_retries: int = 5):
    """Execute fn() with exponential backoff on HttpError 429/5xx."""
    delay = 1.0
    for attempt in range(max_retries):
        try:
            return fn()
        except HttpError as e:
            if e.resp.status in (429, 500, 503) and attempt < max_retries - 1:
                jitter = random.uniform(0, delay * 0.25)
                time.sleep(delay + jitter)
                delay *= 2
            else:
                raise
