"""The privacy page, at /privacy on both servers, readable without signing in.

It is written from what the code does, and names the services this copy really uses. Change it together with the code:
what is stored is in schema.py, what reaches an AI in prompts.py and documents.py, and what is cleared in main._tidy.
"""

from __future__ import annotations

import html
import os
import re
from typing import Any

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from .config import settings

UPDATED = "2 January 2027"
router = APIRouter()

_STYLE = """
:root { color-scheme: light; --ink: #1b0c0f; --soft: #64505a; --red: #8a0b1f; --tint: #fbe7e4; }
* { box-sizing: border-box; }
body { margin: 0; color: var(--ink); background: #fff; font: 400 18px/1.6 'Familjen Grotesk', 'Helvetica Neue', Arial, sans-serif; }
header { padding: 56px 24px 48px; color: #fff; background: linear-gradient(100deg, #1b0206, #7d0a1c 45%, #a81d30 70%, #4a0410); }
header > *, main { max-width: 720px; margin-inline: auto; }
header a { color: #fff; font-weight: 600; text-decoration: none; }
h1 { margin: 28px auto 8px; font-size: clamp(34px, 6vw, 52px); line-height: 1.08; letter-spacing: -0.02em; }
header p { margin-block: 0; color: #ffe1dd; }
main { padding: 16px 24px 80px; }
h2 { margin: 44px 0 10px; font-size: 26px; line-height: 1.2; }
ul { padding-left: 1.1em; } li { margin: 8px 0; } li::marker { color: var(--red); }
main a { color: var(--red); }
.short { margin-top: 32px; padding: 20px 26px; border-radius: 24px; background: var(--tint); }
.short h2 { margin-top: 0; }
a:focus-visible { outline: 3px solid #b4152d; outline-offset: 3px; }
"""


def _link(url: str, text: str) -> str:
    return f'<a href="{url}" rel="noreferrer">{text}</a>'


def _ai() -> tuple[str, str]:
    """(who the AI company is, what it does with the text)"""
    if settings.llm_provider == "ollama":
        return "", "The AI runs on the same computer as Lectern, so this text isn't sent to an AI company."
    if settings.llm_provider == "openai":
        return "OpenAI", f"OpenAI handles it under its own {_link('https://openai.com/policies/', 'terms and policies')}."
    return "Google (Gemini)", (
        "If this copy of Lectern uses a free Gemini key, Google may use the text to improve its products, and people at Google may read it. "
        f"See {_link('https://ai.google.dev/gemini-api/terms', 'the Gemini API terms')}. So never upload or type anything confidential, or anything about a student."
    )


def _hosts() -> str:
    named = []
    if os.getenv("RENDER"):
        named.append(f"{_link('https://render.com/privacy', 'Render')}, which runs the website")
    if "neon.tech" in settings.database_url:
        named.append(f"{_link('https://neon.com/privacy-policy', 'Neon')}, which keeps the database")
    if not named:
        return "The company that hosts this copy of Lectern, if it runs on a rented server"
    return " and ".join(named)


def _contact() -> str:
    given = settings.privacy_contact
    if not given:
        return "Ask the person who gave you access to this copy of Lectern. They run it and are responsible for your data."
    safe = html.escape(given)
    if re.fullmatch(r"[^@\s\"'<>]+@[^@\s\"'<>]+\.[^@\s\"'<>]+", given):
        safe = f'<a href="mailto:{safe}">{safe}</a>'
    return f"Write to {safe}. That is the person who runs this copy of Lectern and is responsible for your data."


def _page() -> str:
    company, does = _ai()
    web = "Wikipedia, Wikimedia Commons, OpenStax, OpenAlex, ERIC, MDN, YouTube, Google Books and Open Library" + (", and Tavily" if settings.tavily_api_key else "")
    sections: list[tuple[str, list[str]]] = [
        ("What we store about teachers", [
            "<b>From Google when you sign in:</b> your name, email address, profile picture address and Google account number. Lectern can't see your Gmail, Drive, contacts or anything else, and never receives your password.",
            "<b>What you make:</b> lessons and their earlier versions, slides, worksheets, notes, quizzes, courses, classes and their names.",
            "<b>What you upload:</b> the text of your files, page by page. The original file isn't kept.",
            "<b>To keep you signed in:</b> one cookie, which lasts up to 30 days. Lectern stores only a scrambled form of it. Some display choices, such as which material you usually make, stay in your own browser.",
        ]),
        ("What we store about students", [
            "Students need no account, and Lectern never asks for a student's name, email or age.",
            "<b>Answers on a phone</b> are stored with a random number the phone made up, so that each phone counts once. Nobody can tell from it who answered.",
            "<b>Answers on paper</b> are stored with the number printed on the sheet.",
            "<b>Photos of answer sheets</b> are read in memory and not kept. If a mark is unclear, a small picture of that one row of circles is kept for the teacher to decide, and is deleted after 24 hours, or when the site next wakes up if it was asleep.",
            "Students' answers are never sent to an AI company one by one. If a teacher asks for help with a common mistake, only class totals are used, such as “9 of 24 chose B”.",
        ]),
        ("What we use it for", [
            "Only to run Lectern: to sign you in, keep your work apart from other teachers' work, make and check your material, and show you results.",
            "No advertising, no tracking and no analytics. Your data is never sold.",
        ]),
        ("Who else receives something", [
            (f"<b>{company}:</b> the topic and instructions you type, the lesson text, and the text of files you upload, so that the AI can write, check and search. {does}" if company else does),
            f"<b>Libraries and search services:</b> {web} receive search words about the topic. They don't receive your name or email.",
            f"<b>Hosting:</b> {_hosts()}. Like any host, it can see technical details such as your internet address, and may keep them in its logs for a while. Its servers may be in another country than yours.",
            "<b>Your browser</b> loads some lesson pictures directly from Wikimedia, and your profile picture from Google.",
            "Nobody else, unless the law requires it.",
        ]),
        ("How long it is kept", [
            "Your work stays until you delete it. Deleting a lesson also deletes its quizzes, answers and material.",
            "Answers from the AI are remembered for up to a week, so that the same question isn't asked twice.",
            "<b>To delete everything,</b> open the menu with your picture and choose <b>Delete my account</b>. Your profile, lessons, classes, courses, files and results are removed from Lectern at once. Copies in the host's backups, or in backups made by the person who runs this site, can last longer.",
            f"You can also remove Lectern from {_link('https://myaccount.google.com/connections', 'your Google account')}.",
        ]),
        ("Your choices", [
            "You can see and change your material in Lectern at any time, and download it as PDF, Word, PowerPoint or plain text.",
            "Depending on where you live, you may have the right to see, correct, delete or receive a copy of your data, to object to its use, and to complain to your data protection authority.",
        ]),
        ("Security", [
            "Each teacher can open only their own work. On the web, the connection is encrypted. No system is perfectly safe, so please don't store anything secret here.",
        ]),
    ]
    body = "".join(f"<h2>{title}</h2><ul>{''.join(f'<li>{item}</li>' for item in items)}</ul>" for title, items in sections)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Privacy policy | Lectern</title><meta name="description" content="What Lectern stores, why, who else receives it and how to delete it.">
<style>{_STYLE}</style></head><body>
<header><p><a href="/">Lectern</a></p><h1>Privacy policy</h1><p>Last updated {UPDATED}</p></header>
<main><div class="short"><h2>In short</h2><ul>
<li>Lectern helps teachers make lessons and see what their class misunderstood.</li>
<li>Teachers sign in with Google. Students stay anonymous.</li>
<li>{"What you type and upload is sent to " + company + " so that the AI can work." if company else "What you type and upload stays on the computer that runs Lectern, except for search words."}</li>
<li>No ads, no tracking, nothing sold. You can delete everything yourself.</li></ul></div>
{body}
<h2>Changes and questions</h2><p>If this page changes, the date at the top changes too. {_contact()}</p>
</main></body></html>"""


@router.api_route("/privacy", methods=["GET", "HEAD"], include_in_schema=False)
def page() -> HTMLResponse:
    headers: dict[str, Any] = {"Cache-Control": "no-cache", "Referrer-Policy": "no-referrer"}
    return HTMLResponse(_page(), headers=headers)
