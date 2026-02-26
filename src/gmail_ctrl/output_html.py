"""Render processed emails into a self-contained todos.html file."""

import html
from collections import defaultdict
from datetime import date

from tqdm import tqdm

from .summarize import CATEGORIES, ProcessedEmail

TODO_CATEGORIES = {"Action Required", "Reply Needed"}

PRIORITY_META = {
    5: {"label": "DROP EVERYTHING", "color": "#ff3b30", "bg": "#fff1f0"},
    4: {"label": "This Week Or Else", "color": "#ff9500", "bg": "#fff8f0"},
    3: {"label": "Probably Should", "color": "#007aff", "bg": "#f0f6ff"},
    2: {"label": "It Knows You Saw It", "color": "#8e8e93", "bg": "#f5f5f7"},
    1: {"label": "Cornell Chronicle (Again)", "color": "#c7c7cc", "bg": "#fafafa"},
}

_CATEGORY_ICONS = {
    "Action Required": "⚡",
    "Reply Needed": "💬",
    "FYI": "📌",
    "Receipt / Invoice": "🧾",
    "Newsletter / Promo": "📰",
    "Other": "📂",
    "Archived": "🗃️",
}


def _e(s: str) -> str:
    """HTML-escape a string."""
    return html.escape(str(s), quote=True)


def render_html(emails: list[ProcessedEmail], output_file: str = "todos.html", digest: str = "") -> None:
    """Render a self-contained HTML dashboard."""
    kept = [e for e in emails if not e.should_archive]
    archived = [e for e in emails if e.should_archive]

    by_category: dict[str, list[ProcessedEmail]] = defaultdict(list)
    for e in kept:
        cat = e.category if e.category in CATEGORIES else "Other"
        by_category[cat].append(e)

    for cat in by_category:
        by_category[cat].sort(key=lambda e: e.priority, reverse=True)

    today = date.today().strftime("%B %d, %Y")
    total = len(emails)
    kept_count = len(kept)
    archived_count = len(archived)

    # ── Build category nav items ───────────────────────────────────────────────
    nav_items = ""
    for cat in CATEGORIES:
        items = by_category.get(cat, [])
        if not items:
            continue
        icon = _CATEGORY_ICONS.get(cat, "📁")
        nav_items += f"""
        <a href="#{_slug(cat)}" class="nav-item">
          <span class="nav-icon">{icon}</span>
          <span class="nav-label">{_e(cat)}</span>
          <span class="nav-count">{len(items)}</span>
        </a>"""
    if archived:
        nav_items += f"""
        <a href="#archived" class="nav-item nav-archived">
          <span class="nav-icon">🗃️</span>
          <span class="nav-label">Archived</span>
          <span class="nav-count">{archived_count}</span>
        </a>"""

    # ── Build category sections ────────────────────────────────────────────────
    sections = ""
    for cat in CATEGORIES:
        items = by_category.get(cat, [])
        if not items:
            continue
        icon = _CATEGORY_ICONS.get(cat, "📁")
        is_todo = cat in TODO_CATEGORIES
        cards = ""
        for e in items:
            meta = PRIORITY_META.get(e.priority, PRIORITY_META[2])
            badge = (
                f'<span class="badge" style="color:{meta["color"]};background:{meta["bg"]}">'
                f'P{e.priority} · {meta["label"]}</span>'
            )
            action_html = ""
            if is_todo and e.action:
                action_html = f'<div class="action-item">↳ {_e(e.action)}</div>'
            sender_short = _e(e.sender.split("<")[0].strip().strip('"') or e.sender)
            cards += f"""
            <div class="card" data-priority="{e.priority}" data-text="{_e((e.summary or '') + ' ' + (e.sender or '') + ' ' + (e.subject or ''))}">
              <div class="card-top">
                {f'<input type="checkbox" class="todo-check" title="Mark done">' if is_todo else ""}
                <div class="card-body">
                  {badge}
                  <div class="card-summary">{_e(e.summary or e.subject)}</div>
                  {action_html}
                </div>
                <a href="{_e(e.gmail_url)}" target="_blank" class="gmail-link" title="Open in Gmail">↗</a>
              </div>
              <div class="card-meta">{sender_short} · {_e(e.date)}</div>
            </div>"""

        sections += f"""
      <section id="{_slug(cat)}">
        <h2 class="section-header">
          <span class="section-icon">{icon}</span>
          {_e(cat)}
          <span class="section-count">{len(items)}</span>
        </h2>
        <div class="cards">{cards}
        </div>
      </section>"""

    # ── Archived section ───────────────────────────────────────────────────────
    archived_section = ""
    if archived:
        archive_cards = ""
        for e in archived:
            reason = f" · <em>{_e(e.archive_reason)}</em>" if e.archive_reason else ""
            sender_short = _e(e.sender.split("<")[0].strip().strip('"') or e.sender)
            archive_cards += f"""
            <div class="card card-archived" data-text="{_e((e.summary or '') + ' ' + (e.sender or ''))}">
              <div class="card-top">
                <div class="card-body">
                  <div class="card-summary">{_e(e.summary or e.subject)}{reason}</div>
                </div>
                <a href="{_e(e.gmail_url)}" target="_blank" class="gmail-link" title="Open in Gmail">↗</a>
              </div>
              <div class="card-meta">{sender_short} · {_e(e.date)}</div>
            </div>"""

        archived_section = f"""
      <section id="archived">
        <h2 class="section-header">
          <span class="section-icon">🗃️</span>
          Archived
          <span class="section-count">{archived_count}</span>
        </h2>
        <p class="archived-note">Automatically archived — no longer relevant.</p>
        <div class="cards">{archive_cards}
        </div>
      </section>"""

    # ── Digest block ───────────────────────────────────────────────────────────
    digest_block = ""
    if digest:
        digest_block = f"""
    <div class="digest">
      <div class="digest-label">TL;DR</div>
      <div class="digest-text">{_e(digest)}</div>
    </div>"""

    # ── Assemble full HTML ─────────────────────────────────────────────────────
    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Gmail Ctrl — {today}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

    :root {{
      --bg: #f2f2f7;
      --surface: #ffffff;
      --border: #e5e5ea;
      --text: #1c1c1e;
      --text-secondary: #6e6e73;
      --accent: #007aff;
      --sidebar-width: 220px;
      --header-height: 60px;
    }}

    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: flex;
      flex-direction: column;
      min-height: 100vh;
    }}

    /* ── Header ── */
    header {{
      position: sticky;
      top: 0;
      z-index: 100;
      height: var(--header-height);
      background: rgba(255,255,255,0.85);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      padding: 0 24px;
      gap: 16px;
    }}
    .header-title {{ font-size: 17px; font-weight: 600; flex: 1; }}
    .header-meta {{ font-size: 13px; color: var(--text-secondary); }}
    .search-box {{
      padding: 7px 14px;
      border: 1px solid var(--border);
      border-radius: 10px;
      font-size: 14px;
      width: 240px;
      background: var(--bg);
      outline: none;
      transition: border-color 0.15s;
    }}
    .search-box:focus {{ border-color: var(--accent); background: #fff; }}

    /* ── Layout ── */
    .layout {{ display: flex; flex: 1; }}

    /* ── Sidebar ── */
    nav {{
      width: var(--sidebar-width);
      padding: 20px 12px;
      position: sticky;
      top: var(--header-height);
      height: calc(100vh - var(--header-height));
      overflow-y: auto;
      flex-shrink: 0;
    }}
    .nav-section-label {{
      font-size: 11px;
      font-weight: 600;
      color: var(--text-secondary);
      text-transform: uppercase;
      letter-spacing: 0.06em;
      padding: 0 8px 6px;
    }}
    .nav-item {{
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      border-radius: 8px;
      text-decoration: none;
      color: var(--text);
      font-size: 14px;
      transition: background 0.1s;
      margin-bottom: 2px;
    }}
    .nav-item:hover {{ background: var(--border); }}
    .nav-icon {{ font-size: 15px; width: 20px; text-align: center; }}
    .nav-label {{ flex: 1; }}
    .nav-count {{
      font-size: 12px;
      font-weight: 600;
      color: var(--text-secondary);
      background: var(--bg);
      border-radius: 20px;
      padding: 1px 7px;
    }}
    .nav-archived {{ opacity: 0.6; }}

    /* ── Main content ── */
    main {{ flex: 1; padding: 24px 28px; max-width: 900px; }}

    .digest {{
      background: linear-gradient(135deg, #f0f6ff 0%, #f5f0ff 100%);
      border: 1px solid #d0e4ff;
      border-radius: 14px;
      padding: 18px 22px;
      margin-bottom: 28px;
      display: flex;
      gap: 14px;
      align-items: flex-start;
    }}
    .digest-label {{
      font-size: 11px;
      font-weight: 700;
      color: var(--accent);
      text-transform: uppercase;
      letter-spacing: 0.08em;
      padding-top: 2px;
      white-space: nowrap;
    }}
    .digest-text {{ font-size: 14px; line-height: 1.6; color: var(--text); }}

    section {{ margin-bottom: 32px; }}

    .section-header {{
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 16px;
      font-weight: 600;
      margin-bottom: 12px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--border);
    }}
    .section-icon {{ font-size: 18px; }}
    .section-count {{
      margin-left: auto;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-secondary);
    }}

    .cards {{ display: flex; flex-direction: column; gap: 8px; }}

    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
      transition: box-shadow 0.15s, opacity 0.2s;
    }}
    .card:hover {{ box-shadow: 0 2px 12px rgba(0,0,0,0.07); }}
    .card.done {{ opacity: 0.45; }}
    .card-archived {{ background: #fafafa; }}
    .card[style*="display: none"] {{ display: none !important; }}

    .card-top {{
      display: flex;
      align-items: flex-start;
      gap: 10px;
    }}
    .todo-check {{
      margin-top: 3px;
      width: 16px;
      height: 16px;
      cursor: pointer;
      accent-color: var(--accent);
      flex-shrink: 0;
    }}
    .card-body {{ flex: 1; min-width: 0; }}
    .badge {{
      display: inline-block;
      font-size: 11px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 20px;
      margin-bottom: 5px;
      letter-spacing: 0.02em;
    }}
    .card-summary {{
      font-size: 14px;
      line-height: 1.45;
      color: var(--text);
    }}
    .action-item {{
      font-size: 13px;
      color: var(--accent);
      margin-top: 4px;
      font-weight: 500;
    }}
    .gmail-link {{
      font-size: 16px;
      color: var(--text-secondary);
      text-decoration: none;
      padding: 2px 4px;
      border-radius: 6px;
      transition: color 0.1s, background 0.1s;
      flex-shrink: 0;
    }}
    .gmail-link:hover {{ color: var(--accent); background: #f0f6ff; }}
    .card-meta {{
      font-size: 12px;
      color: var(--text-secondary);
      margin-top: 7px;
    }}

    .archived-note {{
      font-size: 13px;
      color: var(--text-secondary);
      margin-bottom: 10px;
      font-style: italic;
    }}

    /* ── Priority filter bar ── */
    .filter-bar {{
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      margin-bottom: 20px;
    }}
    .filter-btn {{
      padding: 5px 12px;
      border-radius: 20px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.1s;
      color: var(--text);
    }}
    .filter-btn:hover, .filter-btn.active {{
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }}

    /* ── No results ── */
    .no-results {{
      text-align: center;
      padding: 40px;
      color: var(--text-secondary);
      font-size: 14px;
      display: none;
    }}
  </style>
</head>
<body>

<header>
  <div class="header-title">Gmail Ctrl</div>
  <div class="header-meta">{today} · {total} processed · {kept_count} kept · {archived_count} archived</div>
  <input type="text" class="search-box" placeholder="Search emails…" id="searchBox">
</header>

<div class="layout">
  <nav>
    <div class="nav-section-label">Categories</div>
    {nav_items}
  </nav>

  <main>
    {digest_block}

    <div class="filter-bar">
      <button class="filter-btn active" data-filter="all">All priorities</button>
      <button class="filter-btn" data-filter="5" style="color:#ff3b30">P5 · Critical</button>
      <button class="filter-btn" data-filter="4" style="color:#ff9500">P4 · This Week</button>
      <button class="filter-btn" data-filter="3" style="color:#007aff">P3 · Normal</button>
      <button class="filter-btn" data-filter="2">P2 · Low</button>
      <button class="filter-btn" data-filter="1">P1 · Noise</button>
    </div>

    <div class="no-results" id="noResults">No emails match your search.</div>

    {sections}
    {archived_section}
  </main>
</div>

<script>
  // ── Search ────────────────────────────────────────────────────────────────
  const searchBox = document.getElementById('searchBox');
  const noResults = document.getElementById('noResults');
  let activeFilter = 'all';

  function applyFilters() {{
    const query = searchBox.value.toLowerCase().trim();
    let visibleCount = 0;

    document.querySelectorAll('.card').forEach(card => {{
      const text = card.dataset.text.toLowerCase();
      const priority = card.dataset.priority;
      const matchesSearch = !query || text.includes(query);
      const matchesPriority = activeFilter === 'all' || priority === activeFilter;
      const visible = matchesSearch && matchesPriority;
      card.style.display = visible ? '' : 'none';
      if (visible) visibleCount++;
    }});

    // Hide empty sections
    document.querySelectorAll('section').forEach(section => {{
      const anyVisible = [...section.querySelectorAll('.card')]
        .some(c => c.style.display !== 'none');
      section.style.display = anyVisible ? '' : 'none';
    }});

    noResults.style.display = visibleCount === 0 ? 'block' : 'none';
  }}

  searchBox.addEventListener('input', applyFilters);

  // ── Priority filter ───────────────────────────────────────────────────────
  document.querySelectorAll('.filter-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      activeFilter = btn.dataset.filter;
      applyFilters();
    }});
  }});

  // ── Checkboxes ────────────────────────────────────────────────────────────
  document.querySelectorAll('.todo-check').forEach(cb => {{
    cb.addEventListener('change', () => {{
      cb.closest('.card').classList.toggle('done', cb.checked);
    }});
  }});

  // ── Smooth scroll for nav links ───────────────────────────────────────────
  document.querySelectorAll('a[href^="#"]').forEach(link => {{
    link.addEventListener('click', e => {{
      e.preventDefault();
      const target = document.querySelector(link.getAttribute('href'));
      if (target) target.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
    }});
  }});
</script>
</body>
</html>
"""

    with open(output_file, "w") as f:
        f.write(html_content)

    tqdm.write(f"\nWrote {output_file}")


def _slug(text: str) -> str:
    return text.lower().replace(" ", "-").replace("/", "-").replace(".", "")
