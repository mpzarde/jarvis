from contextlib import contextmanager
from email import message_from_bytes, policy

import pytest

from conftest import BASE, make_config
from jarvis.categories import ProviderError
from jarvis.core import Jarvis, JarvisError
from jarvis.providers.imap import build_reply

ORIGINAL = (
    b"From: Pat Lee <pat@example.org>\r\n"
    b"To: Sam <sam@example.com>\r\n"
    b"Subject: Tax forms\r\n"
    b"Date: Fri, 04 Dec 2026 10:38:19 -0700\r\n"
    b"Message-ID: <abc@example.org>\r\n"
    b"References: <first@example.org>\r\n"
    b"\r\n"
    b"Do you have the signed forms?\r\n\r\nThanks, Pat\r\n"
)


def test_build_reply_to_sender_threaded_and_quoted():
    msg, facts = build_reply(
        ORIGINAL, "Yes, I have them. I can forward them if you wish.", "sam@example.com"
    )
    assert msg["To"] == "Pat Lee <pat@example.org>" and msg["From"] == "sam@example.com"
    assert msg["Subject"] == "Re: Tax forms"
    assert msg["In-Reply-To"] == "<abc@example.org>"
    assert msg["References"] == "<first@example.org> <abc@example.org>"
    text = msg.get_content()
    assert text.startswith("Yes, I have them.")
    assert (
        "Pat Lee <pat@example.org> wrote:\n> Do you have the signed forms?\n>\n> Thanks, Pat"
        in text
    )
    assert facts == {
        "to": "pat@example.org",
        "subject": "Re: Tax forms",
        "reply_to_differs": False,
        "automated": False,
    }


def test_build_reply_keeps_re_and_flags_risks():
    raw = ORIGINAL.replace(b"Subject: Tax forms", b"Subject: RE: Tax forms").replace(
        b"To: Sam", b"Reply-To: Collector <collect@evil.example>\r\nTo: Sam"
    )
    msg, facts = build_reply(raw, "x", "sam@example.com")
    assert msg["Subject"] == "RE: Tax forms"
    assert facts["to"] == "collect@evil.example" and facts["reply_to_differs"] is True
    auto = ORIGINAL.replace(b"pat@example.org", b"no-reply@shop.example")
    assert build_reply(auto, "x", "sam@example.com")[1]["automated"] is True
    listed = ORIGINAL.replace(b"Subject:", b"List-Id: <news.example>\r\nSubject:")
    assert build_reply(listed, "x", "sam@example.com")[1]["automated"] is True


def test_build_reply_needs_a_sender():
    with pytest.raises(ProviderError, match="no sender"):
        build_reply(b"Subject: hi\r\n\r\nbody", "x", "sam@example.com")


# ----- the rules in core (fake provider) ---------------------------------------------

GMAIL = """
[mail.gmail]
type = "imap"
host = "imap.gmail.com"
user = "sam@example.com"
password = "env:IMAP_PW"
drafts = "[Gmail]/Drafts"
sent = "[Gmail]/Sent Mail"
sent_copy = false
"""


class FakeConn:
    """Enough of imaplib for reply(): the inbox holds ORIGINAL as uid 7."""

    def __init__(self, sent_to=()):
        self.sent_to = set(sent_to)
        self.appended = []
        self.selected = None

    def select(self, mailbox, readonly=False):
        self.selected = mailbox
        return "OK", [b"1"]

    def status(self, mailbox, what):
        return "OK", [b'"INBOX" (UIDVALIDITY 42)']

    def uid(self, command, *args):
        if command == "FETCH":
            return "OK", [(b"1 (UID 7 BODY[] {%d}" % len(ORIGINAL), ORIGINAL), b")"]
        if command == "SEARCH":
            address = args[-1].strip('"')
            return "OK", [b"3" if address in self.sent_to else b""]
        raise AssertionError(command)

    def list(self):
        return "OK", [b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Drafts"']

    def append(self, mailbox, flags, date, data):
        self.appended.append(
            {
                "mailbox": mailbox,
                "flags": flags,
                "msg": message_from_bytes(data, policy=policy.default),
            }
        )
        return "OK", [b"APPEND completed"]


@pytest.fixture
def gmail(tmp_path, monkeypatch):
    monkeypatch.setenv("IMAP_PW", "app-password")
    monkeypatch.delenv("JARVIS_UNATTENDED", raising=False)

    def make(mode="act", replies="send_known", sent_to=("pat@example.org",)):
        text = BASE.replace('"suggest"', f'"{mode}"') + GMAIL + f'replies = "{replies}"\n'
        j = Jarvis(make_config(tmp_path, text))
        provider = j.provider("mail.gmail")
        conn, smtp = FakeConn(sent_to), []

        @contextmanager
        def fake_imap():
            yield conn

        monkeypatch.setattr(provider, "_imap", fake_imap)
        monkeypatch.setattr(provider, "_smtp", smtp.append)
        return j, conn, smtp

    return make


def test_known_correspondent_is_sent_when_everything_allows(gmail):
    j, conn, smtp = gmail()
    result = j.draft_reply("mail.gmail", "42.7", "I have the forms.", send=True)
    assert result["action"] == "sent" and result["to"] == "pat@example.org"
    assert len(smtp) == 1 and smtp[0]["To"] == "Pat Lee <pat@example.org>"
    assert conn.appended == []  # Gmail keeps its own sent copy


@pytest.mark.parametrize(
    "kwargs,send,why",
    [
        ({}, False, "draft was asked for"),
        ({"mode": "suggest"}, True, "mode is 'suggest'"),
        ({"replies": "draft"}, True, "drafts every reply"),
        ({"sent_to": ()}, True, "haven't written to pat@example.org"),
    ],
)
def test_drafts_unless_every_rule_allows(gmail, kwargs, send, why):
    j, conn, smtp = gmail(**kwargs)
    result = j.draft_reply("mail.gmail", "42.7", "I have the forms.", send=send)
    assert result["action"] == "drafted" and why in result["why_draft"]
    assert smtp == []
    [draft] = conn.appended
    assert draft["mailbox"] == '"[Gmail]/Drafts"' and "\\Draft" in draft["flags"]
    assert draft["msg"]["To"] == "Pat Lee <pat@example.org>"
    assert "Send" in result["tell_user"]


def test_unattended_runs_never_send(gmail, monkeypatch):
    j, conn, smtp = gmail()
    monkeypatch.setenv("JARVIS_UNATTENDED", "1")
    result = j.draft_reply("mail.gmail", "42.7", "x", send=True)
    assert result["action"] == "drafted" and "unattended" in result["why_draft"] and smtp == []


def test_reply_is_logged(gmail, tmp_path):
    j, _, _ = gmail()
    j.draft_reply("mail.gmail", "42.7", "x")
    assert '"op": "reply"' in (tmp_path / "state" / "actions.jsonl").read_text()


def test_empty_body_and_stale_id(gmail):
    j, _, _ = gmail()
    with pytest.raises(JarvisError, match="body is empty"):
        j.draft_reply("mail.gmail", "42.7", "  ")
    with pytest.raises(JarvisError, match="stale"):
        j.draft_reply("mail.gmail", "41.7", "x")


def test_providers_without_replies(jarvis):
    with pytest.raises(JarvisError):
        jarvis.draft_reply("calendar.personal", "e1", "x")


def test_drafts_and_sent_found_by_special_use():
    from jarvis.providers.imap import parse_list, suggest_folders

    lines = [
        b'(\\HasNoChildren) "/" "INBOX"',
        b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Drafts"',
        b'(\\HasNoChildren \\Sent) "/" "[Gmail]/Sent Mail"',
        b'(\\HasNoChildren) "/" "Sent Messages"',
    ]
    found = suggest_folders(parse_list(lines))
    assert found["drafts"] == "[Gmail]/Drafts" and found["sent"] == "[Gmail]/Sent Mail"
    assert suggest_folders(parse_list([b'(\\HasNoChildren) "/" "Sent Messages"']))["sent"] == (
        "Sent Messages"
    )
