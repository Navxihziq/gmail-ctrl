"""Archive and mark-as-read emails via Gmail API."""

from tqdm import tqdm

from .summarize import ProcessedEmail

# Gmail batch modify supports up to 1000 message IDs at a time
_BATCH_SIZE = 1000


def archive_emails(service, emails: list[ProcessedEmail]) -> int:
    """Remove INBOX label and mark as read for all emails marked should_archive. Returns count."""
    to_archive = [e for e in emails if e.should_archive]
    if not to_archive:
        tqdm.write("  Nothing to archive.")
        return 0

    ids = [e.id for e in to_archive]

    with tqdm(total=len(ids), desc="  Archiving", unit="email", colour="green",
              dynamic_ncols=True, leave=True) as bar:
        for i in range(0, len(ids), _BATCH_SIZE):
            chunk = ids[i : i + _BATCH_SIZE]
            service.users().messages().batchModify(
                userId="me",
                body={
                    "ids": chunk,
                    "removeLabelIds": ["INBOX", "UNREAD"],
                },
            ).execute()
            bar.update(len(chunk))

    return len(ids)
