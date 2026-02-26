"""Generate a human-readable executive digest of the processed inbox."""

import os

from tqdm import tqdm

from .summarize import CATEGORIES, ProcessedEmail, get_client

_DIGEST_SYSTEM_PROMPT = """\
You are a sharp, dry executive assistant giving a morning inbox briefing.
Write 3-5 sentences summarising the inbox. Be specific — name senders, subjects, deadlines.
Lead with the most urgent thing. End with a one-liner observation about the inbox overall.
Keep it under 120 words. Plain prose, no bullet points, no markdown."""

_DIGEST_USER_TEMPLATE = """\
Here is a summary of {total} processed emails:

{category_breakdown}

Top priority items:
{top_items}

Write the inbox digest."""


def generate_digest(emails: list[ProcessedEmail]) -> str:
    """Generate a short prose digest of the processed inbox."""
    if not emails:
        return ""

    # Category breakdown
    from collections import Counter
    cat_counts = Counter(e.category for e in emails if not e.should_archive)
    archived = sum(1 for e in emails if e.should_archive)
    breakdown_lines = [f"  {cat}: {count}" for cat, count in cat_counts.most_common()]
    if archived:
        breakdown_lines.append(f"  Archived (skipped): {archived}")
    category_breakdown = "\n".join(breakdown_lines)

    # Top 10 highest-priority non-archived items
    actionable = sorted(
        [e for e in emails if not e.should_archive and e.priority >= 3],
        key=lambda e: e.priority,
        reverse=True,
    )[:10]

    top_items = "\n".join(
        f"  [P{e.priority}] {e.category} — {e.action or e.summary} (from {e.sender})"
        for e in actionable
    ) or "  (none)"

    client = get_client()
    deployment = os.environ["AZURE_OPENAI_DEPLOYMENT"]

    try:
        tqdm.write("  Generating inbox digest...")
        response = client.responses.create(
            model=deployment,
            instructions=_DIGEST_SYSTEM_PROMPT,
            input=_DIGEST_USER_TEMPLATE.format(
                total=len(emails),
                category_breakdown=category_breakdown,
                top_items=top_items,
            ),
            temperature=0.3,
        )
        return response.output_text.strip()

    except Exception as e:
        tqdm.write(f"  Digest generation failed ({e}), skipping.")
        return ""
