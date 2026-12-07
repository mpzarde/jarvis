"""`imap` mail provider: IMAP to read and move, SMTP to send. Gmail, iCloud, others.

Options (provider or linked account):
    host, port=993          IMAP server
    user, password          password is a keychain:/env: reference (app password)
    smtp_host, smtp_port    defaults: host with imap->smtp, 465 (SSL) or 587 (STARTTLS)
    inbox = "INBOX"
    archive, junk           folders to move into, e.g. "[Gmail]/All Mail", "[Gmail]/Spam"
    destinations            { me = "you@example.com" }: the only addresses `send` reaches
    drafts, sent            folders for replies; found from SPECIAL-USE flags if unset
    replies = "draft"       "draft": replies are always drafts; "send_known": a reply to
                            someone you've written to before may be sent (act mode only)
    sent_copy               save sent replies to the Sent folder (Gmail does it itself)
    max_items = 200         newest messages considered per gather
    max_fetch_bytes = 262144  larger messages are listed from headers only

Reading never changes anything: it uses BODY.PEEK, so messages stay unread.
Moving labels the message "jarvis" first (Gmail label or IMAP keyword) so Jarvis's
moves can be found and undone. Nothing is ever deleted or expunged.

Replies go to the original's Reply-To or From, never to an address the agent
picks, and become drafts unless every check for sending passes.

Item ids are "<uidvalidity>.<uid>" so a stale id can never hit the wrong message.
"""

from __future__ import annotations

import imaplib
import re
import smtplib
import time
from contextlib import contextmanager, suppress
from datetime import datetime, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage, Message
from email.utils import formataddr, formatdate, getaddresses, make_msgid, parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any

from ..categories import ProviderError, Replier, Sender, Source
from ..contract import Field, Preset
from ..items import Item
from ..registry import provider_type

LABEL = "jarvis"
SNIPPET_CHARS = 400
READ_CHARS = 20_000
BATCH = 50

# ----- pure parsing helpers (unit-tested without a server) -------------------


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "head"}
    BREAK = {"br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "table"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_invite(ics: str) -> dict[str, str]:
    """The few fields of a text/calendar invite the brief needs."""
    lines: list[str] = []
    for raw in ics.splitlines():
        if raw[:1] in (" ", "\t") and lines:  # RFC 5545 line folding
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    wanted = {"METHOD", "SUMMARY", "DTSTART", "DTEND", "LOCATION", "ORGANIZER"}
    out: dict[str, str] = {}
    in_event = False
    for line in lines:
        if line == "BEGIN:VEVENT":
            in_event = True
            continue
        name, sep, value = line.partition(":")
        if not sep:
            continue
        key = name.split(";", 1)[0].upper()
        if key in wanted and (in_event or key == "METHOD") and key.lower() not in out:
            if key == "ORGANIZER":
                value = value.removeprefix("mailto:").removeprefix("MAILTO:")
            out[key.lower()] = value.replace("\\,", ",").replace("\\n", " ").strip()
    return out


def _part_text(part: Message) -> str:
    try:
        return part.get_content()
    except (LookupError, ValueError):
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace")


def parse_message(raw: bytes) -> dict[str, Any]:
    """Headers, text body, invite and attachments of one RFC 822 message."""
    msg = message_from_bytes(raw, policy=policy.default)
    text = ""
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is not None:
        content = _part_text(body)
        text = html_to_text(content) if body.get_content_subtype() == "html" else content
    invite: dict[str, str] = {}
    attachments = []
    for part in msg.walk():
        if part.get_content_type() == "text/calendar" and not invite:
            invite = parse_invite(_part_text(part))
        elif part.get_content_disposition() == "attachment":
            attachments.append(
                {
                    "name": part.get_filename() or "",
                    "type": part.get_content_type(),
                }
            )
    bulk = bool(
        msg.get("List-Unsubscribe")
        or msg.get("List-Id")
        or str(msg.get("Precedence", "")).lower() in ("bulk", "list", "junk")
        or str(msg.get("Auto-Submitted", "no")).lower() not in ("", "no")
    )
    date = None
    if msg.get("Date"):
        with suppress(TypeError, ValueError):
            date = parsedate_to_datetime(str(msg["Date"])).isoformat()
    return {
        "from": str(msg.get("From", "")),
        "to": str(msg.get("To", "")),
        "cc": str(msg.get("Cc", "")),
        "subject": str(msg.get("Subject", "")),
        "date": date,
        "message_id": str(msg.get("Message-ID", "")),
        "text": text.strip(),
        "invite": invite,
        "attachments": attachments,
        "bulk": bulk,
    }


_UID = re.compile(rb"UID (\d+)")
_FLAGS = re.compile(rb"FLAGS \(([^)]*)\)")
_DATE = re.compile(rb'INTERNALDATE "([^"]+)"')
_SIZE = re.compile(rb"RFC822\.SIZE (\d+)")


def parse_fetch(data: list[Any]) -> list[dict[str, Any]]:
    """Turn imaplib FETCH output into records: uid, flags, internaldate, size, literal."""
    records: list[dict[str, Any]] = []
    for element in data:
        if isinstance(element, tuple):
            records.append({"meta": element[0], "literal": element[1]})
        elif isinstance(element, bytes) and records:
            records[-1]["meta"] += element  # e.g. FLAGS sent after the literal
    out = []
    for rec in records:
        meta = rec["meta"]
        uid = _UID.search(meta)
        if not uid:
            continue
        flags = _FLAGS.search(meta)
        date = _DATE.search(meta)
        size = _SIZE.search(meta)
        out.append(
            {
                "uid": uid.group(1).decode(),
                "flags": flags.group(1).decode().split() if flags else [],
                "internaldate": (
                    datetime.strptime(date.group(1).decode(), "%d-%b-%Y %H:%M:%S %z")
                    if date
                    else None
                ),
                "size": int(size.group(1)) if size else 0,
                "literal": rec["literal"],
            }
        )
    return out


_LIST = re.compile(rb'^\((?P<flags>[^)]*)\) (?P<delim>"(?:[^"\\]|\\.)*"|NIL) (?P<name>.+)$')


def parse_list(lines: list[Any]) -> list[dict[str, Any]]:
    """Folders from an IMAP LIST response: name and flags (incl. SPECIAL-USE)."""
    folders = []
    for line in lines:
        if isinstance(line, tuple):  # name sent as a literal
            line = line[0].rsplit(b" ", 1)[0] + b" " + b'"' + line[1] + b'"'
        if not isinstance(line, bytes):
            continue
        match = _LIST.match(line.strip())
        if not match:
            continue
        name = match.group("name").decode("utf-8", errors="replace").strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        flags = match.group("flags").decode().split()
        folders.append({"name": name, "flags": flags})
    return folders


def suggest_folders(folders: list[dict[str, Any]]) -> dict[str, str]:
    """Pick archive and junk folders: SPECIAL-USE flags first, then common names."""

    def by_flag(*wanted: str) -> str | None:
        for flag in wanted:
            for f in folders:
                if flag.lower() in (x.lower() for x in f["flags"]):
                    return f["name"]
        return None

    def by_name(*names: str) -> str | None:
        lowered = {f["name"].lower(): f["name"] for f in folders}
        for n in names:
            if n.lower() in lowered:
                return lowered[n.lower()]
        return None

    out = {}
    archive = by_flag("\\Archive", "\\All") or by_name("Archive", "Archives")
    junk = by_flag("\\Junk") or by_name("Junk", "Spam", "Junk E-mail", "Junk Email", "Bulk Mail")
    drafts = by_flag("\\Drafts") or by_name("Drafts", "[Gmail]/Drafts", "Draft")
    sent = by_flag("\\Sent") or by_name("Sent", "Sent Messages", "Sent Items", "Sent Mail")
    for key, value in (("archive", archive), ("junk", junk), ("drafts", drafts), ("sent", sent)):
        if value:
            out[key] = value
    return out


QUOTE_CHARS = 4000
_AUTOMATED = re.compile(r"^(no-?reply|do-?not-?reply|mailer-daemon|notifications?|bounce)", re.I)


def build_reply(raw: bytes, body: str, from_addr: str) -> tuple[EmailMessage, dict[str, Any]]:
    """A reply to one message, and facts for deciding whether it may be sent.

    The recipient is the original's Reply-To, else its From: only that one
    address, no reply-all. The subject gets "Re:", the threading headers are set
    and the original is quoted below the new text.
    """
    original = message_from_bytes(raw, policy=policy.default)
    senders = [a for _, a in getaddresses([str(original.get("From", ""))]) if "@" in a]
    reply_to = [(n, a) for n, a in getaddresses([str(original.get("Reply-To", ""))]) if "@" in a]
    named = (
        reply_to[:1]
        or [(n, a) for n, a in getaddresses([str(original.get("From", ""))]) if "@" in a][:1]
    )
    if not named:
        raise ProviderError("the message has no sender address to reply to")
    name, address = named[0]

    subject = str(original.get("Subject", "")).strip()
    if not re.match(r"(?i)re\s*:", subject):
        subject = f"Re: {subject}" if subject else "Re:"
    parsed = parse_message(raw)
    quoted = "\n".join(
        f"> {line}" if line else ">" for line in parsed["text"][:QUOTE_CHARS].splitlines()
    )
    intro = f"On {original.get('Date', 'an earlier date')}, {original.get('From', address)} wrote:"

    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = formataddr((name, address))
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=from_addr.partition("@")[2] or None)
    message_id = str(original.get("Message-ID", "")).strip()
    if message_id:
        msg["In-Reply-To"] = message_id
        references = f"{original.get('References', '')} {message_id}".split()
        msg["References"] = " ".join(references[-20:])
    msg["X-Jarvis"] = "reply"
    msg.set_content(f"{body.rstrip()}\n\n{intro}\n{quoted}\n")

    facts = {
        "to": address,
        "subject": subject,
        "reply_to_differs": bool(reply_to) and address.lower() not in {a.lower() for a in senders},
        "automated": parsed["bulk"] or bool(_AUTOMATED.match(address.partition("@")[0])),
    }
    return msg, facts


def quote_mailbox(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


# ----- the provider ----------------------------------------------------------


@provider_type("imap", categories={"mail"})
class ImapMail(Source, Sender, Replier):
    """Mail over IMAP (read, archive, junk) and SMTP (send). Gmail, iCloud, Fastmail, any IMAP host."""

    actions = ("archive", "junk")
    fields = (
        Field("host", "IMAP server", required=True, example="imap.gmail.com"),
        Field("port", "IMAP port (TLS)", kind="int", default=993),
        Field("user", "Login, usually the email address", required=True, example="you@gmail.com"),
        Field(
            "password",
            "App password (never the main account password)",
            kind="secret",
            required=True,
        ),
        Field(
            "smtp_host",
            "SMTP server; default: host with imap replaced by smtp",
            example="smtp.gmail.com",
        ),
        Field("smtp_port", "SMTP port: 465 (TLS) or 587 (STARTTLS)", kind="int", default=465),
        Field("inbox", "Folder to read", default="INBOX"),
        Field("archive", "Folder 'archive' moves mail to; found by discover", example="Archive"),
        Field("junk", "Folder 'junk' moves mail to; found by discover", example="Junk"),
        Field(
            "destinations",
            "Named addresses deliver may send to (the only ones it can reach)",
            kind="map",
            example={"me": "you@example.com"},
        ),
        Field("drafts", "Folder replies are drafted in; found if unset", example="Drafts"),
        Field("sent", "Sent folder, to check who you've written to; found if unset"),
        Field(
            "replies",
            "draft: replies are always drafts. send_known: a reply to someone you've "
            "written to before is sent (act mode, never in unattended runs)",
            kind="choice",
            choices=("draft", "send_known"),
            default="draft",
        ),
        Field(
            "sent_copy",
            "Save sent replies in the Sent folder (the Gmail preset turns this off: Gmail does it)",
            kind="bool",
            default=True,
        ),
        Field("max_items", "Newest messages considered per gather", kind="int", default=200),
        Field(
            "max_fetch_bytes",
            "Larger messages are listed from headers only",
            kind="int",
            default=262_144,
        ),
    )
    presets = (
        Preset(
            "gmail",
            "Gmail / Google Workspace",
            {
                "host": "imap.gmail.com",
                "archive": "[Gmail]/All Mail",
                "junk": "[Gmail]/Spam",
                "drafts": "[Gmail]/Drafts",
                "sent": "[Gmail]/Sent Mail",
                "sent_copy": False,
            },
            "Gmail app password: turn on 2-Step Verification, then create one at "
            "https://myaccount.google.com/apppasswords",
        ),
        Preset(
            "icloud",
            "iCloud Mail",
            {
                "host": "imap.mail.me.com",
                "smtp_port": 587,
                "archive": "Archive",
                "junk": "Junk",
                "drafts": "Drafts",
                "sent": "Sent Messages",
            },
            "iCloud app-specific password: https://account.apple.com -> Sign-In and Security "
            "-> App-Specific Passwords",
        ),
        Preset(
            "fastmail",
            "Fastmail",
            {
                "host": "imap.fastmail.com",
                "smtp_host": "smtp.fastmail.com",
                "archive": "Archive",
                "junk": "Spam",
                "drafts": "Drafts",
                "sent": "Sent",
            },
            "Fastmail app password: Settings -> Privacy & Security -> Manage app passwords",
        ),
        Preset(
            "other",
            "Any IMAP server; run discover to find its folders",
            {},
            "An app password if the provider offers them",
        ),
    )

    @property
    def is_gmail(self) -> bool:
        return str(self.option("host", "")).endswith(("gmail.com", "googlemail.com"))

    @contextmanager
    def _imap(self):
        host = self.require("host")
        user = self.require("user")
        password = self.secret("password")  # fail before touching the network
        try:
            conn = imaplib.IMAP4_SSL(host, int(self.option("port", 993)), timeout=30)
        except OSError as exc:
            raise ProviderError(f"{self.name}: cannot reach {host}: {exc}") from None
        try:
            try:
                conn.login(user, password)
            except imaplib.IMAP4.error as exc:
                raise ProviderError(f"{self.name}: login failed ({exc})") from None
            yield conn
        finally:
            with suppress(Exception):
                conn.logout()

    def _select(self, conn, readonly: bool) -> str:
        inbox = self.option("inbox", "INBOX")
        typ, _ = conn.select(quote_mailbox(inbox), readonly=readonly)
        if typ != "OK":
            raise ProviderError(f"{self.name}: cannot open {inbox}")
        typ, data = conn.status(quote_mailbox(inbox), "(UIDVALIDITY)")
        match = re.search(rb"UIDVALIDITY (\d+)", data[0] or b"") if typ == "OK" else None
        if not match:
            raise ProviderError(f"{self.name}: server did not report UIDVALIDITY")
        return match.group(1).decode()

    def _uid(self, item_id: str, validity: str) -> str:
        found_validity, sep, uid = item_id.partition(".")
        if not sep or not uid.isdigit():
            raise ProviderError(f"{self.name}: bad id {item_id!r}")
        if found_validity != validity:
            raise ProviderError(
                f"{self.name}: id {item_id!r} is stale (mailbox changed); gather again"
            )
        return uid

    def discover(self) -> dict[str, Any]:
        with self._imap() as conn:
            typ, data = conn.list()
            if typ != "OK":
                raise ProviderError(f"{self.name}: cannot list folders")
        folders = parse_list(data)
        return {
            "suggest": suggest_folders(folders),
            "info": {"folders": [f["name"] for f in folders]},
        }

    def check(self) -> str:
        with self._imap() as conn:
            self._select(conn, readonly=True)
            typ, data = conn.uid("SEARCH", None, "ALL")
            count = len(data[0].split()) if typ == "OK" and data and data[0] else 0
        return f"ok ({count} in inbox)"

    def list(self, since: datetime, until: datetime) -> list[Item]:
        max_items = int(self.option("max_items", 200))
        max_bytes = int(self.option("max_fetch_bytes", 262_144))
        # IMAP SINCE has day granularity; filter precisely on INTERNALDATE below.
        day = (since - timedelta(days=1)).strftime("%d-%b-%Y")
        items: list[Item] = []
        with self._imap() as conn:
            validity = self._select(conn, readonly=True)
            typ, data = conn.uid("SEARCH", None, "SINCE", day)
            if typ != "OK":
                raise ProviderError(f"{self.name}: search failed")
            uids = (data[0] or b"").decode().split()[-max_items:]
            heads: list[dict[str, Any]] = []
            for i in range(0, len(uids), BATCH):
                batch = ",".join(uids[i : i + BATCH])
                typ, data = conn.uid("FETCH", batch, "(UID FLAGS INTERNALDATE RFC822.SIZE)")
                if typ == "OK":
                    heads += [{**r, "literal": None} for r in parse_fetch(_as_records(data))]
            heads = [
                h for h in heads if h["internaldate"] is None or since <= h["internaldate"] <= until
            ]
            for head in heads:
                part = "BODY.PEEK[]" if head["size"] <= max_bytes else "BODY.PEEK[HEADER]"
                typ, data = conn.uid("FETCH", head["uid"], f"(UID {part})")
                if typ != "OK":
                    continue
                fetched = parse_fetch(data)
                if not fetched:
                    continue
                parsed = parse_message(fetched[0]["literal"] or b"")
                items.append(self._item(validity, head, parsed, partial=part.endswith("HEADER]")))
        return items

    def _item(
        self, validity: str, head: dict[str, Any], parsed: dict[str, Any], partial: bool
    ) -> Item:
        meta: dict[str, Any] = {"unread": "\\Seen" not in head["flags"]}
        if "\\Flagged" in head["flags"]:
            meta["flagged"] = True
        if parsed["bulk"]:
            meta["bulk"] = True
        if parsed["invite"]:
            meta["invite"] = parsed["invite"]
        if parsed["attachments"]:
            meta["attachments"] = [a["name"] for a in parsed["attachments"]]
        if partial:
            meta["large"] = True
        received = head["internaldate"].isoformat() if head["internaldate"] else parsed["date"]
        return Item(
            category=self.category,
            provider=self.name,
            id=f"{validity}.{head['uid']}",
            title=parsed["subject"],
            sender=parsed["from"],
            date=received,
            snippet=_squash(parsed["text"])[:SNIPPET_CHARS] or None,
            actions=list(self.actions),
            meta=meta,
        )

    def read(self, item_id: str) -> dict[str, Any]:
        with self._imap() as conn:
            validity = self._select(conn, readonly=True)
            uid = self._uid(item_id, validity)
            typ, data = conn.uid("FETCH", uid, "(UID FLAGS BODY.PEEK[])")
            fetched = parse_fetch(data) if typ == "OK" else []
            if not fetched or fetched[0]["literal"] is None:
                raise ProviderError(
                    f"no message {item_id!r} in the inbox: it was moved, or its id changed "
                    "(e.g. restored from Trash); gather again for current ids"
                )
        parsed = parse_message(fetched[0]["literal"])
        text = parsed.pop("text")
        parsed["text"] = text[:READ_CHARS]
        if len(text) > READ_CHARS:
            parsed["truncated"] = True
        parsed["flags"] = fetched[0]["flags"]
        return parsed

    def act(self, action: str, ids: list[str]) -> list[dict[str, Any]]:
        folder = self.option(action)
        if not folder:
            raise ProviderError(f"{self.name}: no '{action}' folder configured")
        results: list[dict[str, Any]] = []
        with self._imap() as conn:
            validity = self._select(conn, readonly=False)
            typ, caps = conn.capability()
            if b"MOVE" not in b" ".join(caps or []).upper().split():
                raise ProviderError(f"{self.name}: server lacks IMAP MOVE; refusing to copy+delete")
            for item_id in ids:
                try:
                    uid = self._uid(item_id, validity)
                    label_ok = self._label(conn, uid)
                    typ, data = conn.uid("MOVE", uid, quote_mailbox(folder))
                    if typ != "OK":
                        raise ProviderError(f"move failed: {data}")
                    results.append(
                        {"id": item_id, "ok": True, "moved_to": folder, "labelled": label_ok}
                    )
                except Exception as exc:
                    results.append({"id": item_id, "ok": False, "error": str(exc)})
        return results

    def _label(self, conn, uid: str) -> bool:
        """Mark a message as touched by Jarvis. Best effort; the action log is the record."""
        if self.is_gmail:
            typ, _ = conn.uid("STORE", uid, "+X-GM-LABELS", f"({LABEL})")
        else:
            typ, _ = conn.uid("STORE", uid, "+FLAGS", f"({LABEL})")
        return typ == "OK"

    def _smtp(self, msg: EmailMessage) -> None:
        user = self.require("user")
        host = self.option("smtp_host") or str(self.require("host")).replace("imap", "smtp", 1)
        port = int(self.option("smtp_port", 465))
        try:
            if port == 465:
                server = smtplib.SMTP_SSL(host, port, timeout=30)
            else:
                server = smtplib.SMTP(host, port, timeout=30)
                server.starttls()
            with server:
                server.login(user, self.secret("password"))
                server.send_message(msg)
        except (OSError, smtplib.SMTPException) as exc:
            raise ProviderError(f"{self.name}: send failed: {exc}") from None

    def send(self, destination: str, subject: str, body: str) -> dict[str, Any]:
        to = self.destination(destination)
        user = self.require("user")
        msg = EmailMessage()
        msg["From"] = user
        msg["To"] = to
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=user.partition("@")[2] or None)
        msg["X-Jarvis"] = "deliver"
        msg.set_content(body)
        self._smtp(msg)
        return {"destination": destination, "address_count": len(getaddresses([to]))}

    # ----- replies -----------------------------------------------------------

    def _folder(self, conn, key: str) -> str:
        """The drafts or sent folder: configured, else found from the server's folder list."""
        configured = self.option(key)
        if configured:
            return str(configured)
        typ, data = conn.list()
        found = suggest_folders(parse_list(data)) if typ == "OK" else {}
        if key not in found:
            raise ProviderError(
                f"{self.name}: no {key} folder found; set one with "
                f"jarvis setup set {self.name} {key}=<folder>"
            )
        return found[key]

    def _written_to(self, conn, address: str) -> bool:
        """Whether the Sent folder holds a message to this address."""
        sent = self._folder(conn, "sent")
        typ, _ = conn.select(quote_mailbox(sent), readonly=True)
        if typ != "OK":
            raise ProviderError(f"{self.name}: cannot open {sent}")
        typ, data = conn.uid("SEARCH", None, "TO", quote_mailbox(address))
        return typ == "OK" and bool(data and data[0] and data[0].split())

    def _append(self, conn, folder: str, msg: EmailMessage, flags: str) -> None:
        typ, data = conn.append(
            quote_mailbox(folder),
            flags,
            imaplib.Time2Internaldate(time.time()),
            msg.as_bytes(policy=policy.SMTP),
        )
        if typ != "OK":
            raise ProviderError(f"{self.name}: could not save to {folder}: {data}")

    def reply(self, item_id: str, body: str, may_send: bool, why_not: str) -> dict[str, Any]:
        user = self.require("user")
        with self._imap() as conn:
            validity = self._select(conn, readonly=True)
            uid = self._uid(item_id, validity)
            typ, data = conn.uid("FETCH", uid, "(UID BODY.PEEK[])")
            fetched = parse_fetch(data) if typ == "OK" else []
            if not fetched or fetched[0]["literal"] is None:
                raise ProviderError(
                    f"{self.name}: no message {item_id!r} in the inbox (moved? gather again)"
                )
            msg, facts = build_reply(fetched[0]["literal"], body, user)
            result = {"to": facts["to"], "subject": facts["subject"]}

            if may_send:
                if facts["reply_to_differs"]:
                    why_not = "its Reply-To differs from its sender, a common phishing trick"
                elif facts["automated"]:
                    why_not = "it came from an automated sender"
                elif not self._written_to(conn, facts["to"]):
                    why_not = f"you haven't written to {facts['to']} before"
                else:
                    why_not = ""
            if not why_not:
                self._smtp(msg)
                if self.option("sent_copy", True):
                    with suppress(ProviderError):  # sent either way; the copy is a courtesy
                        self._append(conn, self._folder(conn, "sent"), msg, "(\\Seen)")
                return {"action": "sent", **result}
            drafts = self._folder(conn, "drafts")
            self._append(conn, drafts, msg, "(\\Draft \\Seen)")
        return {
            "action": "drafted",
            **result,
            "folder": drafts,
            "why_draft": why_not,
            "tell_user": f"A reply to {facts['to']} is in {drafts}; review it and press Send.",
        }


def _as_records(data: list[Any]) -> list[Any]:
    """FETCH without a literal returns bare bytes lines; wrap them like literal records."""
    return [(line, None) if isinstance(line, bytes) else line for line in data]
