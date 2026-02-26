"""CLI entry point."""

import argparse
import os

from dotenv import load_dotenv
from tqdm import tqdm

from .archive import archive_emails
from .auth import get_gmail_service
from .db import count_processed, init_db, load_all_processed, migrate_account_email
from .digest import generate_digest
from .output import render_markdown
from .output_html import render_html
from .pipeline import run_pipeline


def run() -> None:
    load_dotenv()
    _check_env()

    parser = argparse.ArgumentParser(description="Categorize and summarize your unread Gmail inbox.")
    parser.add_argument("--limit", type=int, default=2000,
                        help="Max number of unread emails to process (default: 2000)")
    parser.add_argument("--report-only", action="store_true",
                        help="Skip fetch/summarize, regenerate todos.md and todos.html from DB")
    args = parser.parse_args()

    init_db()
    total_in_db = count_processed()

    tqdm.write(f"=== Gmail Ctrl === (limit: {args.limit} · {total_in_db} emails in DB)\n")

    tqdm.write("[1/4] Authenticating with Gmail...")
    service = get_gmail_service()
    account_email = service.users().getProfile(userId="me").execute().get("emailAddress", "0")
    tqdm.write(f"      Authenticated as {account_email}\n")
    migrate_account_email(account_email)

    if args.report_only:
        tqdm.write("--report-only: regenerating output from DB...\n")
        all_emails = load_all_processed()
        tqdm.write(f"  Loaded {len(all_emails)} emails from DB.")
        digest = generate_digest(all_emails)
        render_markdown(all_emails, digest=digest)
        render_html(all_emails, digest=digest)
        return

    tqdm.write("[2/4] Fetching and summarizing (pipeline)...")
    processed = run_pipeline(service, max_results=args.limit, account_email=account_email)
    tqdm.write(f"\n      Done — {len(processed)} new emails processed.\n")

    if not processed:
        tqdm.write("Nothing new to do.")
        return

    tqdm.write("[3/4] Archiving stale emails...")
    archived_count = archive_emails(service, processed)
    tqdm.write(f"      Archived {archived_count} emails.\n")

    tqdm.write("[4/4] Generating digest and writing report...")
    digest = generate_digest(processed)
    render_markdown(processed, digest=digest)
    render_html(processed, digest=digest)


def _check_env() -> None:
    required = ["AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"]
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        raise SystemExit(
            f"Missing required environment variables: {', '.join(missing)}\n"
            "Copy .env.example to .env and fill in your values."
        )
