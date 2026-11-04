"""Sync public Credly badges into the portfolio.

Fetches the public badge list from Credly, downloads each badge image into
assets/credly/, writes data/credentials.json and regenerates the static badge
cards in index.html (between the credly:start / credly:end markers).

Only the Python standard library is used, so it runs on any GitHub runner.
"""

from __future__ import annotations

import html
import json
import mimetypes
import os
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
DATA_FILE = ROOT / "data" / "credentials.json"
OVERRIDES_FILE = ROOT / "data" / "credentials-overrides.json"
IMAGE_DIR = ROOT / "assets" / "credly"

CREDLY_USER = os.environ.get("CREDLY_USER", "guilherme-lossio")
ENDPOINT = f"https://www.credly.com/users/{CREDLY_USER}/badges.json"

START_MARKER = "<!-- credly:start -->"
END_MARKER = "<!-- credly:end -->"
CARD_INDENT = " " * 14
USER_AGENT = "portfolio-credential-sync (+https://github.com/GuilhermeLossio)"


def fetch(url: str, accept: str = "*/*") -> tuple[bytes, str]:
    request = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(), response.headers.get_content_type()


def fetch_badges() -> list[dict]:
    badges: list[dict] = []
    url: str | None = ENDPOINT
    while url:
        body, _ = fetch(url, accept="application/json")
        payload = json.loads(body)
        badges.extend(payload.get("data", []))
        url = (payload.get("metadata") or {}).get("next_page_url")
    return [
        badge
        for badge in badges
        if badge.get("public", True) and badge.get("state") == "accepted"
    ]


def load_overrides() -> dict:
    if OVERRIDES_FILE.exists():
        return json.loads(OVERRIDES_FILE.read_text(encoding="utf-8"))
    return {}


def issuer_name(badge: dict, aliases: dict[str, str]) -> str:
    entities = (badge.get("issuer") or {}).get("entities") or []
    primary = next((e for e in entities if e.get("primary")), None) or (
        entities[0] if entities else None
    )
    name = ((primary or {}).get("entity") or {}).get("name") or "Credly"
    return aliases.get(name, name)


def image_extension(body: bytes, content_type: str) -> str:
    # Credly sometimes serves badges as application/octet-stream, so sniff first.
    signatures = {
        b"\x89PNG": ".png",
        b"\xff\xd8\xff": ".jpg",
        b"GIF8": ".gif",
        b"<svg": ".svg",
        b"<?xml": ".svg",
    }
    for magic, extension in signatures.items():
        if body.startswith(magic):
            return extension
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return ".webp"
    guessed = mimetypes.guess_extension(content_type)
    return guessed if guessed and guessed != ".bin" else ".png"


def download_image(badge: dict) -> str:
    """Download the badge image once and return its site-relative path."""
    existing = sorted(IMAGE_DIR.glob(f"{badge['id']}.*"))
    if existing:
        return existing[0].relative_to(ROOT).as_posix()

    url = badge.get("image_url") or (badge.get("badge_template") or {}).get(
        "image_url"
    )
    if not url:
        return ""

    body, content_type = fetch(url, accept="image/*")
    extension = image_extension(body, content_type)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    target = IMAGE_DIR / f"{badge['id']}{extension}"
    target.write_bytes(body)
    return target.relative_to(ROOT).as_posix()


def format_issued(value: str | None) -> str:
    if not value:
        return "Issued date available on Credly"
    try:
        issued = date.fromisoformat(value)
    except ValueError:
        return f"Issued {value}"
    return f"Issued {issued.strftime('%b')} {issued.day}, {issued.year}"


def to_credential(badge: dict, overrides: dict) -> dict:
    template = badge.get("badge_template") or {}
    extra = (overrides.get("badges") or {}).get(badge["id"], {})
    return {
        "id": badge["id"],
        "name": extra.get("name") or template.get("name") or "Verified credential",
        "issuer": issuer_name(badge, overrides.get("issuers") or {}),
        "issued_at": badge.get("issued_at_date"),
        "expires_at": badge.get("expires_at_date"),
        "note": extra.get("note"),
        "image": download_image(badge),
        "url": f"https://www.credly.com/badges/{badge['id']}",
    }


def render_card(credential: dict) -> str:
    e = lambda value: html.escape(str(value or ""), quote=True)  # noqa: E731
    issued = format_issued(credential["issued_at"])
    if credential.get("note"):
        issued = f"{issued} · {credential['note']}"
    card = f"""<article class="badge-card reveal">
  <a
    class="badge-image-link"
    href="{e(credential['url'])}"
    target="_blank"
    rel="noreferrer"
    aria-label="Verify {e(credential['name'])} on Credly"
  >
    <img
      src="{e(credential['image'])}"
      alt="{e(credential['name'])} badge"
      loading="lazy"
      width="132"
      height="132"
    />
  </a>
  <div>
    <span class="tag">{e(credential['issuer'])}</span>
    <h3>{e(credential['name'])}</h3>
    <p>{e(issued)}</p>
    <a
      class="text-link"
      href="{e(credential['url'])}"
      target="_blank"
      rel="noreferrer"
    >
      Verify credential
    </a>
  </div>
</article>"""
    return "\n".join(CARD_INDENT + line for line in card.splitlines())


def update_index(credentials: list[dict]) -> None:
    page = INDEX.read_text(encoding="utf-8")
    if START_MARKER not in page or END_MARKER not in page:
        sys.exit(f"Markers {START_MARKER} / {END_MARKER} not found in index.html")

    cards = "\n\n".join(render_card(c) for c in credentials)
    block = f"{START_MARKER}\n{cards}\n{CARD_INDENT}{END_MARKER}"
    page = re.sub(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        lambda _: block,
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r"(<strong data-credly-count>)\d+(</strong>)",
        lambda m: f"{m.group(1)}{len(credentials)}{m.group(2)}",
        page,
        count=1,
    )
    INDEX.write_text(page, encoding="utf-8", newline="\n")


def main() -> None:
    overrides = load_overrides()
    credentials = [to_credential(b, overrides) for b in fetch_badges()]
    credentials.sort(key=lambda c: c["issued_at"] or "", reverse=True)

    if not credentials:
        sys.exit("Credly returned no public badges; refusing to empty the page.")

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(
        json.dumps(credentials, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    update_index(credentials)
    print(f"Synced {len(credentials)} credentials from Credly.")


if __name__ == "__main__":
    main()
