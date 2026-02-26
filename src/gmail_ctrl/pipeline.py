"""
Producer-consumer pipeline: fetch emails and summarize them concurrently.

Design:
- Phase 1: Fetch all emails (progress bar), filter out already-processed IDs via SQLite
- Phase 2: Fire one LLM call to generate personalized roast lines from inbox stats
- Phase 3: Submit new emails in batches to ThreadPoolExecutor (3 LLM workers);
           collector thread drains completed futures and updates the summarize bar
- Phase 4: Persist results to SQLite
"""

import os
import random
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date

from tqdm import tqdm

from .db import already_processed, save_results
from .fetch import Email, iter_unread_emails
from .roast import generate_roasts
from .summarize import ProcessedEmail, _WAITING_MESSAGES, get_client, process_batch


def run_pipeline(service, batch_size: int = 20, max_results: int = 2000, account_email: str = "0") -> list[ProcessedEmail]:
    client = get_client()
    deployment = os.environ["AZURE_OPENAI_DEPLOYMENT"]
    today = date.today().isoformat()

    # ── Phase 1: Fetch all emails, skip already-processed ─────────────────────
    all_emails: list[Email] = []

    fetch_bar = tqdm(total=0, desc="  Fetching    ", unit="email", colour="yellow",
                     position=0, leave=True, dynamic_ncols=True)

    for email, total in iter_unread_emails(service, max_results=max_results, account_email=account_email):
        if fetch_bar.total == 0 and total:
            fetch_bar.total = total
            fetch_bar.refresh()
        all_emails.append(email)
        fetch_bar.update(1)

    fetch_bar.close()

    if not all_emails:
        return []

    # Filter out already-processed emails
    seen = already_processed([e.id for e in all_emails])
    new_emails = [e for e in all_emails if e.id not in seen]

    skipped = len(all_emails) - len(new_emails)
    if skipped:
        tqdm.write(f"  Skipping {skipped} already-processed emails (cached in DB).")
    if not new_emails:
        tqdm.write("  All emails already processed. Nothing new to summarize.")
        return []

    tqdm.write(f"  {len(new_emails)} new emails to process.")

    # ── Phase 2: Generate personalized roasts ─────────────────────────────────
    roast_messages = generate_roasts(all_emails)
    _print_roast_block(roast_messages)

    # ── Phase 3: Summarize in parallel ────────────────────────────────────────
    results: list[ProcessedEmail] = []
    results_lock = threading.Lock()
    futures: list[tuple[Future, int]] = []
    futures_lock = threading.Lock()
    summarizing_done = threading.Event()

    summarize_bar = tqdm(total=len(new_emails), desc="  Summarizing ", unit="email", colour="cyan",
                         position=0, leave=True, dynamic_ncols=True)

    def collector() -> None:
        while not summarizing_done.is_set() or _has_pending(futures, futures_lock):
            with futures_lock:
                still_pending = []
                for future, count in futures:
                    if future.done():
                        _collect(future, count, results, results_lock, summarize_bar)
                    else:
                        still_pending.append((future, count))
                futures[:] = still_pending
            threading.Event().wait(0.2)

        with futures_lock:
            for future, count in futures:
                _collect(future, count, results, results_lock, summarize_bar)
            futures.clear()

        summarize_bar.close()

    collector_thread = threading.Thread(target=collector, name="collector", daemon=True)
    collector_thread.start()

    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="llm") as llm_pool:
        for i in range(0, len(new_emails), batch_size):
            batch = new_emails[i : i + batch_size]
            batch_num = i // batch_size + 1
            summarize_bar.set_postfix_str(random.choice(_BAR_QUIPS))
            future = llm_pool.submit(process_batch, batch, client, deployment, today, batch_num)
            with futures_lock:
                futures.append((future, len(batch)))

    summarizing_done.set()
    collector_thread.join()

    # ── Phase 4: Persist to SQLite ────────────────────────────────────────────
    save_results(results)
    tqdm.write(f"  Saved {len(results)} results to DB.")

    return results


_BAR_QUIPS = [
    "bribing the AI...",
    "judging your newsletters...",
    "detecting passive aggression...",
    "counting unread receipts...",
    "mourning your inbox...",
    "asking why you signed up for that...",
]


def _print_roast_block(roasts: list[str]) -> None:
    """Print roasts as a clean bordered block, Claude Code style."""
    import shutil
    width = min(shutil.get_terminal_size().columns - 2, 80)
    border = "─" * (width - 2)

    tqdm.write(f"\n╭{border}╮")
    tqdm.write(f"│{'  YOUR INBOX, PSYCHOANALYSED':^{width - 2}}│")
    tqdm.write(f"├{border}┤")
    for roast in roasts:
        # Word-wrap each roast to fit inside the box
        words = roast.split()
        line = ""
        for word in words:
            if len(line) + len(word) + 1 <= width - 5:
                line = (line + " " + word).lstrip()
            else:
                tqdm.write(f"│  {line:<{width - 4}}│")
                line = word
        if line:
            tqdm.write(f"│  {line:<{width - 4}}│")
    tqdm.write(f"╰{border}╯\n")


def _has_pending(futures: list, lock: threading.Lock) -> bool:
    with lock:
        return bool(futures)


def _collect(future: Future, count: int, results: list, lock: threading.Lock, bar: tqdm) -> None:
    try:
        batch_results = future.result()
        with lock:
            results.extend(batch_results)
    except Exception as e:
        tqdm.write(f"  Warning: a batch failed: {e}")
    finally:
        bar.update(count)
