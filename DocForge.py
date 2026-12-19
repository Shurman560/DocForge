"""
Single-File Software Documentation Manager (Phase 11 — Full Copy-Paste Build)
- Zero-dependency Python stdlib (tkinter, ttk, json, html, re, pathlib, datetime, uuid, base64, tempfile, webbrowser).
- Optional Pillow support for cross-platform clipboard image paste (with Windows PowerShell fallback).
- Auto-opens most recent JSON on startup + Recent JSON dropdown menu (~/.docforge_state.json).
- JSON persistence with atomic writes + auto-save .bak snapshots every 60s + Restore .bak button.
- Arbitrary nested hierarchy: Sections -> Subsections -> Sub-subsections (reorder, reparent/move, promote, clone).
- Per-node Last Modified timestamp, Quick Jump (Ctrl+K), Expand All / Collapse All (Editor & HTML).
- Markdown-lite editor + Markdown tables + Ctrl+V clipboard image pasting (base64 in JSON).
- Deleting an image strips all ![...](img:id) references across the entire document.
- Grouped Callout Menubutton (General / Changelog / Status) with selection wrapping.
- Cross-section link picker in editor ([Title](#slug)).
- HTML Themes (all keep the intuitive left sidebar + nested subsections):
  "Dark base", "Ai Modern", "Corporate simple" (fixed sidebar buttons), "Aurora Glass", "Blueprint Grid".
- Live Preview, Image Manager + Orphan Cleanup, Undo/Redo, Global Search & Replace.
- Standalone HTML export with nested TOC, search, expand/collapse all, copyable & syntax-tinted code,
  image lightbox, Print/PDF button, and active scroll highlight.
"""

from __future__ import annotations

import base64
import copy
import datetime as dt
import html
import io
import json
import re
import subprocess
import sys
import tempfile
import tkinter as tk
import uuid
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    from PIL import ImageGrab  # type: ignore
    HAS_PIL = True
except Exception:
    HAS_PIL = False


APP_TITLE = "DocForge — Documentation Manager"
IMG_TOKEN_RE = re.compile(r"!\[[^\]]*\]\(img:([A-Za-z0-9_-]+)\)")
AUTOSAVE_INTERVAL_MS = 60_000
STATE_FILE = Path.home() / ".docforge_state.json"
MAX_RECENT_FILES = 10

CALLOUT_TYPES: list[tuple[str, str, str, str]] = [
    ("NOTE", "Note", "#38bdf8", "General"),
    ("TIP", "Tip", "#22c55e", "General"),
    ("WARNING", "Warning", "#f59e0b", "General"),
    ("FEATURE", "Feature", "#6366f1", "Changelog"),
    ("CHANGE", "Change", "#eab308", "Changelog"),
    ("FIX", "Fix", "#10b981", "Changelog"),
    ("BUG", "Bug", "#ef4444", "Changelog"),
    ("REMOVED", "Removed", "#f43f5e", "Changelog"),
    ("DRAFT", "Draft", "#94a3b8", "Status"),
    ("IN_REVIEW", "In Review", "#a855f7", "Status"),
    ("FINAL", "Final", "#14b8a6", "Status"),
    ("DEPRECATED", "Deprecated", "#fb7185", "Status"),
]
CALLOUT_MAP = {k: (label, color) for k, label, color, _grp in CALLOUT_TYPES}
CALLOUT_HEADER_RE = re.compile(
    r"^\[!(NOTE|WARNING|TIP|BUG|FIX|FEATURE|REMOVED|CHANGE|DRAFT|IN[_\s-]REVIEW|FINAL|DEPRECATED)\]\s*(.*)$",
    re.IGNORECASE,
)

THEME_NAMES = ["Dark base", "Ai Modern", "Corporate simple", "Aurora Glass", "Blueprint Grid"]

THEME_CSS: dict[str, str] = {
    "Dark base": """
  :root {
    --bg: #0f172a; --panel: #111827; --surface: #1e293b;
    --card-bg: rgba(30,41,59,0.42); --sub-bg: rgba(15,23,42,0.55);
    --callout-bg: rgba(15,23,42,0.65); --table-head: #162033;
    --table-alt: rgba(15,23,42,0.35); --code-bar: #162033;
    --text: #e2e8f0; --heading: #f8fafc; --sub-heading: #f1f5f9;
    --muted: #94a3b8; --accent: #38bdf8; --accent-soft: rgba(56,189,248,0.14);
    --accent-border: rgba(56,189,248,0.38); --border: #334155; --code-bg: #090e1a;
    --font-body: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --font-code: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius: 12px;
  }
""",
    "Ai Modern": """
  :root {
    --bg: #05060d; --panel: rgba(10,13,26,0.92); --surface: #12172e;
    --card-bg: linear-gradient(180deg, rgba(20,27,54,0.82) 0%, rgba(10,14,29,0.92) 100%);
    --sub-bg: rgba(7,10,22,0.78); --callout-bg: rgba(14,22,45,0.88);
    --table-head: #141c38; --table-alt: rgba(129,140,248,0.05); --code-bar: #111830;
    --text: #dce3ff; --heading: #ffffff; --sub-heading: #eef2ff;
    --muted: #8b97c7; --accent: #22d3ee; --accent-soft: rgba(34,211,238,0.14);
    --accent-border: rgba(129,140,248,0.55); --border: rgba(99,102,241,0.32); --code-bg: #04050b;
    --font-body: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --font-code: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius: 14px;
  }
  body {
    background:
      radial-gradient(1100px 520px at 78% -8%, rgba(34,211,238,0.20), transparent 58%),
      radial-gradient(900px 520px at 18% 8%, rgba(139,92,246,0.22), transparent 60%),
      #05060d;
    background-attachment: fixed;
  }
  aside { backdrop-filter: blur(16px); border-right: 1px solid rgba(129,140,248,0.28); }
  .doc-hero {
    position: relative; padding: 26px 30px; border-radius: 16px;
    background: linear-gradient(135deg, rgba(34,211,238,0.08), rgba(139,92,246,0.10));
    border: 1px solid rgba(129,140,248,0.35);
  }
  .doc-hero h1 {
    background: linear-gradient(90deg, #ffffff 0%, #67e8f9 45%, #c4b5fd 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
    letter-spacing: -0.025em;
  }
  .doc-section {
    position: relative; background: var(--card-bg);
    border: 1px solid rgba(129,140,248,0.32);
    box-shadow: 0 0 0 1px rgba(34,211,238,0.08), 0 18px 40px -18px rgba(0,0,0,0.75);
  }
  .doc-section::before {
    content: ""; position: absolute; top: 0; left: 24px; right: 24px; height: 2px;
    background: linear-gradient(90deg, transparent, #22d3ee, #a78bfa, transparent);
    opacity: 0.85;
  }
  .nav-link.active {
    background: linear-gradient(90deg, rgba(34,211,238,0.18), rgba(139,92,246,0.12));
    border-left-color: #22d3ee; box-shadow: inset 0 0 0 1px rgba(34,211,238,0.25);
  }
  .code-block { border-color: rgba(129,140,248,0.38); box-shadow: 0 8px 24px rgba(0,0,0,0.35); }
""",
    "Corporate simple": """
  :root {
    --bg: #f1f5f9; --panel: #0f172a; --surface: #1e293b;
    --card-bg: #ffffff; --sub-bg: #f8fafc;
    --callout-bg: #f8fafc; --table-head: #0f172a;
    --table-alt: #f8fafc; --code-bar: #e2e8f0;
    --text: #1e293b; --heading: #0f172a; --sub-heading: #0f172a;
    --muted: #64748b; --accent: #2563eb; --accent-soft: rgba(37,99,235,0.10);
    --accent-border: rgba(37,99,235,0.32); --border: #cbd5e1; --code-bg: #f8fafc;
    --font-body: "Segoe UI", Inter, -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    --font-code: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius: 6px;
  }
  aside { color: #e2e8f0; border-right: 3px solid #2563eb; }
  aside .brand { color: #ffffff; }
  aside .meta-sub { color: #94a3b8; }
  aside .nav-sec { color: #f1f5f9; }
  aside .nav-link { color: #cbd5e1; }
  aside .nav-link:hover, aside .nav-link.active { background: rgba(37,99,235,0.22); color: #ffffff; border-left-color: #60a5fa; }
  aside #search { background: #1e293b; color: #f8fafc; border-color: #334155; }
  aside .toc-btn { background: #1e293b; color: #f1f5f9; border-color: #475569; }
  aside .toc-btn:hover { background: #2563eb; color: #ffffff; border-color: #60a5fa; }
  aside .toc-toggle { color: #94a3b8; }
  aside .toc-toggle:hover { color: #60a5fa; }
  .doc-hero { border-bottom: 3px solid #0f172a; padding-bottom: 18px; }
  .doc-hero h1 { font-weight: 800; letter-spacing: -0.02em; }
  .doc-section { border-top: 3px solid #0f172a; box-shadow: 0 2px 8px rgba(15,23,42,0.06); }
  .sec-num { background: #0f172a; color: #ffffff; border-radius: 4px; }
  th { color: #ffffff; }
  .code-bar { color: #334155; font-weight: 600; }
  pre, code { color: #0f172a; }
  .copy-btn { color: #1d4ed8; border-color: #93c5fd; background: #eff6ff; }
  .tok-kw { color: #1d4ed8; font-weight: 600; }
  .tok-str { color: #047857; }
  .tok-com { color: #64748b; font-style: italic; }
  .tok-num { color: #b45309; }
""",
    "Aurora Glass": """
  :root {
    --bg: #f4f7fb; --panel: rgba(255,255,255,0.82); --surface: rgba(255,255,255,0.92);
    --card-bg: rgba(255,255,255,0.86); --sub-bg: rgba(240,249,255,0.72);
    --callout-bg: rgba(255,255,255,0.95); --table-head: #eef2ff;
    --table-alt: rgba(99,102,241,0.04); --code-bar: #0f172a;
    --text: #1e293b; --heading: #0f172a; --sub-heading: #1e293b;
    --muted: #475569; --accent: #0284c7; --accent-soft: rgba(2,132,199,0.11);
    --accent-border: rgba(99,102,241,0.34); --border: rgba(15,23,42,0.11); --code-bg: #0b1220;
    --font-body: Inter, "Segoe UI", Roboto, sans-serif;
    --font-code: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius: 16px;
  }
  body {
    background:
      radial-gradient(950px 520px at 8% 0%, rgba(56,189,248,0.22), transparent 58%),
      radial-gradient(880px 520px at 92% 14%, rgba(168,85,247,0.18), transparent 60%),
      radial-gradient(800px 500px at 55% 100%, rgba(16,185,129,0.14), transparent 60%),
      #f4f7fb;
    background-attachment: fixed;
  }
  aside {
    backdrop-filter: blur(18px);
    border-right: 1px solid rgba(99,102,241,0.18);
    box-shadow: 4px 0 24px rgba(15,23,42,0.04);
  }
  aside #search { background: rgba(255,255,255,0.92); color: #0f172a; }
  .nav-link.active {
    background: linear-gradient(90deg, rgba(2,132,199,0.14), rgba(139,92,246,0.14));
    border-left-color: #6366f1; color: #0f172a; font-weight: 600;
  }
  .doc-hero {
    padding: 24px 28px; border-radius: 18px;
    background: linear-gradient(125deg, rgba(255,255,255,0.92), rgba(224,242,254,0.78), rgba(237,233,254,0.72));
    border: 1px solid rgba(99,102,241,0.20);
    box-shadow: 0 12px 32px -18px rgba(15,23,42,0.18);
  }
  .doc-hero h1 {
    background: linear-gradient(90deg, #0f172a 0%, #0284c7 55%, #7c3aed 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
  }
  .doc-section {
    backdrop-filter: blur(14px);
    border: 1px solid rgba(99,102,241,0.16);
    box-shadow: 0 12px 30px -20px rgba(15,23,42,0.16);
  }
  main > section:nth-of-type(3n+1) { border-top: 3px solid #0284c7; }
  main > section:nth-of-type(3n+2) { border-top: 3px solid #7c3aed; }
  main > section:nth-of-type(3n+3) { border-top: 3px solid #059669; }
  .sub-block {
    border-left: 3px solid #6366f1;
    background: rgba(255,255,255,0.72);
    border-top: 1px solid rgba(15,23,42,0.06);
    border-right: 1px solid rgba(15,23,42,0.06);
    border-bottom: 1px solid rgba(15,23,42,0.06);
  }
  .code-block pre, .code-block code { color: #e2e8f0; }
  .code-bar { color: #e2e8f0; }
  .copy-btn { color: #38bdf8; border-color: rgba(56,189,248,0.45); }
""",
    "Blueprint Grid": """
  :root {
    --bg: #f8fafc; --panel: #ffffff; --surface: #f1f5f9;
    --card-bg: #ffffff; --sub-bg: #fcfdff;
    --callout-bg: #f8fafc; --table-head: #e2e8f0;
    --table-alt: #f8fafc; --code-bar: #0f172a;
    --text: #1e293b; --heading: #0f172a; --sub-heading: #0f172a;
    --muted: #475569; --accent: #0f766e; --accent-soft: rgba(15,118,110,0.12);
    --accent-border: rgba(15,118,110,0.45); --border: #cbd5e1; --code-bg: #0f172a;
    --font-body: Inter, "Segoe UI", Roboto, sans-serif;
    --font-code: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius: 3px;
  }
  body {
    background-color: #f8fafc;
    background-image:
      linear-gradient(to right, rgba(15,118,110,0.07) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(15,118,110,0.07) 1px, transparent 1px);
    background-size: 24px 24px;
  }
  aside { border-right: 1px solid #94a3b8; }
  aside .toc-btn { background: #ffffff; color: #0f172a; border-color: #94a3b8; border-radius: 3px; }
  aside .toc-btn:hover { background: #0f766e; color: #ffffff; border-color: #0f766e; }
  .nav-link, #search, .toc-btn, .table-wrap, .code-block, .callout, .badge, .sec-num { border-radius: 3px; }
  .doc-hero {
    background: #ffffff; border: 1px solid #94a3b8; border-left: 6px solid #0f766e;
    border-radius: 3px; padding: 22px 26px;
  }
  .doc-section {
    padding: 0 0 22px; overflow: hidden;
    border: 1px solid #94a3b8; border-radius: 3px;
    box-shadow: 4px 4px 0 rgba(15,23,42,0.07);
  }
  .doc-section .sec-header {
    width: 100%; margin: 0; padding: 14px 22px;
    background: #e6f4f1; border-bottom: 1px solid #99f6e4; border-left: 5px solid #0f766e;
  }
  .doc-section > .node-mod,
  .doc-section > .sec-summary,
  .doc-section > .sec-body,
  .doc-section > .sub-block {
    padding-left: 22px; padding-right: 22px;
  }
  .doc-section > .node-mod { padding-top: 10px; }
  .sub-block {
    margin: 18px 22px 0; padding: 0 0 14px;
    border: 1px solid #cbd5e1; border-radius: 3px; background: #ffffff;
  }
  .sub-block > h3, .sub-block > h4, .sub-block > h5 {
    display: block; width: 100%; margin: 0 0 10px; padding: 9px 16px;
    background: #eef2ff; border-bottom: 1px solid #c7d2fe; border-left: 4px solid #4338ca;
  }
  .sub-block > .node-mod,
  .sub-block > .sub-summary,
  .sub-block > .sec-body,
  .sub-block > .sub-block {
    padding-left: 16px; padding-right: 16px;
  }
  .code-block pre, .code-block code { color: #e2e8f0; }
  .code-bar { color: #e2e8f0; }
  .copy-btn { color: #5eead4; border-color: #2dd4bf; }
  th { color: #0f172a; }
""",
}


def _now_stamp() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def make_node(
    title: str = "Subsection",
    summary: str = "",
    body: str = "",
    children: list | None = None,
    updated_at: str = "",
) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "title": title,
        "summary": summary,
        "body": body,
        "updated_at": updated_at or _now_stamp(),
        "children": children if children is not None else [],
    }


def make_section(
    title: str = "Section",
    summary: str = "",
    body: str = "",
    children: list | None = None,
    updated_at: str = "",
) -> dict:
    return make_node(title=title, summary=summary, body=body, children=children, updated_at=updated_at)


def clone_node_subtree(node: dict) -> dict:
    """Deep-copy a node and all descendants with fresh UUIDs."""
    cloned = {
        "id": str(uuid.uuid4()),
        "title": f"{node.get('title') or 'Untitled'} (Copy)",
        "summary": str(node.get("summary") or ""),
        "body": str(node.get("body") or ""),
        "updated_at": _now_stamp(),
        "children": [],
    }
    for ch in node.get("children", []):
        child_copy = clone_node_subtree(ch)
        if child_copy["title"].endswith(" (Copy)"):
            child_copy["title"] = child_copy["title"][:-7]
        cloned["children"].append(child_copy)
    return cloned


DEFAULT_DOC = {
    "meta": {
        "title": "System Documentation",
        "version": "v1.1.0",
        "subtitle": "Architecture, interfaces, and operational notes",
        "updated_at": "",
        "markdown_mode": True,
        "theme": "Dark base",
    },
    "images": {},
    "sections": [
        make_section(
            title="Overview",
            summary="High-level purpose, scope, and system boundaries.",
            body=(
                "Write in **Markdown-lite**, paste screenshots with **Ctrl+V**, and link to [Scope & Constraints](#scope-constraints).\n\n"
                "> [!NOTE]\n"
                "> Deterministic timing applies to all control-loop tasks.\n\n"
                "| Signal | Direction | Notes |\n"
                "| :--- | :---: | :--- |\n"
                "| `CAN_TX` | Out | 500 kbps bus |\n"
                "| `IRQ_STAT` | In | Edge-triggered |\n\n"
                "```c\n"
                "int init_bus(void) {\n"
                "    return 0;\n"
                "}\n"
                "```"
            ),
            children=[
                make_node(
                    title="Scope & Constraints",
                    summary="Deterministic timing and memory rules.",
                    body="- No dynamic allocation in ISR\n- Explicit error codes",
                    children=[
                        make_node(
                            title="Interrupt Latency Budget",
                            summary="Worst-case execution bounds.",
                            body="Keep ISR handlers under **15 us**.",
                        )
                    ],
                )
            ],
        )
    ],
}


def load_app_state() -> dict:
    if not STATE_FILE.exists():
        return {"last_json": "", "recent_jsons": []}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"last_json": "", "recent_jsons": []}
        last_json = str(data.get("last_json") or "")
        recent_raw = data.get("recent_jsons")
        recent = [str(p) for p in recent_raw if isinstance(p, str) and p.strip()] if isinstance(recent_raw, list) else []
        return {"last_json": last_json, "recent_jsons": recent[:MAX_RECENT_FILES]}
    except Exception:
        return {"last_json": "", "recent_jsons": []}


def save_app_state(state: dict) -> None:
    try:
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(STATE_FILE)
    except Exception:
        pass


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return slug or "section"


def _split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def _is_table_separator(line: str) -> bool:
    cells = _split_table_row(line)
    if not cells:
        return False
    return all(re.match(r"^:?-{3,}:?$", c) is not None for c in cells)


def _table_alignments(sep_line: str) -> list[str]:
    aligns: list[str] = []
    for c in _split_table_row(sep_line):
        left = c.startswith(":")
        right = c.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _sanitize_href(href: str) -> str:
    h = href.strip()
    if h.startswith("#"):
        return html.escape(h, quote=True)
    if re.match(r"^(https?://|mailto:)", h, re.IGNORECASE):
        return html.escape(h, quote=True)
    return "#"


def _format_inline_md(text: str, markdown_enabled: bool, images: dict | None = None) -> str:
    escaped = html.escape(text)
    if not markdown_enabled:
        return escaped

    slots: list[str] = []

    def _stash(fragment: str) -> str:
        slots.append(fragment)
        return f"\x00SLOT{len(slots) - 1}\x00"

    def _img_repl(match: re.Match) -> str:
        alt_text = html.escape(match.group(1) or "image")
        img_id = match.group(2)
        img_entry = (images or {}).get(img_id)
        if not img_entry:
            return _stash(f'<span class="missing-img">[Missing image: {html.escape(img_id)}]</span>')
        mime = html.escape(img_entry.get("mime", "image/png"))
        b64 = img_entry.get("data_b64", "")
        src = f"data:{mime};base64,{b64}"
        return _stash(
            f'<figure class="doc-img">'
            f'<img src="{src}" alt="{alt_text}" onclick="openLightbox(this.src, this.alt)" />'
            f"<figcaption>{alt_text}</figcaption>"
            f"</figure>"
        )

    def _link_repl(match: re.Match) -> str:
        label = _format_inline_md(html.unescape(match.group(1)), True, images)
        href = _sanitize_href(html.unescape(match.group(2)))
        return _stash(f'<a class="doc-link" href="{href}">{label}</a>')

    escaped = re.sub(r"!\[([^\]\n]*)\]\(img:([A-Za-z0-9_-]+)\)", _img_repl, escaped)
    escaped = re.sub(r"\[([^\]\n]+)\]\(([^)\n]+)\)", _link_repl, escaped)
    escaped = re.sub(r"`([^`\n]+)`", lambda m: _stash(f"<code>{m.group(1)}</code>"), escaped)
    escaped = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)

    for i, frag in enumerate(slots):
        escaped = escaped.replace(f"\x00SLOT{i}\x00", frag)
    return escaped


def _render_blockquote_or_callout(quote_lines: list[str], markdown_enabled: bool, images: dict | None) -> str:
    if not quote_lines:
        return ""
    if markdown_enabled:
        m = CALLOUT_HEADER_RE.match(quote_lines[0].strip())
        if m:
            raw_kind = m.group(1).upper().replace(" ", "_").replace("-", "_")
            label, color = CALLOUT_MAP.get(raw_kind, (raw_kind.title(), "#38bdf8"))
            rest_lines: list[str] = []
            if m.group(2).strip():
                rest_lines.append(m.group(2).strip())
            rest_lines.extend(quote_lines[1:])
            body_html = (
                "<br>".join(_format_inline_md(ln, True, images) for ln in rest_lines)
                if rest_lines
                else ""
            )
            return (
                f'<div class="callout callout-{raw_kind.lower()}" style="--callout-color:{color}">'
                f'<div class="callout-title">{html.escape(label)}</div>'
                f'<div class="callout-body">{body_html}</div>'
                f"</div>"
            )
    joined = "<br>".join(_format_inline_md(ln, markdown_enabled, images) for ln in quote_lines)
    return f"<blockquote>{joined}</blockquote>"


def render_markdown_html(
    raw_text: str,
    markdown_enabled: bool = True,
    images: dict | None = None,
) -> str:
    lines = raw_text.replace("\r\n", "\n").split("\n")
    out: list[str] = []

    in_code = False
    code_lang = ""
    code_lines: list[str] = []

    list_mode: str | None = None
    para_lines: list[str] = []
    quote_lines: list[str] = []

    def flush_para() -> None:
        nonlocal para_lines
        if para_lines:
            joined = "<br>".join(_format_inline_md(ln, markdown_enabled, images) for ln in para_lines)
            out.append(f"<p>{joined}</p>")
            para_lines = []

    def flush_list() -> None:
        nonlocal list_mode
        if list_mode:
            out.append(f"</{list_mode}>")
            list_mode = None

    def flush_quote() -> None:
        nonlocal quote_lines
        if quote_lines:
            out.append(_render_blockquote_or_callout(quote_lines, markdown_enabled, images))
            quote_lines = []

    def flush_code() -> None:
        nonlocal in_code, code_lang, code_lines
        code_text = html.escape("\n".join(code_lines))
        lang_attr = html.escape((code_lang or "").lower(), quote=True)
        lang_label = html.escape(code_lang or "code")
        out.append(
            '<div class="code-block">'
            f'<div class="code-bar"><span>{lang_label}</span>'
            '<button type="button" class="copy-btn" onclick="copyCode(this)">Copy</button></div>'
            f'<pre><code data-lang="{lang_attr}">{code_text}</code></pre>'
            "</div>"
        )
        in_code = False
        code_lang = ""
        code_lines = []

    fence_open_re = re.compile(r"^\s*```([A-Za-z0-9_+#.-]*)\s*$")
    fence_close_re = re.compile(r"^\s*```\s*$")

    i = 0
    total = len(lines)
    while i < total:
        line = lines[i]

        if in_code:
            if fence_close_re.match(line):
                flush_code()
            else:
                code_lines.append(line)
            i += 1
            continue

        m_open = fence_open_re.match(line)
        if m_open:
            flush_para()
            flush_list()
            flush_quote()
            in_code = True
            code_lang = m_open.group(1) or ""
            code_lines = []
            i += 1
            continue

        if (
            markdown_enabled
            and "|" in line
            and i + 1 < total
            and "|" in lines[i + 1]
            and _is_table_separator(lines[i + 1])
        ):
            flush_para()
            flush_list()
            flush_quote()

            headers = _split_table_row(line)
            aligns = _table_alignments(lines[i + 1])
            i += 2

            rows: list[list[str]] = []
            while i < total and "|" in lines[i] and lines[i].strip():
                if _is_table_separator(lines[i]):
                    i += 1
                    continue
                rows.append(_split_table_row(lines[i]))
                i += 1

            th_cells = []
            for col_idx, h_cell in enumerate(headers):
                align = aligns[col_idx] if col_idx < len(aligns) else "left"
                th_cells.append(f'<th style="text-align:{align}">{_format_inline_md(h_cell, True, images)}</th>')

            tr_rows = []
            for row in rows:
                td_cells = []
                for col_idx in range(len(headers)):
                    align = aligns[col_idx] if col_idx < len(aligns) else "left"
                    val = row[col_idx] if col_idx < len(row) else ""
                    td_cells.append(f'<td style="text-align:{align}">{_format_inline_md(val, True, images)}</td>')
                tr_rows.append(f"<tr>{''.join(td_cells)}</tr>")

            out.append(
                '<div class="table-wrap"><table>'
                f"<thead><tr>{''.join(th_cells)}</tr></thead>"
                f"<tbody>{''.join(tr_rows)}</tbody>"
                "</table></div>"
            )
            continue

        stripped = line.strip()
        if not stripped:
            flush_para()
            flush_list()
            flush_quote()
            i += 1
            continue

        if markdown_enabled and stripped in ("---", "***", "___"):
            flush_para()
            flush_list()
            flush_quote()
            out.append("<hr />")
            i += 1
            continue

        if markdown_enabled:
            h_match = re.match(r"^(#{1,3})\s+(.*)$", stripped)
            if h_match:
                flush_para()
                flush_list()
                flush_quote()
                level = len(h_match.group(1)) + 2
                out.append(f"<h{level}>{_format_inline_md(h_match.group(2), True, images)}</h{level}>")
                i += 1
                continue

            if stripped.startswith("> "):
                flush_para()
                flush_list()
                quote_lines.append(stripped[2:])
                i += 1
                continue
            if stripped == ">":
                flush_para()
                flush_list()
                quote_lines.append("")
                i += 1
                continue

        flush_quote()

        ul_match = re.match(r"^[-*+]\s+(.*)$", stripped)
        ol_match = re.match(r"^\d+\.\s+(.*)$", stripped)

        if ul_match and (markdown_enabled or stripped.startswith(("- ", "* "))):
            flush_para()
            if list_mode != "ul":
                flush_list()
                out.append("<ul>")
                list_mode = "ul"
            out.append(f"<li>{_format_inline_md(ul_match.group(1), markdown_enabled, images)}</li>")
        elif ol_match and markdown_enabled:
            flush_para()
            if list_mode != "ol":
                flush_list()
                out.append("<ol>")
                list_mode = "ol"
            out.append(f"<li>{_format_inline_md(ol_match.group(1), True, images)}</li>")
        else:
            flush_list()
            para_lines.append(line)
        i += 1

    if in_code:
        flush_code()
    flush_para()
    flush_list()
    flush_quote()
    return "\n".join(out)


def _normalize_node(raw: dict, fallback_title: str) -> dict:
    raw_children = raw.get("children")
    if not isinstance(raw_children, list):
        raw_children = raw.get("subsections") if isinstance(raw.get("subsections"), list) else []
    children = [
        _normalize_node(ch, f"{fallback_title}.{j}")
        for j, ch in enumerate(raw_children, start=1)
        if isinstance(ch, dict)
    ]
    return {
        "id": str(raw.get("id") or uuid.uuid4()),
        "title": str(raw.get("title") or fallback_title),
        "summary": str(raw.get("summary") or ""),
        "body": str(raw.get("body") or ""),
        "updated_at": str(raw.get("updated_at") or ""),
        "children": children,
    }


def normalize_doc(raw: dict) -> dict:
    meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
    images_raw = raw.get("images") if isinstance(raw.get("images"), dict) else {}
    images: dict = {}
    for k, v in images_raw.items():
        if isinstance(v, dict) and v.get("data_b64"):
            images[str(k)] = {
                "mime": str(v.get("mime", "image/png")),
                "data_b64": str(v["data_b64"]),
            }

    saved_theme = str(meta.get("theme", "Dark base"))
    if saved_theme not in THEME_CSS:
        saved_theme = "Dark base"

    sections = [
        _normalize_node(sec, f"Section {i}")
        for i, sec in enumerate(raw.get("sections", []), start=1)
        if isinstance(sec, dict)
    ]
    if not sections:
        sections = copy.deepcopy(DEFAULT_DOC["sections"])

    return {
        "meta": {
            "title": str(meta.get("title", "System Documentation")),
            "version": str(meta.get("version", "v1.1.0")),
            "subtitle": str(meta.get("subtitle", "")),
            "updated_at": str(meta.get("updated_at", "")),
            "markdown_mode": bool(meta.get("markdown_mode", True)),
            "theme": saved_theme,
        },
        "images": images,
        "sections": sections,
    }


def _walk_nodes(nodes: list[dict], prefix: str = ""):
    for idx, node in enumerate(nodes, start=1):
        num = f"{prefix}.{idx}" if prefix else f"{idx:02d}"
        yield node, num
        for child, cnum in _walk_nodes(node.get("children", []), num if prefix else str(idx)):
            yield child, cnum


def find_image_usage(doc: dict) -> dict:
    usage: dict = {img_id: [] for img_id in doc.get("images", {})}
    for node, num in _walk_nodes(doc.get("sections", [])):
        loc = f"{num}. {node.get('title') or 'Untitled'}"
        for img_id in IMG_TOKEN_RE.findall(node.get("body", "")):
            usage.setdefault(img_id, [])
            if loc not in usage[img_id]:
                usage[img_id].append(loc)
    return usage


def strip_image_references(doc: dict, img_id: str) -> int:
    pattern = re.compile(rf"!\[[^\]]*\]\(img:{re.escape(img_id)}\)")
    removed = 0
    for node, _num in _walk_nodes(doc.get("sections", [])):
        body, n = pattern.subn("", node.get("body", ""))
        if n:
            node["body"] = re.sub(r"\n{3,}", "\n\n", body).strip()
            removed += n
    return removed


def build_slug_outline(doc: dict) -> list[tuple[str, str]]:
    used: set[str] = set()

    def unique_slug(raw_title: str, fallback: str) -> str:
        base = slugify(raw_title or fallback)
        slug = base
        n = 2
        while slug in used:
            slug = f"{base}-{n}"
            n += 1
        used.add(slug)
        return slug

    outline: list[tuple[str, str]] = []
    for node, num in _walk_nodes(doc.get("sections", [])):
        title = node.get("title") or f"Section {num}"
        slug = unique_slug(title, f"section-{num}")
        depth = num.count(".")
        indent = "   " * depth
        outline.append((f"{indent}{num}. {title}", slug))
    return outline


def build_standalone_html(doc: dict) -> str:
    doc = normalize_doc(doc)
    meta = doc["meta"]
    images = doc["images"]
    md_enabled = meta["markdown_mode"]
    theme_name = meta.get("theme", "Dark base")
    theme_css = THEME_CSS.get(theme_name, THEME_CSS["Dark base"])

    title = html.escape(meta["title"] or "Documentation")
    version = html.escape(meta["version"] or "")
    subtitle = html.escape(meta["subtitle"] or "")
    updated = html.escape(meta["updated_at"] or _now_stamp())

    used_slugs: set[str] = set()

    def unique_slug(raw_title: str, fallback: str) -> str:
        base = slugify(raw_title or fallback)
        slug = base
        n = 2
        while slug in used_slugs:
            slug = f"{base}-{n}"
            n += 1
        used_slugs.add(slug)
        return slug

    def collect_subtree_text(node: dict) -> str:
        parts = [node.get("title", ""), node.get("summary", ""), node.get("body", "")]
        for ch in node.get("children", []):
            parts.append(collect_subtree_text(ch))
        return " ".join(parts)

    def render_nav_node(node: dict, num: str, depth: int) -> str:
        slug = unique_slug(node["title"], f"node-{num}")
        node["_slug"] = slug
        label = html.escape(node["title"])
        cls = "nav-sec" if depth == 0 else "nav-sub"
        pad = "" if depth == 0 else f' style="padding-left:{14 + depth * 14}px"'
        children = node.get("children", [])
        has_kids = bool(children)
        toggle_html = (
            '<button type="button" class="toc-toggle" aria-label="Toggle children" onclick="toggleGroup(this)">▾</button>'
            if has_kids
            else '<span class="toc-spacer"></span>'
        )
        children_html = "".join(
            render_nav_node(ch, f"{num}.{idx}" if depth > 0 else f"{int(num)}.{idx}", depth + 1)
            for idx, ch in enumerate(children, start=1)
        )
        kids_wrap = f'<div class="nav-children">{children_html}</div>' if has_kids else ""
        return (
            f'<div class="nav-group" data-group="{slug}">'
            f'<div class="nav-row">'
            f"{toggle_html}"
            f'<a class="nav-link {cls} spy-link" data-target="{slug}" href="#{slug}"{pad}>'
            f'<span class="nav-num">{html.escape(num)}</span><span>{label}</span></a>'
            f"</div>"
            f"{kids_wrap}"
            f"</div>"
        )

    def render_sub_article(node: dict, num: str, depth: int) -> str:
        slug = node["_slug"]
        n_title = html.escape(node["title"])
        n_summary = html.escape(node["summary"])
        n_body = render_markdown_html(node["body"], md_enabled, images)
        search_attr = html.escape(collect_subtree_text(node).lower())
        heading_tag = "h3" if depth == 1 else ("h4" if depth == 2 else "h5")
        sum_html = f'<p class="sub-summary">{n_summary}</p>' if n_summary else ""
        mod_html = (
            f'<div class="node-mod">Updated {html.escape(node["updated_at"])}</div>'
            if node.get("updated_at")
            else ""
        )
        children_html = "".join(
            render_sub_article(ch, f"{num}.{idx}", depth + 1)
            for idx, ch in enumerate(node.get("children", []), start=1)
        )
        return (
            f'<article id="{slug}" class="sub-block spy-target" data-search="{search_attr}">'
            f'<{heading_tag}><span class="sub-num">{html.escape(num)}</span> {n_title}</{heading_tag}>'
            f"{mod_html}"
            f"{sum_html}"
            f'<div class="sec-body">{n_body}</div>'
            f"{children_html}"
            f"</article>"
        )

    nav_parts: list[str] = []
    article_parts: list[str] = []

    for s_idx, sec in enumerate(doc["sections"], start=1):
        s_num = f"{s_idx:02d}"
        nav_parts.append(render_nav_node(sec, s_num, 0))
        s_slug = sec["_slug"]
        s_title = html.escape(sec["title"])
        s_summary = html.escape(sec["summary"])
        s_body_html = render_markdown_html(sec["body"], md_enabled, images)
        s_sum_html = f'<p class="sec-summary">{s_summary}</p>' if s_summary else ""
        s_mod_html = (
            f'<div class="node-mod">Updated {html.escape(sec["updated_at"])}</div>'
            if sec.get("updated_at")
            else ""
        )
        sec_search = html.escape(collect_subtree_text(sec).lower())
        children_html = "".join(
            render_sub_article(ch, f"{s_idx}.{idx}", 1)
            for idx, ch in enumerate(sec.get("children", []), start=1)
        )
        article_parts.append(
            f'<section id="{s_slug}" class="doc-section spy-target" data-search="{sec_search}">'
            f'<div class="sec-header"><span class="sec-num">{s_num}</span><h2>{s_title}</h2></div>'
            f"{s_mod_html}"
            f"{s_sum_html}"
            f'<div class="sec-body">{s_body_html}</div>'
            f"{children_html}"
            f"</section>"
        )

    version_badge = f'<span class="badge">{version}</span>' if version else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title}</title>
<style>
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0; font-family: var(--font-body);
    background: var(--bg); color: var(--text); display: flex; min-height: 100vh; line-height: 1.65;
  }}
  aside {{
    width: 320px; flex: 0 0 320px; background: var(--panel); border-right: 1px solid var(--border);
    padding: 22px 14px; position: sticky; top: 0; height: 100vh; overflow-y: auto;
  }}
  .brand {{ font-weight: 700; font-size: 1.05rem; color: var(--heading); margin-bottom: 6px; }}
  .meta-sub {{ font-size: 0.8rem; color: var(--muted); margin-bottom: 12px; }}
  .badge {{
    display: inline-block; font-size: 0.75rem; padding: 2px 8px; border-radius: 999px;
    background: var(--accent-soft); color: var(--accent); border: 1px solid var(--accent-border);
    margin-bottom: 12px;
  }}
  #search {{
    width: 100%; padding: 9px 12px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--surface); color: var(--text); font-size: 0.9rem; margin-bottom: 8px; outline: none;
  }}
  #search:focus {{ border-color: var(--accent); }}
  .toc-actions {{
    display: flex; gap: 6px; margin-bottom: 12px; flex-wrap: wrap;
  }}
  .toc-btn {{
    flex: 1; padding: 5px 8px; border-radius: 6px; border: 1px solid var(--border);
    background: var(--surface); color: var(--text); font-size: 0.75rem; cursor: pointer;
  }}
  .toc-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .nav-group {{ margin-bottom: 2px; }}
  .nav-row {{ display: flex; align-items: center; gap: 2px; }}
  .toc-toggle {{
    width: 20px; height: 24px; border: none; background: transparent; color: var(--muted);
    cursor: pointer; font-size: 0.75rem; padding: 0; flex-shrink: 0;
  }}
  .toc-toggle:hover {{ color: var(--accent); }}
  .toc-spacer {{ width: 20px; flex-shrink: 0; }}
  .nav-group.collapsed > .nav-children {{ display: none; }}
  .nav-group.collapsed > .nav-row .toc-toggle {{ transform: rotate(-90deg); }}
  .nav-link {{
    flex: 1; display: flex; gap: 8px; align-items: baseline; padding: 6px 8px; border-radius: 7px;
    color: var(--muted); text-decoration: none; font-size: 0.88rem; border-left: 2px solid transparent;
  }}
  .nav-sec {{ font-weight: 600; color: var(--sub-heading); font-size: 0.92rem; }}
  .nav-sub {{ font-size: 0.83rem; }}
  .nav-link:hover {{ background: var(--surface); color: var(--heading); }}
  .nav-link.active {{
    background: var(--accent-soft); color: var(--heading); border-left-color: var(--accent);
  }}
  .nav-num {{ color: var(--accent); font-size: 0.76rem; font-variant-numeric: tabular-nums; flex-shrink: 0; }}
  main {{ flex: 1; max-width: 980px; padding: 40px 52px 96px; }}
  .doc-hero {{ border-bottom: 1px solid var(--border); padding-bottom: 22px; margin-bottom: 32px; }}
  .doc-hero h1 {{ margin: 0 0 8px; font-size: 2.05rem; color: var(--heading); }}
  .doc-hero p {{ margin: 0; color: var(--muted); }}
  .doc-section {{
    padding: 24px 28px; border: 1px solid var(--border); border-radius: var(--radius);
    background: var(--card-bg); margin-bottom: 26px; scroll-margin-top: 24px;
  }}
  .sec-header {{ display: flex; align-items: center; gap: 12px; margin-bottom: 4px; }}
  .sec-num {{
    font-size: 0.8rem; font-weight: 700; color: var(--accent);
    background: var(--accent-soft); padding: 3px 8px; border-radius: 6px;
  }}
  .doc-section h2 {{ margin: 0; font-size: 1.38rem; color: var(--heading); }}
  .node-mod {{ font-size: 0.76rem; color: var(--muted); margin-bottom: 10px; }}
  .sec-summary, .sub-summary {{ color: var(--muted); margin: 0 0 14px; font-size: 0.95rem; }}
  .sub-block {{
    margin-top: 16px; padding: 14px 18px; border-left: 3px solid var(--accent);
    background: var(--sub-bg); border-radius: 0 8px 8px 0; scroll-margin-top: 24px;
  }}
  .sub-block h3, .sub-block h4, .sub-block h5 {{ margin: 0 0 4px; color: var(--sub-heading); }}
  .sub-block h3 {{ font-size: 1.12rem; }}
  .sub-block h4 {{ font-size: 1.02rem; }}
  .sub-block h5 {{ font-size: 0.96rem; }}
  .sub-num {{ color: var(--accent); font-size: 0.85rem; margin-right: 6px; }}
  a.doc-link {{ color: var(--accent); text-decoration: none; border-bottom: 1px dashed var(--accent-border); }}
  a.doc-link:hover {{ border-bottom-style: solid; }}
  .callout {{
    margin: 14px 0; padding: 12px 16px; border-radius: 8px;
    border-left: 4px solid var(--callout-color, var(--accent));
    background: var(--callout-bg); border-top: 1px solid var(--border);
    border-right: 1px solid var(--border); border-bottom: 1px solid var(--border);
  }}
  .callout-title {{
    font-size: 0.78rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em;
    color: var(--callout-color, var(--accent)); margin-bottom: 4px;
  }}
  .callout-body {{ color: var(--text); }}
  .table-wrap {{ overflow-x: auto; margin: 14px 0; border: 1px solid var(--border); border-radius: 8px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid var(--border); }}
  th {{ background: var(--table-head); color: var(--heading); font-weight: 600; }}
  tbody tr:last-child td {{ border-bottom: none; }}
  tbody tr:nth-child(even) {{ background: var(--table-alt); }}
  .doc-img {{ margin: 16px 0; }}
  .doc-img img {{
    max-width: 100%; height: auto; border-radius: 8px; border: 1px solid var(--border);
    cursor: zoom-in; display: block;
  }}
  .doc-img figcaption {{ font-size: 0.8rem; color: var(--muted); margin-top: 6px; }}
  .missing-img {{ color: #f87171; font-family: var(--font-code); font-size: 0.85rem; }}
  .code-block {{
    margin: 14px 0; border: 1px solid var(--border); border-radius: 9px; overflow: hidden;
    background: var(--code-bg);
  }}
  .code-bar {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 6px 12px; background: var(--code-bar); border-bottom: 1px solid var(--border);
    font-size: 0.76rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em;
  }}
  .copy-btn {{
    background: transparent; color: var(--accent); border: 1px solid var(--accent-border);
    border-radius: 5px; padding: 2px 8px; font-size: 0.74rem; cursor: pointer;
  }}
  .copy-btn:hover {{ background: var(--accent-soft); }}
  pre {{ margin: 0; padding: 14px 16px; overflow-x: auto; font-size: 0.88rem; }}
  code {{ font-family: var(--font-code); }}
  .tok-kw {{ color: #7dd3fc; font-weight: 600; }}
  .tok-str {{ color: #86efac; }}
  .tok-com {{ color: #64748b; font-style: italic; }}
  .tok-num {{ color: #fcd34d; }}
  blockquote {{
    margin: 12px 0; padding: 10px 14px; border-left: 3px solid var(--muted);
    background: var(--table-alt); color: var(--text); border-radius: 0 6px 6px 0;
  }}
  hr {{ border: none; border-top: 1px solid var(--border); margin: 18px 0; }}
  ul, ol {{ padding-left: 22px; }}
  .hidden {{ display: none !important; }}
  #lightbox {{
    position: fixed; inset: 0; background: rgba(2,6,23,0.88); display: none;
    align-items: center; justify-content: center; flex-direction: column; z-index: 999; padding: 24px;
  }}
  #lightbox.open {{ display: flex; }}
  #lightbox img {{ max-width: 95vw; max-height: 85vh; border-radius: 8px; }}
  #lightbox-caption {{ color: #cbd5e1; margin-top: 10px; font-size: 0.9rem; }}
  @media (max-width: 860px) {{
    body {{ flex-direction: column; }}
    aside {{ position: static; width: 100%; height: auto; border-right: none; border-bottom: 1px solid var(--border); }}
    main {{ padding: 26px 18px 64px; }}
  }}
  @media print {{
    aside, .copy-btn, #lightbox {{ display: none; }}
    body {{ background: #fff !important; color: #111 !important; }}
    .doc-section, .sub-block, .code-block, .table-wrap, .callout {{
      border-color: #cbd5e1 !important; background: #fff !important; box-shadow: none !important; break-inside: avoid;
    }}
  }}
  /* --- Active Theme Overrides ({html.escape(theme_name)}) --- */
  {theme_css}
</style>
</head>
<body>
  <aside>
    <div class="brand">{title}</div>
    {version_badge}
    <div class="meta-sub">Updated {updated}</div>
    <input id="search" type="search" placeholder="Filter outline..." aria-label="Filter sections" />
    <div class="toc-actions">
      <button type="button" class="toc-btn" onclick="setAllGroupsCollapsed(false)">Expand All</button>
      <button type="button" class="toc-btn" onclick="setAllGroupsCollapsed(true)">Collapse All</button>
      <button type="button" class="toc-btn" onclick="window.print()">Print / PDF</button>
    </div>
    <nav>{''.join(nav_parts)}</nav>
  </aside>
  <main>
    <header class="doc-hero">
      <h1>{title}</h1>
      <p>{subtitle}</p>
    </header>
    {''.join(article_parts)}
  </main>
  <div id="lightbox" onclick="closeLightbox()">
    <img id="lightbox-img" src="" alt="" />
    <div id="lightbox-caption"></div>
  </div>
  <script>
    const input = document.getElementById("search");
    const groups = Array.from(document.querySelectorAll(".nav-group"));
    input.addEventListener("input", () => {{
      const q = input.value.trim().toLowerCase();
      groups.forEach(grp => {{
        const targetId = grp.dataset.group;
        const targetEl = document.getElementById(targetId);
        const match = !q || (targetEl && (targetEl.dataset.search || "").includes(q));
        grp.classList.toggle("hidden", !match);
        if (targetEl) targetEl.classList.toggle("hidden", !match);
      }});
    }});

    function toggleGroup(btn) {{
      const grp = btn.closest(".nav-group");
      if (grp) grp.classList.toggle("collapsed");
    }}
    function setAllGroupsCollapsed(collapsed) {{
      document.querySelectorAll(".nav-group").forEach(grp => {{
        if (grp.querySelector(".nav-children")) grp.classList.toggle("collapsed", collapsed);
      }});
    }}

    function copyCode(btn) {{
      const block = btn.closest(".code-block");
      const code = block ? block.querySelector("code").innerText : "";
      navigator.clipboard?.writeText(code).then(() => {{
        const orig = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(() => btn.textContent = orig, 1200);
      }});
    }}

    (function highlightCodeBlocks() {{
      const kwByLang = {{
        python: /\\b(def|class|return|if|elif|else|for|while|import|from|as|try|except|finally|with|async|await|True|False|None|pass|break|continue|in|not|and|or)\\b/g,
        c: /\\b(int|void|char|float|double|long|short|unsigned|const|static|struct|enum|typedef|return|if|else|for|while|switch|case|break|continue|sizeof|NULL|true|false)\\b/g,
        cpp: /\\b(int|void|char|bool|auto|const|static|class|struct|template|typename|namespace|return|if|else|for|while|try|catch|new|delete|nullptr|true|false)\\b/g,
        bash: /\\b(if|then|else|fi|for|do|done|while|case|esac|function|export|local|return|echo|exit)\\b/g,
        json: /\\b(true|false|null)\\b/g,
      }};
      document.querySelectorAll("pre code[data-lang]").forEach(el => {{
        const lang = (el.dataset.lang || "").toLowerCase();
        const kwRe = kwByLang[lang];
        if (!kwRe) return;
        const raw = el.textContent;
        const commentRe = (lang === "python" || lang === "bash") ? /#.*/g : /\\/\\/.*|\\/\\*[\\s\\S]*?\\*\\//g;
        const tokens = [];
        const stash = (cls, txt) => {{
          const id = tokens.length;
          tokens.push(`<span class="${{cls}}">${{txt.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")}}</span>`);
          return `\\x00T${{id}}\\x00`;
        }};
        let work = raw.replace(commentRe, m => stash("tok-com", m));
        work = work.replace(/"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'/g, m => stash("tok-str", m));
        work = work.replace(/\\b\\d+(?:\\.\\d+)?\\b/g, m => stash("tok-num", m));
        work = work.replace(kwRe, m => stash("tok-kw", m));
        work = work.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
        work = work.replace(/\\x00T(\\d+)\\x00/g, (_, idx) => tokens[Number(idx)] || "");
        el.innerHTML = work;
      }});
    }})();

    function openLightbox(src, alt) {{
      const lb = document.getElementById("lightbox");
      document.getElementById("lightbox-img").src = src;
      document.getElementById("lightbox-caption").textContent = alt || "";
      lb.classList.add("open");
    }}
    function closeLightbox() {{
      document.getElementById("lightbox").classList.remove("open");
    }}

    const spyLinks = Array.from(document.querySelectorAll(".spy-link"));
    const spyTargets = Array.from(document.querySelectorAll(".spy-target"));
    const linkById = new Map(spyLinks.map(el => [el.dataset.target, el]));

    function setActiveSpy(id) {{
      if (!id || !linkById.has(id)) return;
      spyLinks.forEach(el => el.classList.remove("active"));
      const active = linkById.get(id);
      active.classList.add("active");
      active.scrollIntoView({{ block: "nearest", inline: "nearest" }});
    }}

    if ("IntersectionObserver" in window) {{
      const visible = new Set();
      const observer = new IntersectionObserver(entries => {{
        entries.forEach(entry => {{
          if (entry.isIntersecting) visible.add(entry.target.id);
          else visible.delete(entry.target.id);
        }});
        if (visible.size > 0) {{
          const first = spyTargets.find(el => visible.has(el.id));
          if (first) setActiveSpy(first.id);
        }}
      }}, {{ rootMargin: "-15% 0px -70% 0px", threshold: 0 }});
      spyTargets.forEach(el => observer.observe(el));
    }} else {{
      window.addEventListener("scroll", () => {{
        let current = spyTargets[0] ? spyTargets[0].id : null;
        for (const el of spyTargets) {{
          if (el.getBoundingClientRect().top <= 120) current = el.id;
        }}
        setActiveSpy(current);
      }}, {{ passive: true }});
    }}
  </script>
</body>
</html>
"""


def _clipboard_image_png_bytes() -> bytes | None:
    if HAS_PIL:
        try:
            clip = ImageGrab.grabclipboard()
            if clip is not None and hasattr(clip, "save"):
                buf = io.BytesIO()
                clip.save(buf, format="PNG")
                return buf.getvalue()
        except Exception:
            pass

    if sys.platform.startswith("win"):
        ps_cmd = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$img = [Windows.Forms.Clipboard]::GetImage(); "
            "if ($img -ne $null) { "
            "$ms = New-Object IO.MemoryStream; "
            "$img.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png); "
            "[Convert]::ToBase64String($ms.ToArray()) }"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            b64 = (res.stdout or "").strip()
            if res.returncode == 0 and b64:
                return base64.b64decode(b64)
        except Exception:
            pass
    return None


class DocManagerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1400x840")
        self.minsize(1100, 620)

        self._setup_dpi_and_theme()

        self.app_state: dict = load_app_state()
        self.doc: dict = normalize_doc(copy.deepcopy(DEFAULT_DOC))
        self.json_path: Path | None = None
        self.selected_path: tuple[int, ...] = ()
        self.dirty: bool = False
        self._loading: bool = False
        self._rebuilding_tree: bool = False
        self._preview_path: Path = Path(tempfile.gettempdir()) / "docforge_preview.html"
        self._autosave_after_id: str | None = None

        self._build_ui()
        self._rebuild_recent_menu()
        self._load_most_recent_on_startup()
        self._schedule_autosave()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_dpi_and_theme(self) -> None:
        if sys.platform.startswith("win"):
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        style = ttk.Style(self)
        for preferred in ("vista", "clam", "default"):
            if preferred in style.theme_names():
                style.theme_use(preferred)
                break
        style.configure("Toolbar.TFrame", padding=(10, 8))
        style.configure("Card.TLabelframe", padding=10)
        style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"))

    def _build_ui(self) -> None:
        toolbar = ttk.Frame(self, style="Toolbar.TFrame")
        toolbar.pack(fill="x", side="top")

        ttk.Button(toolbar, text="New", command=self._new_doc).pack(side="left", padx=(0, 3))
        ttk.Button(toolbar, text="Open JSON…", command=self._open_json).pack(side="left", padx=3)

        self.recent_mb = ttk.Menubutton(toolbar, text="Recent ▾")
        self.recent_menu = tk.Menu(self.recent_mb, tearoff=False)
        self.recent_mb["menu"] = self.recent_menu
        self.recent_mb.pack(side="left", padx=(0, 6))

        ttk.Button(toolbar, text="Restore .bak", command=self._restore_backup).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Save JSON", style="Accent.TButton", command=self._save_json).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Save As…", command=self._save_json_as).pack(side="left", padx=(0, 10))
        ttk.Button(toolbar, text="Preview", command=self._preview_html).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Export HTML…", command=self._export_html).pack(side="left", padx=(3, 10))
        ttk.Button(toolbar, text="Images…", command=self._open_image_manager).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Find / Replace…", command=self._open_find_replace).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Quick Jump", command=self._open_quick_jump).pack(side="left", padx=3)

        self.status_var = tk.StringVar(value="unsaved")
        ttk.Label(toolbar, textvariable=self.status_var, foreground="#555").pack(side="right", padx=8)

        ttk.Separator(self, orient="horizontal").pack(fill="x")

        meta_frame = ttk.LabelFrame(self, text="Document Metadata", style="Card.TLabelframe")
        meta_frame.pack(fill="x", padx=12, pady=(10, 6))

        ttk.Label(meta_frame, text="Title:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.title_var = tk.StringVar()
        ttk.Entry(meta_frame, textvariable=self.title_var, width=28).grid(row=0, column=1, sticky="ew", padx=(0, 10))

        ttk.Label(meta_frame, text="Version:").grid(row=0, column=2, sticky="w", padx=(0, 6))
        self.version_var = tk.StringVar()
        ttk.Entry(meta_frame, textvariable=self.version_var, width=10).grid(row=0, column=3, padx=(0, 10))

        ttk.Label(meta_frame, text="Subtitle:").grid(row=0, column=4, sticky="w", padx=(0, 6))
        self.subtitle_var = tk.StringVar()
        ttk.Entry(meta_frame, textvariable=self.subtitle_var, width=30).grid(row=0, column=5, sticky="ew", padx=(0, 12))

        ttk.Label(meta_frame, text="HTML Theme:").grid(row=0, column=6, sticky="w", padx=(0, 6))
        self.theme_var = tk.StringVar(value="Dark base")
        theme_cb = ttk.Combobox(
            meta_frame,
            textvariable=self.theme_var,
            values=THEME_NAMES,
            state="readonly",
            width=16,
        )
        theme_cb.grid(row=0, column=7, padx=(0, 12))
        theme_cb.bind("<<ComboboxSelected>>", self._on_theme_changed)

        self.md_mode_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            meta_frame,
            text="Markdown (.md)",
            variable=self.md_mode_var,
            command=self._on_md_mode_toggle,
        ).grid(row=0, column=8, sticky="e")

        meta_frame.columnconfigure(1, weight=1)
        meta_frame.columnconfigure(5, weight=2)

        for var in (self.title_var, self.version_var, self.subtitle_var):
            var.trace_add("write", self._on_meta_changed)

        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        left = ttk.Labelframe(paned, text="Sections & Nested Subsections", style="Card.TLabelframe")
        paned.add(left, weight=1)

        row1 = ttk.Frame(left)
        row1.pack(fill="x", pady=(0, 4))
        ttk.Button(row1, text="+ Section", command=self._add_section).pack(side="left", padx=(0, 3))
        ttk.Button(row1, text="+ Child", command=self._add_child).pack(side="left", padx=2)
        ttk.Button(row1, text="Clone", command=self._clone_selected).pack(side="left", padx=2)
        ttk.Button(row1, text="Delete", command=self._delete_selected).pack(side="right")

        row2 = ttk.Frame(left)
        row2.pack(fill="x", pady=(0, 4))
        ttk.Button(row2, text="↑", width=3, command=lambda: self._move_selected(-1)).pack(side="left", padx=(0, 3))
        ttk.Button(row2, text="↓", width=3, command=lambda: self._move_selected(1)).pack(side="left", padx=2)
        ttk.Button(row2, text="Move To…", command=self._move_node_dialog).pack(side="left", padx=4)
        ttk.Button(row2, text="Promote", command=self._promote_to_section).pack(side="right")

        row3 = ttk.Frame(left)
        row3.pack(fill="x", pady=(0, 6))
        ttk.Button(row3, text="Expand All", command=lambda: self._set_tree_expanded(True)).pack(side="left", padx=(0, 4))
        ttk.Button(row3, text="Collapse All", command=lambda: self._set_tree_expanded(False)).pack(side="left")

        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        right = ttk.Labelframe(paned, text="Editor", style="Card.TLabelframe")
        paned.add(right, weight=3)

        header_row = ttk.Frame(right)
        header_row.pack(fill="x", pady=(0, 4))
        self.node_kind_var = tk.StringVar(value="Section")
        ttk.Label(header_row, textvariable=self.node_kind_var, font=("Segoe UI", 9, "bold")).pack(side="left")
        self.node_mod_var = tk.StringVar(value="")
        ttk.Label(header_row, textvariable=self.node_mod_var, foreground="#64748b", font=("Segoe UI", 8)).pack(side="right")

        ttk.Label(right, text="Title").pack(anchor="w")
        self.node_title_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.node_title_var).pack(fill="x", pady=(2, 8))

        ttk.Label(right, text="Summary").pack(anchor="w")
        self.node_summary_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.node_summary_var).pack(fill="x", pady=(2, 8))

        md_bar = ttk.Frame(right)
        md_bar.pack(fill="x", pady=(0, 4))
        ttk.Button(md_bar, text="Undo", width=5, command=self._undo).pack(side="left", padx=(0, 2))
        ttk.Button(md_bar, text="Redo", width=5, command=self._redo).pack(side="left", padx=(0, 6))
        ttk.Button(md_bar, text="H3", width=4, command=lambda: self._insert_snippet("### ")).pack(side="left", padx=2)
        ttk.Button(md_bar, text="Bold", width=5, command=lambda: self._wrap_selection("**", "**", "bold")).pack(side="left", padx=2)
        ttk.Button(md_bar, text="Italic", width=6, command=lambda: self._wrap_selection("*", "*", "italic")).pack(side="left", padx=2)
        ttk.Button(md_bar, text="`code`", width=6, command=lambda: self._wrap_selection("`", "`", "code")).pack(side="left", padx=2)
        ttk.Button(md_bar, text="• List", width=6, command=lambda: self._insert_snippet("- ")).pack(side="left", padx=2)
        ttk.Button(md_bar, text="Table", width=6, command=self._insert_table_template).pack(side="left", padx=2)

        callout_mb = ttk.Menubutton(md_bar, text="Callout ▾")
        callout_menu = tk.Menu(callout_mb, tearoff=False)
        for group_name in ("General", "Changelog", "Status"):
            sub_menu = tk.Menu(callout_menu, tearoff=False)
            for key, label, _color, grp in CALLOUT_TYPES:
                if grp != group_name:
                    continue
                sub_menu.add_command(
                    label=f"● {label}",
                    command=lambda k=key, lbl=label: self._insert_callout(k, lbl),
                )
            callout_menu.add_cascade(label=group_name, menu=sub_menu)
        callout_mb["menu"] = callout_menu
        callout_mb.pack(side="left", padx=2)

        ttk.Button(md_bar, text="Link…", command=self._insert_section_link_dialog).pack(side="left", padx=2)
        ttk.Button(md_bar, text="Code Block", command=self._insert_code_block).pack(side="left", padx=4)
        ttk.Button(md_bar, text="Paste Img", command=self._paste_image_action).pack(side="left")

        editor_wrap = ttk.Frame(right)
        editor_wrap.pack(fill="both", expand=True)

        self.body_text = tk.Text(
            editor_wrap,
            wrap="word",
            undo=True,
            maxundo=-1,
            autoseparators=True,
            font=("Consolas", 10),
            relief="flat",
            highlightthickness=1,
            highlightbackground="#cbd5e1",
            padx=10,
            pady=10,
        )
        scroll = ttk.Scrollbar(editor_wrap, orient="vertical", command=self.body_text.yview)
        self.body_text.configure(yscrollcommand=scroll.set)
        self.body_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.body_text.bind("<Control-v>", self._on_paste_shortcut)
        self.body_text.bind("<Control-V>", self._on_paste_shortcut)
        self.body_text.bind("<Shift-Insert>", self._on_paste_shortcut)
        self.body_text.bind("<Control-y>", lambda _e: self._redo_event())
        self.body_text.bind("<Control-Y>", lambda _e: self._redo_event())

        for var in (self.node_title_var, self.node_summary_var):
            var.trace_add("write", self._on_node_field_changed)
        self.body_text.bind("<<Modified>>", self._on_body_modified)

        self.bind("<Control-s>", lambda _e: self._save_json())
        self.bind("<Control-e>", lambda _e: self._export_html())
        self.bind("<Control-p>", lambda _e: self._preview_html())
        self.bind("<Control-f>", lambda _e: self._open_find_replace())
        self.bind("<Control-k>", lambda _e: self._open_quick_jump())
        self.bind("<Control-K>", lambda _e: self._open_quick_jump())

    # ---------- Quick Jump (Ctrl+K) ----------

    def _open_quick_jump(self) -> None:
        items = self._collect_all_paths()
        if not items:
            return

        dlg = tk.Toplevel(self)
        dlg.title("Quick Jump (Ctrl+K)")
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("500x380")

        q_var = tk.StringVar()
        entry = ttk.Entry(dlg, textvariable=q_var)
        entry.pack(fill="x", padx=12, pady=(12, 6))
        entry.focus_set()

        lb = tk.Listbox(dlg)
        lb.pack(fill="both", expand=True, padx=12)

        filtered: list[tuple[tuple[int, ...], str]] = []

        def _refilter(*_args: object) -> None:
            nonlocal filtered
            needle = q_var.get().strip().lower()
            filtered = [
                (p, lbl) for p, lbl in items
                if not needle or needle in lbl.lower()
            ]
            lb.delete(0, "end")
            for _p, lbl in filtered:
                lb.insert("end", lbl)
            if filtered:
                lb.selection_set(0)

        def _jump(_event: object = None) -> None:
            sel = lb.curselection()
            if not sel:
                return
            target_path = filtered[sel[0]][0]
            dlg.destroy()
            self._select_path(target_path)

        q_var.trace_add("write", _refilter)
        entry.bind("<Return>", _jump)
        entry.bind(
            "<Down>",
            lambda _e: (
                lb.selection_clear(0, "end"),
                lb.selection_set(min(lb.size() - 1, (lb.curselection()[0] + 1) if lb.curselection() else 0)),
                "break",
            )[-1],
        )
        lb.bind("<Double-Button-1>", _jump)
        lb.bind("<Return>", _jump)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        _refilter()

    # ---------- Recent JSON State ----------

    def _record_recent_json(self, path: Path) -> None:
        resolved = str(path.resolve())
        recent = [p for p in self.app_state.get("recent_jsons", []) if p != resolved]
        recent.insert(0, resolved)
        self.app_state["recent_jsons"] = recent[:MAX_RECENT_FILES]
        self.app_state["last_json"] = resolved
        save_app_state(self.app_state)
        self._rebuild_recent_menu()

    def _clear_recent_jsons(self) -> None:
        self.app_state["recent_jsons"] = []
        self.app_state["last_json"] = ""
        save_app_state(self.app_state)
        self._rebuild_recent_menu()

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.delete(0, "end")
        recent = self.app_state.get("recent_jsons", [])
        if not recent:
            self.recent_menu.add_command(label="(No recent JSON files)", state="disabled")
            return
        for idx, p_str in enumerate(recent, start=1):
            p = Path(p_str)
            label = f"{idx}. {p.name}  —  {p.parent}"
            self.recent_menu.add_command(
                label=label,
                command=lambda target=p_str: self._open_recent_json(target),
            )
        self.recent_menu.add_separator()
        self.recent_menu.add_command(label="Clear Recent List", command=self._clear_recent_jsons)

    def _open_recent_json(self, path_str: str) -> None:
        if not self._confirm_discard_if_dirty():
            return
        path = Path(path_str)
        if not path.exists():
            messagebox.showwarning(APP_TITLE, f"File no longer exists:\n{path}")
            self.app_state["recent_jsons"] = [
                p for p in self.app_state.get("recent_jsons", []) if p != path_str
            ]
            if self.app_state.get("last_json") == path_str:
                self.app_state["last_json"] = ""
            save_app_state(self.app_state)
            self._rebuild_recent_menu()
            return
        self._load_json_from_path(path)

    def _load_most_recent_on_startup(self) -> None:
        last_str = self.app_state.get("last_json", "")
        if last_str:
            last_path = Path(last_str)
            if last_path.exists():
                try:
                    raw = json.loads(last_path.read_text(encoding="utf-8"))
                    self.doc = normalize_doc(raw)
                    self.json_path = last_path
                    self._refresh_meta_inputs()
                    self._refresh_tree()
                    if self.doc["sections"]:
                        self._select_path((0,))
                    self._mark_dirty(False)
                    return
                except Exception:
                    pass

        self._refresh_meta_inputs()
        self._refresh_tree()
        if self.doc["sections"]:
            self._select_path((0,))
        self._mark_dirty(False)

    # ---------- Tree Path Helpers ----------

    def _get_parent_and_index(self, path: tuple[int, ...]) -> tuple[list[dict], int] | None:
        if not path:
            return None
        container = self.doc["sections"]
        for idx in path[:-1]:
            if not (0 <= idx < len(container)):
                return None
            container = container[idx].setdefault("children", [])
        last = path[-1]
        if not (0 <= last < len(container)):
            return None
        return container, last

    def _get_node_by_path(self, path: tuple[int, ...]) -> dict | None:
        res = self._get_parent_and_index(path)
        if not res:
            return None
        container, idx = res
        return container[idx]

    def _path_to_iid(self, path: tuple[int, ...]) -> str:
        return "n:" + ".".join(str(i) for i in path)

    def _iid_to_path(self, iid: str) -> tuple[int, ...] | None:
        if not iid.startswith("n:"):
            return None
        raw = iid[2:]
        if not raw:
            return None
        try:
            return tuple(int(p) for p in raw.split("."))
        except ValueError:
            return None

    def _path_to_num(self, path: tuple[int, ...]) -> str:
        if not path:
            return ""
        parts = [f"{path[0] + 1:02d}"] + [str(i + 1) for i in path[1:]]
        return ".".join(parts)

    def _collect_all_paths(self, nodes: list[dict] | None = None, prefix: tuple[int, ...] = ()) -> list[tuple[tuple[int, ...], str]]:
        if nodes is None:
            nodes = self.doc["sections"]
        out: list[tuple[tuple[int, ...], str]] = []
        for idx, node in enumerate(nodes):
            p = prefix + (idx,)
            num = self._path_to_num(p)
            indent = "   " * (len(p) - 1)
            out.append((p, f"{indent}{num}. {node.get('title') or 'Untitled'}"))
            out.extend(self._collect_all_paths(node.get("children", []), p))
        return out

    def _set_tree_expanded(self, expanded: bool) -> None:
        def _walk(iid: str) -> None:
            self.tree.item(iid, open=expanded)
            for ch in self.tree.get_children(iid):
                _walk(ch)
        for top in self.tree.get_children(""):
            _walk(top)

    # ---------- Undo / Redo ----------

    def _undo(self) -> None:
        try:
            self.body_text.edit_undo()
        except tk.TclError:
            pass

    def _redo(self) -> None:
        try:
            self.body_text.edit_redo()
        except tk.TclError:
            pass

    def _redo_event(self) -> str:
        self._redo()
        return "break"

    # ---------- Auto-Save Backup & Restore ----------

    def _backup_path(self) -> Path:
        if self.json_path is not None:
            return self.json_path.with_suffix(self.json_path.suffix + ".bak")
        return Path(tempfile.gettempdir()) / "docforge_autosave.json.bak"

    def _schedule_autosave(self) -> None:
        self._autosave_after_id = self.after(AUTOSAVE_INTERVAL_MS, self._run_autosave)

    def _run_autosave(self) -> None:
        if self.dirty:
            try:
                bak = self._backup_path()
                snap = copy.deepcopy(self.doc)
                snap["meta"]["updated_at"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S (autosave)")
                bak.write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")
                self.status_var.set(f"{self.json_path.name if self.json_path else 'unsaved'} * (backup saved)")
            except Exception:
                pass
        self._schedule_autosave()

    def _restore_backup(self) -> None:
        bak = self._backup_path()
        if not bak.exists():
            picked = filedialog.askopenfilename(
                title="Select .bak Backup to Restore",
                filetypes=[("Backup files", "*.bak"), ("JSON files", "*.json"), ("All files", "*.*")],
            )
            if not picked:
                return
            bak = Path(picked)

        if not messagebox.askyesno(
            APP_TITLE,
            f"Restore document from backup?\n{bak}\n\nCurrent unsaved edits in memory will be replaced.",
        ):
            return
        try:
            raw = json.loads(bak.read_text(encoding="utf-8"))
            self.doc = normalize_doc(raw)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Restore failed:\n{exc}")
            return
        self._refresh_meta_inputs()
        self._refresh_tree()
        if self.doc["sections"]:
            self._select_path((0,))
        self._mark_dirty(True)
        self.status_var.set(f"Restored from {bak.name} *")

    # ---------- Preview ----------

    def _preview_html(self) -> None:
        try:
            html_out = build_standalone_html(self.doc)
            self._preview_path.write_text(html_out, encoding="utf-8")
            webbrowser.open(self._preview_path.as_uri())
            self.status_var.set(f"Preview opened ({self.doc['meta'].get('theme', 'Dark base')})")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Preview failed:\n{exc}")

    # ---------- Image Manager + Orphan Cleanup + Reference Removal ----------

    def _open_image_manager(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Image Manager & Orphan Cleanup")
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("700x430")

        cols = ("id", "size_kb", "status", "used_in")
        tv = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="browse")
        tv.heading("id", text="Image ID")
        tv.heading("size_kb", text="Size (KB)")
        tv.heading("status", text="Status")
        tv.heading("used_in", text="Used In")
        tv.column("id", width=130)
        tv.column("size_kb", width=85, anchor="e")
        tv.column("status", width=85, anchor="center")
        tv.column("used_in", width=350)
        tv.pack(fill="both", expand=True, padx=12, pady=(12, 8))

        info_var = tk.StringVar()
        ttk.Label(dlg, textvariable=info_var).pack(anchor="w", padx=12, pady=(0, 6))

        def _populate() -> None:
            for item in tv.get_children():
                tv.delete(item)
            images = self.doc.setdefault("images", {})
            usage = find_image_usage(self.doc)
            orphans = 0
            total_kb = 0.0
            for img_id, entry in sorted(images.items()):
                raw_bytes = int(len(entry.get("data_b64", "")) * 0.75)
                kb = raw_bytes / 1024.0
                total_kb += kb
                locs = usage.get(img_id, [])
                status = "Used" if locs else "Orphan"
                if not locs:
                    orphans += 1
                tv.insert("", "end", iid=img_id, values=(img_id, f"{kb:.1f}", status, ", ".join(locs) or "—"))
            info_var.set(f"{len(images)} image(s) stored | {orphans} orphan(s) | ~{total_kb:.1f} KB total")

        def _insert_selected() -> None:
            sel = tv.selection()
            if not sel:
                return
            img_id = sel[0]
            self.body_text.insert("insert", f"![screenshot](img:{img_id})")
            node = self._get_node_by_path(self.selected_path)
            if node:
                node["body"] = self.body_text.get("1.0", "end-1c")
                node["updated_at"] = _now_stamp()
                self.node_mod_var.set(f"Updated {node['updated_at']}")
            self._mark_dirty(True)
            _populate()

        def _delete_selected() -> None:
            sel = tv.selection()
            if not sel:
                return
            img_id = sel[0]
            locs = find_image_usage(self.doc).get(img_id, [])
            msg = (
                f"Delete image '{img_id}' and remove its {len(locs)} reference(s) from the text?"
                if locs
                else f"Delete orphan image '{img_id}' from JSON?"
            )
            if not messagebox.askyesno(APP_TITLE, msg, parent=dlg):
                return
            self.doc.setdefault("images", {}).pop(img_id, None)
            removed_refs = strip_image_references(self.doc, img_id)
            if removed_refs and self.selected_path:
                self._select_path(self.selected_path)
            self._mark_dirty(True)
            _populate()

        def _prune_orphans() -> None:
            images = self.doc.setdefault("images", {})
            usage = find_image_usage(self.doc)
            orphan_ids = [img_id for img_id in list(images.keys()) if not usage.get(img_id)]
            if not orphan_ids:
                messagebox.showinfo(APP_TITLE, "No orphan images found.", parent=dlg)
                return
            if not messagebox.askyesno(
                APP_TITLE,
                f"Remove {len(orphan_ids)} unused image(s) from the project JSON?",
                parent=dlg,
            ):
                return
            for img_id in orphan_ids:
                images.pop(img_id, None)
            self._mark_dirty(True)
            _populate()

        btns = ttk.Frame(dlg)
        btns.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(btns, text="Insert Token", command=_insert_selected).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Delete Selected", command=_delete_selected).pack(side="left", padx=6)
        ttk.Button(btns, text="Prune Orphans", style="Accent.TButton", command=_prune_orphans).pack(side="left", padx=6)
        ttk.Button(btns, text="Close", command=dlg.destroy).pack(side="right")

        _populate()

    # ---------- Global Search & Replace ----------

    def _open_find_replace(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Find & Replace (Whole Document)")
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("460x220")

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Find:").grid(row=0, column=0, sticky="w", pady=4)
        find_var = tk.StringVar()
        find_entry = ttk.Entry(frm, textvariable=find_var, width=40)
        find_entry.grid(row=0, column=1, sticky="ew", pady=4, padx=(8, 0))
        find_entry.focus_set()

        ttk.Label(frm, text="Replace with:").grid(row=1, column=0, sticky="w", pady=4)
        repl_var = tk.StringVar()
        ttk.Entry(frm, textvariable=repl_var, width=40).grid(row=1, column=1, sticky="ew", pady=4, padx=(8, 0))

        case_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Case sensitive", variable=case_var).grid(row=2, column=1, sticky="w", pady=4, padx=(8, 0))

        result_var = tk.StringVar(value="")
        ttk.Label(frm, textvariable=result_var, foreground="#555").grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 4))
        frm.columnconfigure(1, weight=1)

        def _count_matches() -> None:
            needle = find_var.get()
            if not needle:
                result_var.set("Enter text to search.")
                return
            flags = 0 if case_var.get() else re.IGNORECASE
            pattern = re.compile(re.escape(needle), flags)
            hits = 0
            nodes_hit = 0
            for node, _num in _walk_nodes(self.doc["sections"]):
                c = sum(len(pattern.findall(node[f])) for f in ("title", "summary", "body"))
                if c:
                    hits += c
                    nodes_hit += 1
            result_var.set(f"Found {hits} match(es) across {nodes_hit} node(s).")

        def _replace_all() -> None:
            needle = find_var.get()
            if not needle:
                result_var.set("Enter text to find.")
                return
            replacement = repl_var.get()
            flags = 0 if case_var.get() else re.IGNORECASE
            pattern = re.compile(re.escape(needle), flags)
            total = 0
            stamp = _now_stamp()
            for node, _num in _walk_nodes(self.doc["sections"]):
                node_hits = 0
                for f in ("title", "summary", "body"):
                    node[f], n = pattern.subn(lambda _m: replacement, node[f])
                    node_hits += n
                if node_hits:
                    node["updated_at"] = stamp
                    total += node_hits
            if total:
                self._refresh_tree()
                if self.selected_path:
                    self._select_path(self.selected_path)
                self._mark_dirty(True)
            result_var.set(f"Replaced {total} occurrence(s).")

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(btns, text="Count Matches", command=_count_matches).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Replace All", style="Accent.TButton", command=_replace_all).pack(side="left", padx=6)
        ttk.Button(btns, text="Close", command=dlg.destroy).pack(side="right")

    # ---------- Callout & Cross-Section Link Helpers ----------

    def _insert_callout(self, key: str, label: str) -> None:
        try:
            start, end = self.body_text.index("sel.first"), self.body_text.index("sel.last")
            selected = self.body_text.get(start, end).strip()
            quoted_lines = "\n".join(f"> {ln}" for ln in selected.splitlines())
            block = f"> [!{key}]\n{quoted_lines}"
            self.body_text.delete(start, end)
            self.body_text.insert(start, block)
        except tk.TclError:
            block = f"\n> [!{key}]\n> {label} details here.\n"
            self.body_text.insert("insert", block)
        self.body_text.focus_set()

    def _insert_section_link_dialog(self) -> None:
        outline = build_slug_outline(self.doc)
        if not outline:
            return

        dlg = tk.Toplevel(self)
        dlg.title("Insert Cross-Section Link")
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("460x380")

        ttk.Label(dlg, text="Pick target section or subsection:").pack(anchor="w", padx=12, pady=(12, 6))
        lb = tk.Listbox(dlg)
        lb.pack(fill="both", expand=True, padx=12)
        for label, slug in outline:
            lb.insert("end", f"{label}  (#{slug})")
        lb.selection_set(0)

        def _confirm() -> None:
            sel = lb.curselection()
            if not sel:
                return
            label, slug = outline[sel[0]]
            clean_label = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*", "", label).strip()
            self.body_text.insert("insert", f"[{clean_label}](#{slug})")
            self.body_text.focus_set()
            dlg.destroy()

        btns = ttk.Frame(dlg)
        btns.pack(fill="x", padx=12, pady=10)
        ttk.Button(btns, text="Insert Link", style="Accent.TButton", command=_confirm).pack(side="right", padx=(6, 0))
        ttk.Button(btns, text="Cancel", command=dlg.destroy).pack(side="right")

    # ---------- Helpers ----------

    def _mark_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        name = self.json_path.name if self.json_path else "unsaved"
        self.status_var.set(f"{name}{' *' if dirty else ''}")

    def _refresh_meta_inputs(self) -> None:
        self._loading = True
        try:
            meta = self.doc["meta"]
            self.title_var.set(meta["title"])
            self.version_var.set(meta["version"])
            self.subtitle_var.set(meta["subtitle"])
            self.md_mode_var.set(meta["markdown_mode"])
            self.theme_var.set(meta.get("theme", "Dark base"))
        finally:
            self._loading = False

    def _on_meta_changed(self, *_args: object) -> None:
        if self._loading:
            return
        meta = self.doc["meta"]
        meta["title"] = self.title_var.get()
        meta["version"] = self.version_var.get()
        meta["subtitle"] = self.subtitle_var.get()
        self._mark_dirty(True)

    def _on_theme_changed(self, _event: object = None) -> None:
        if self._loading:
            return
        self.doc["meta"]["theme"] = self.theme_var.get()
        self._mark_dirty(True)

    def _on_md_mode_toggle(self) -> None:
        self.doc["meta"]["markdown_mode"] = bool(self.md_mode_var.get())
        self._mark_dirty(True)

    def _refresh_tree(self) -> None:
        self._rebuilding_tree = True
        try:
            open_paths: set[str] = set()

            def _collect_open(iid: str) -> None:
                if self.tree.item(iid, "open"):
                    open_paths.add(iid)
                for ch in self.tree.get_children(iid):
                    _collect_open(ch)

            for top in self.tree.get_children(""):
                _collect_open(top)
            first_refresh = len(open_paths) == 0 and len(self.tree.get_children("")) == 0

            for item in self.tree.get_children():
                self.tree.delete(item)

            def _insert_nodes(nodes: list[dict], parent_iid: str, prefix: tuple[int, ...]) -> None:
                for idx, node in enumerate(nodes):
                    path = prefix + (idx,)
                    iid = self._path_to_iid(path)
                    num = self._path_to_num(path)
                    label = f"{num}. {node.get('title') or 'Untitled'}"
                    is_open = True if first_refresh else (iid in open_paths)
                    self.tree.insert(parent_iid, "end", iid=iid, text=label, open=is_open)
                    _insert_nodes(node.get("children", []), iid, path)

            _insert_nodes(self.doc["sections"], "", ())
        finally:
            self._rebuilding_tree = False

    def _select_path(self, path: tuple[int, ...]) -> None:
        node = self._get_node_by_path(path)
        if node is None:
            return
        self.selected_path = path
        iid = self._path_to_iid(path)

        self._loading = True
        self._rebuilding_tree = True
        try:
            for i in range(len(path) - 1):
                anc_iid = self._path_to_iid(path[: i + 1])
                if self.tree.exists(anc_iid):
                    self.tree.item(anc_iid, open=True)
            if self.tree.exists(iid):
                self.tree.selection_set(iid)
                self.tree.see(iid)
            num = self._path_to_num(path)
            if len(path) == 1:
                self.node_kind_var.set(f"Section {num}")
            else:
                parent_node = self._get_node_by_path(path[:-1])
                parent_title = (parent_node or {}).get("title") or "Parent"
                self.node_kind_var.set(f"Subsection {num} (under {parent_title})")
            updated = node.get("updated_at") or "—"
            self.node_mod_var.set(f"Last modified: {updated}")
            self.node_title_var.set(node["title"])
            self.node_summary_var.set(node["summary"])
            self.body_text.delete("1.0", "end")
            self.body_text.insert("1.0", node["body"])
            self.body_text.edit_reset()
            self.body_text.edit_modified(False)
        finally:
            self._rebuilding_tree = False
            self._loading = False

    def _on_tree_select(self, _event: object) -> None:
        if self._loading or self._rebuilding_tree:
            return
        selection = self.tree.selection()
        if not selection:
            return
        path = self._iid_to_path(selection[0])
        if path and path != self.selected_path:
            self._select_path(path)

    def _on_node_field_changed(self, *_args: object) -> None:
        if self._loading:
            return
        node = self._get_node_by_path(self.selected_path)
        if not node:
            return
        node["title"] = self.node_title_var.get()
        node["summary"] = self.node_summary_var.get()
        node["updated_at"] = _now_stamp()
        self.node_mod_var.set(f"Last modified: {node['updated_at']}")
        path = self.selected_path
        self._refresh_tree()
        if path:
            iid = self._path_to_iid(path)
            if self.tree.exists(iid):
                self._rebuilding_tree = True
                self.tree.selection_set(iid)
                self.after_idle(lambda: setattr(self, "_rebuilding_tree", False))
        self._mark_dirty(True)

    def _on_body_modified(self, _event: object) -> None:
        if not self.body_text.edit_modified():
            return
        self.body_text.edit_modified(False)
        if self._loading:
            return
        node = self._get_node_by_path(self.selected_path)
        if node:
            node["body"] = self.body_text.get("1.0", "end-1c")
            node["updated_at"] = _now_stamp()
            self.node_mod_var.set(f"Last modified: {node['updated_at']}")
            self._mark_dirty(True)

    # ---------- Markdown & Image Helpers ----------

    def _insert_snippet(self, text: str) -> None:
        self.body_text.insert("insert", text)
        self.body_text.focus_set()

    def _wrap_selection(self, prefix: str, suffix: str, fallback: str) -> None:
        try:
            start, end = self.body_text.index("sel.first"), self.body_text.index("sel.last")
            selected = self.body_text.get(start, end)
            self.body_text.delete(start, end)
            self.body_text.insert(start, f"{prefix}{selected}{suffix}")
        except tk.TclError:
            self.body_text.insert("insert", f"{prefix}{fallback}{suffix}")
        self.body_text.focus_set()

    def _insert_code_block(self) -> None:
        lang = simpledialog.askstring(
            "Code Block Language",
            "Language (e.g. python, c, bash):",
            initialvalue="python",
            parent=self,
        )
        if lang is None:
            return
        block = f"\n```{lang.strip()}\n\n```\n"
        self.body_text.insert("insert", block)
        self.body_text.focus_set()

    def _insert_table_template(self) -> None:
        tpl = (
            "\n| Column 1 | Column 2 | Column 3 |\n"
            "| :--- | :--- | :--- |\n"
            "| Value A | Value B | Value C |\n"
        )
        self.body_text.insert("insert", tpl)
        self.body_text.focus_set()

    def _on_paste_shortcut(self, _event: object) -> str | None:
        png_bytes = _clipboard_image_png_bytes()
        if not png_bytes:
            return None
        self._store_and_insert_image(png_bytes)
        return "break"

    def _paste_image_action(self) -> None:
        png_bytes = _clipboard_image_png_bytes()
        if not png_bytes:
            messagebox.showinfo(APP_TITLE, "No image found on the clipboard.")
            return
        self._store_and_insert_image(png_bytes)

    def _store_and_insert_image(self, png_bytes: bytes) -> None:
        img_id = f"img_{uuid.uuid4().hex[:8]}"
        self.doc.setdefault("images", {})[img_id] = {
            "mime": "image/png",
            "data_b64": base64.b64encode(png_bytes).decode("ascii"),
        }
        token = f"![screenshot](img:{img_id})"
        self.body_text.insert("insert", token)
        self.body_text.focus_set()
        node = self._get_node_by_path(self.selected_path)
        if node:
            node["body"] = self.body_text.get("1.0", "end-1c")
            node["updated_at"] = _now_stamp()
            self.node_mod_var.set(f"Last modified: {node['updated_at']}")
        self._mark_dirty(True)
        self.status_var.set(f"pasted {img_id} *")

    # ---------- Hierarchy Actions ----------

    def _add_section(self) -> None:
        idx = len(self.doc["sections"])
        self.doc["sections"].append(make_section(title=f"Section {idx + 1}"))
        self._refresh_tree()
        self._select_path((idx,))
        self._mark_dirty(True)

    def _add_child(self) -> None:
        node = self._get_node_by_path(self.selected_path)
        if node is None:
            self._add_section()
            return
        children = node.setdefault("children", [])
        child_idx = len(children)
        new_path = self.selected_path + (child_idx,)
        children.append(make_node(title=f"Subsection {self._path_to_num(new_path)}"))
        self._refresh_tree()
        self._select_path(new_path)
        self._mark_dirty(True)

    def _clone_selected(self) -> None:
        res = self._get_parent_and_index(self.selected_path)
        if not res:
            return
        container, idx = res
        cloned = clone_node_subtree(container[idx])
        insert_at = idx + 1
        container.insert(insert_at, cloned)
        new_path = self.selected_path[:-1] + (insert_at,)
        self._refresh_tree()
        self._select_path(new_path)
        self._mark_dirty(True)

    def _delete_selected(self) -> None:
        res = self._get_parent_and_index(self.selected_path)
        if not res:
            return
        container, idx = res
        if len(self.selected_path) == 1 and len(container) <= 1:
            messagebox.showinfo(APP_TITLE, "Keep at least one section.")
            return
        del container[idx]
        if container:
            new_path = self.selected_path[:-1] + (min(idx, len(container) - 1),)
        elif len(self.selected_path) > 1:
            new_path = self.selected_path[:-1]
        else:
            new_path = (0,)
        self._refresh_tree()
        self._select_path(new_path)
        self._mark_dirty(True)

    def _move_selected(self, delta: int) -> None:
        res = self._get_parent_and_index(self.selected_path)
        if not res:
            return
        container, idx = res
        target = idx + delta
        if not (0 <= target < len(container)):
            return
        container[idx], container[target] = container[target], container[idx]
        new_path = self.selected_path[:-1] + (target,)
        self._refresh_tree()
        self._select_path(new_path)
        self._mark_dirty(True)

    def _promote_to_section(self) -> None:
        if len(self.selected_path) <= 1:
            messagebox.showinfo(APP_TITLE, "Already a top-level section.")
            return
        res = self._get_parent_and_index(self.selected_path)
        if not res:
            return
        container, idx = res
        node = container.pop(idx)
        self.doc["sections"].append(node)
        new_path = (len(self.doc["sections"]) - 1,)
        self._refresh_tree()
        self._select_path(new_path)
        self._mark_dirty(True)

    def _move_node_dialog(self) -> None:
        if not self.selected_path:
            return
        src_res = self._get_parent_and_index(self.selected_path)
        if not src_res:
            return

        candidates = [
            (p, lbl)
            for p, lbl in self._collect_all_paths()
            if p != self.selected_path and not (len(p) > len(self.selected_path) and p[: len(self.selected_path)] == self.selected_path)
        ]
        if not candidates:
            messagebox.showinfo(APP_TITLE, "No valid target parent available.")
            return

        dlg = tk.Toplevel(self)
        dlg.title("Move Node Under Parent")
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("440x340")

        ttk.Label(dlg, text="Choose target parent section or subsection:").pack(anchor="w", padx=12, pady=(12, 6))
        lb = tk.Listbox(dlg)
        lb.pack(fill="both", expand=True, padx=12)
        for _p, lbl in candidates:
            lb.insert("end", lbl)
        lb.selection_set(0)

        def _confirm() -> None:
            sel = lb.curselection()
            if not sel:
                return
            dst_path = candidates[sel[0]][0]
            container, idx = src_res
            node = container.pop(idx)
            dst_node = self._get_node_by_path(dst_path)
            if dst_node is None:
                container.insert(idx, node)
                return
            dst_children = dst_node.setdefault("children", [])
            dst_children.append(node)
            new_path = dst_path + (len(dst_children) - 1,)
            dlg.destroy()
            self._refresh_tree()
            self._select_path(new_path)
            self._mark_dirty(True)

        btns = ttk.Frame(dlg)
        btns.pack(fill="x", padx=12, pady=10)
        ttk.Button(btns, text="Move", style="Accent.TButton", command=_confirm).pack(side="right", padx=(6, 0))
        ttk.Button(btns, text="Cancel", command=dlg.destroy).pack(side="right")

    # ---------- File I/O ----------

    def _confirm_discard_if_dirty(self) -> bool:
        if not self.dirty:
            return True
        res = messagebox.askyesnocancel(APP_TITLE, "Save changes before continuing?")
        if res is None:
            return False
        return self._save_json() if res else True

    def _new_doc(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        self.doc = normalize_doc(copy.deepcopy(DEFAULT_DOC))
        self.json_path = None
        self._refresh_meta_inputs()
        self._refresh_tree()
        if self.doc["sections"]:
            self._select_path((0,))
        self._mark_dirty(False)

    def _load_json_from_path(self, path: Path) -> None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.doc = normalize_doc(raw)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Failed to load JSON:\n{exc}")
            return
        self.json_path = path
        self._record_recent_json(path)
        self._refresh_meta_inputs()
        self._refresh_tree()
        if self.doc["sections"]:
            self._select_path((0,))
        self._mark_dirty(False)

    def _open_json(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        initial_dir = str(self.json_path.parent) if self.json_path else None
        path_str = filedialog.askopenfilename(
            initialdir=initial_dir,
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not path_str:
            return
        self._load_json_from_path(Path(path_str))

    def _write_json_atomic(self, path: Path) -> None:
        self.doc["meta"]["updated_at"] = _now_stamp()
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.doc, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def _save_json(self) -> bool:
        if self.json_path is None:
            return self._save_json_as()
        try:
            self._write_json_atomic(self.json_path)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Save failed:\n{exc}")
            return False
        self._record_recent_json(self.json_path)
        self._mark_dirty(False)
        return True

    def _save_json_as(self) -> bool:
        initial_dir = str(self.json_path.parent) if self.json_path else None
        path_str = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
        )
        if not path_str:
            return False
        self.json_path = Path(path_str)
        return self._save_json()

    def _export_html(self) -> None:
        default_name = (self.json_path.stem if self.json_path else "documentation") + ".html"
        path_str = filedialog.asksaveasfilename(
            initialfile=default_name,
            defaultextension=".html",
            filetypes=[("HTML files", "*.html")],
        )
        if not path_str:
            return
        try:
            html_out = build_standalone_html(self.doc)
            Path(path_str).write_text(html_out, encoding="utf-8")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Export failed:\n{exc}")
            return
        messagebox.showinfo(APP_TITLE, f"Exported HTML to:\n{path_str}")

    def _on_close(self) -> None:
        if self._confirm_discard_if_dirty():
            if self.json_path is not None:
                self._record_recent_json(self.json_path)
            if self._autosave_after_id is not None:
                try:
                    self.after_cancel(self._autosave_after_id)
                except Exception:
                    pass
            self.destroy()


if __name__ == "__main__":
    DocManagerApp().mainloop()
