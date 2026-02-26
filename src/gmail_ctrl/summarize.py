"""Batch emails and categorize/summarize using Azure OpenAI."""

import json
import os
import random
from dataclasses import dataclass, field
from datetime import date

from openai import AzureOpenAI
from tqdm import tqdm

from .fetch import Email

# Fallback messages used if roast generation fails
_WAITING_MESSAGES = [
    "Bribing the AI with virtual coffee...",
    "Teaching the model what 'unsubscribe' means...",
    "Counting how many times someone said 'per my last email'...",
    "Judging your newsletters so you don't have to...",
    "Detecting passive aggression in subject lines...",
    "Mourning the emails you'll never read...",
    "Figuring out which receipts you'll never expense...",
    "Wondering how you ended up on that mailing list...",
]

CATEGORIES = ["Action Required", "Reply Needed", "FYI", "Receipt / Invoice", "Newsletter / Promo", "Other"]

SYSTEM_PROMPT = """\
You are an email assistant. Today's date is {today}. Given a batch of emails, categorize, summarize, and prioritize each one.

For each email return a JSON object with:
- "id": the email id (exactly as given)
- "category": one of: "Action Required", "Reply Needed", "FYI", "Receipt / Invoice", "Newsletter / Promo", "Other"
- "summary": one short sentence (max 15 words) describing what the email is about
- "action": if category is "Action Required" or "Reply Needed", a short action item (max 10 words). Otherwise null.
- "priority": integer 1-5 scoring urgency/importance:
    5 = drop everything (hard deadline today/tomorrow, critical system alert, legal/financial urgency)
    4 = important this week (named deadline within 7 days, direct ask from someone important)
    3 = normal (general action needed, no stated deadline)
    2 = low (FYI, soft ask, no deadline)
    1 = noise (newsletter, promo, automated notification, past event)
- "should_archive": true if the email is no longer relevant and safe to archive. Archive if any of these apply:
    * It's about a past event (meetup, seminar, webinar, conference) that already happened
    * It's a promotional offer or sale that has expired
    * It's an automated notification (build passed, PR merged, deploy succeeded) older than 7 days
    * It's a newsletter with no action required
    * It's a receipt or invoice older than 30 days with no pending dispute
  Do NOT archive if: it requires a reply, has an upcoming deadline, is a recent receipt, or contains important reference info.
- "archive_reason": short phrase explaining why (e.g. "past event", "expired promo"). null if should_archive is false.

Return a JSON array of these objects. No other text."""

USER_PROMPT_TEMPLATE = """\
Here are {count} emails to process:

{email_list}

Return a JSON array."""


@dataclass
class ProcessedEmail:
    id: str
    subject: str
    sender: str
    date: str
    gmail_url: str
    category: str
    summary: str
    action: str | None
    priority: int = 2
    should_archive: bool = False
    archive_reason: str | None = None


def get_client() -> AzureOpenAI:
    return AzureOpenAI(
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        api_version=os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-01"),
    )


def process_batch(batch: list[Email], client: AzureOpenAI, deployment: str, today: str, batch_num: int) -> list[ProcessedEmail]:
    """Send a single batch to Azure OpenAI and return processed results."""
    email_list = "\n\n".join(
        f"ID: {e.id}\nFrom: {e.sender}\nSubject: {e.subject}\nDate: {e.date}\nSnippet: {e.snippet}"
        for e in batch
    )

    try:
        response = client.responses.create(
            model=deployment,
            instructions=SYSTEM_PROMPT.format(today=today),
            input=USER_PROMPT_TEMPLATE.format(count=len(batch), email_list=email_list),
            temperature=0,
        )

        raw = response.output_text.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = next(v for v in parsed.values() if isinstance(v, list))

    except Exception as e:
        tqdm.write(f"  Warning: batch {batch_num} failed: {e}. Marking as unprocessed.")
        parsed = [
            {
                "id": e.id,
                "category": "Other",
                "summary": "Could not process",
                "action": None,
                "priority": 1,
                "should_archive": False,
                "archive_reason": None,
            }
            for e in batch
        ]

    email_lookup = {e.id: e for e in batch}
    results = []
    for item in parsed:
        eid = item.get("id")
        if eid not in email_lookup:
            continue
        e = email_lookup[eid]
        priority = int(item.get("priority", 2))
        priority = max(1, min(5, priority))  # clamp to 1-5
        results.append(
            ProcessedEmail(
                id=eid,
                subject=e.subject,
                sender=e.sender,
                date=e.date,
                gmail_url=e.gmail_url,
                category=item.get("category", "Other"),
                summary=item.get("summary", ""),
                action=item.get("action"),
                priority=priority,
                should_archive=bool(item.get("should_archive", False)),
                archive_reason=item.get("archive_reason"),
            )
        )
    return results
