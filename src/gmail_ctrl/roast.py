"""Generate personalized roast lines based on inbox stats."""

import json
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

from .fetch import Email
from .summarize import _WAITING_MESSAGES, get_client

_ROAST_LOG = "roast_log.md"

# Step 1: infer a persona from the inbox data
_PERSONA_SYSTEM_PROMPT = """\
You are a cynical but perceptive inbox analyst.
Given someone's unread email stats, deduce a short, brutally honest persona profile of this person.
Cover: what they do, what they avoid, what they clearly signed up for and regret, and one damning character flaw their inbox reveals.
Be specific, funny, and a little mean. Max 80 words. Plain prose."""

_PERSONA_USER_TEMPLATE = """\
Total unread emails: {total}

Top senders (name, count):
{senders}

Most ignored subjects (sample):
{subjects}

Write the inbox persona profile."""

# Step 2: use the persona to write roast lines
_ROAST_SYSTEM_PROMPT = """\
You are a roast comedian writing jokes for someone who just had their inbox psychoanalysed.
Given their inbox persona and stats, write exactly 14 punchy one-liner roasts.
Rules:
- Under 90 characters each
- Reference real sender names and counts
- Some lines should feel like they're FROM the senders (e.g. "Cornell Chronicle misses you. You do not miss it.")
- Vary the tone: some dry, some savage, one weirdly wholesome
- The last line should be the most devastating
- IMPORTANT: Use only plain ASCII. Do NOT use apostrophes or single quotes inside strings.
  Write "do not" instead of "don't", "you are" instead of "you're", etc.
Return a valid JSON array of 14 strings. No markdown, no extra text, just the JSON array."""

_ROAST_USER_TEMPLATE = """\
Inbox persona:
{persona}

Total unread: {total}
Top senders:
{senders}

Write 14 roast lines."""


def _extract_sender_name(sender: str) -> str:
    match = re.match(r'^"?([^"<]+)"?\s*<', sender)
    if match:
        return match.group(1).strip()
    match = re.match(r"[\w.+-]+@([\w.-]+)", sender)
    if match:
        return match.group(1)
    return sender.strip()


def generate_roasts(emails: list[Email]) -> list[str]:
    """Two-step: infer persona → generate roasts. Appends to roast_log.md."""
    if not emails:
        return _WAITING_MESSAGES

    counter: Counter = Counter()
    subjects: list[str] = []
    for e in emails:
        name = _extract_sender_name(e.sender)
        counter[name] += 1
        if e.subject and e.subject != "(no subject)":
            subjects.append(e.subject)

    top_senders = counter.most_common(15)
    senders_str = "\n".join(f"  {name}: {count}" for name, count in top_senders)
    subjects_sample = "\n".join(f"  - {s}" for s in subjects[:20])

    client = get_client()
    deployment = os.environ["AZURE_OPENAI_DEPLOYMENT"]

    try:
        # Step 1: persona
        tqdm.write("  Psychoanalysing your inbox...")
        persona_resp = client.responses.create(
            model=deployment,
            instructions=_PERSONA_SYSTEM_PROMPT,
            input=_PERSONA_USER_TEMPLATE.format(
                total=len(emails),
                senders=senders_str,
                subjects=subjects_sample,
            ),
            temperature=0.9,
        )
        persona = persona_resp.output_text.strip()
        tqdm.write(f"  Persona: {persona[:120]}{'...' if len(persona) > 120 else ''}")

        # Step 2: roasts through the persona lens
        tqdm.write("  Generating roasts...")
        roast_resp = client.responses.create(
            model=deployment,
            instructions=_ROAST_SYSTEM_PROMPT,
            input=_ROAST_USER_TEMPLATE.format(
                persona=persona,
                total=len(emails),
                senders=senders_str,
            ),
            temperature=1.0,
        )

        raw = roast_resp.output_text.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        try:
            roasts = json.loads(raw)
        except json.JSONDecodeError:
            # Fallback: extract quoted strings if JSON is malformed
            extracted = re.findall(r'"([^"]{10,150})"', raw)
            roasts = extracted if len(extracted) >= 5 else None

        if isinstance(roasts, list) and roasts:
            roasts = [str(r) for r in roasts]
            _append_to_log(roasts, persona, len(emails), top_senders)
            return roasts

    except Exception as e:
        tqdm.write(f"  Roast generation failed ({e}), using fallback messages.")

    return _WAITING_MESSAGES


def _append_to_log(
    roasts: list[str],
    persona: str,
    total: int,
    top_senders: list[tuple[str, int]],
) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    log_path = Path(_ROAST_LOG)

    if not log_path.exists():
        log_path.write_text("# Inbox Roast Log\n\n_A running record of your inbox shame._\n\n")

    senders_summary = ", ".join(f"{name} ({count})" for name, count in top_senders[:5])

    entry_lines = [
        f"## {timestamp} — {total} unread emails\n",
        f"**Top senders:** {senders_summary}\n",
        f"\n### Persona\n",
        f"> {persona}\n",
        f"\n### Roasts\n",
    ]
    for roast in roasts:
        entry_lines.append(f"- {roast}")
    entry_lines.append("\n---\n")

    with log_path.open("a") as f:
        f.write("\n" + "\n".join(entry_lines))

    tqdm.write(f"  Roasts saved to {_ROAST_LOG}")
