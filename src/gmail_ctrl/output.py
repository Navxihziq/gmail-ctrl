"""Render processed emails into a todos.md file."""

from collections import defaultdict
from datetime import date

from tqdm import tqdm

from .summarize import CATEGORIES, ProcessedEmail

TODO_CATEGORIES = {"Action Required", "Reply Needed"}
PRIORITY_LABEL = {
    5: "🚨 **[DROP EVERYTHING]**",
    4: "🔥 **[This Week Or Else]**",
    3: "📬 **[Probably Should]**",
    2: "👻 **[It Knows You Saw It]**",
    1: "🗑️ **[Cornell Chronicle (Again)]**",
}


def render_markdown(emails: list[ProcessedEmail], output_file: str = "todos.md", digest: str = "") -> None:
    """Group emails by category, sort by priority, prepend digest, write todos.md."""
    kept = [e for e in emails if not e.should_archive]
    archived = [e for e in emails if e.should_archive]

    by_category: dict[str, list[ProcessedEmail]] = defaultdict(list)
    for e in kept:
        cat = e.category if e.category in CATEGORIES else "Other"
        by_category[cat].append(e)

    # Sort each category by priority descending
    for cat in by_category:
        by_category[cat].sort(key=lambda e: e.priority, reverse=True)

    lines = [f"# Gmail Inbox Summary — {date.today()}\n"]
    lines.append(f"**{len(emails)} emails processed · {len(kept)} kept · {len(archived)} archived.**\n")

    # Digest at the top
    if digest:
        lines.append("\n## TL;DR\n")
        lines.append(f"> {digest}\n")

    for category in CATEGORIES:
        items = by_category.get(category, [])
        if not items:
            continue

        lines.append(f"\n## {category} ({len(items)})\n")

        for e in items:
            citation = f"[↗]({e.gmail_url})"
            priority_tag = PRIORITY_LABEL.get(e.priority, "")
            if category in TODO_CATEGORIES:
                action = e.action or e.summary
                lines.append(f"- [ ] {priority_tag} **{action}** — {e.summary} · {e.sender} {citation}")
            else:
                lines.append(f"- {priority_tag} {e.summary} · {e.sender} {citation}")

    if archived:
        lines.append(f"\n## Archived ({len(archived)})\n")
        lines.append("_These emails were automatically archived as no longer relevant._\n")
        for e in archived:
            reason = f" _{e.archive_reason}_" if e.archive_reason else ""
            lines.append(f"- {e.summary}{reason} · {e.sender} [↗]({e.gmail_url})")

    content = "\n".join(lines) + "\n"

    with open(output_file, "w") as f:
        f.write(content)

    tqdm.write(f"\nWrote {output_file}")
    _print_summary(by_category, archived)


def _print_summary(by_category: dict[str, list[ProcessedEmail]], archived: list[ProcessedEmail]) -> None:
    tqdm.write("\n--- Summary ---")
    for cat in CATEGORIES:
        items = by_category.get(cat, [])
        if items:
            tqdm.write(f"  {cat}: {len(items)}")
    if archived:
        tqdm.write(f"  Archived: {len(archived)}")
