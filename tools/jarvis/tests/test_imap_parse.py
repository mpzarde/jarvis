from email.message import EmailMessage

from jarvis.providers.imap import (
    html_to_text,
    parse_fetch,
    parse_invite,
    parse_message,
    quote_mailbox,
)


def build(**headers) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = "Dr. Smith <office@clinic.example>"
    msg["To"] = "me@example.com"
    msg["Subject"] = "Appointment"
    msg["Date"] = "Sat, 05 Dec 2026 14:00:00 -0500"
    for key, value in headers.items():
        msg[key.replace("_", "-")] = value
    return msg


def test_plain_message():
    msg = build()
    msg.set_content("See you Tuesday at 9.")
    parsed = parse_message(msg.as_bytes())
    assert parsed["subject"] == "Appointment"
    assert "Dr. Smith" in parsed["from"] and "office@clinic.example" in parsed["from"]
    assert parsed["text"] == "See you Tuesday at 9."
    assert parsed["date"] == "2026-12-05T14:00:00-05:00"
    assert parsed["bulk"] is False


def test_html_only_message_becomes_text():
    msg = build()
    msg.set_content(
        "<html><head><style>x{}</style></head><body><p>Hello</p><p>World</p></body></html>",
        subtype="html",
    )
    assert parse_message(msg.as_bytes())["text"] == "Hello\nWorld"


def test_bulk_detected():
    msg = build(List_Unsubscribe="<mailto:u@x>")
    msg.set_content("sale")
    assert parse_message(msg.as_bytes())["bulk"] is True


def test_invite_and_attachment():
    msg = build()
    msg.set_content("Invitation")
    ics = (
        "BEGIN:VCALENDAR\r\nMETHOD:REQUEST\r\nBEGIN:VEVENT\r\nSUMMARY:Quarterly\r\n review\r\n"
        "DTSTART;TZID=America/Toronto:20261208T100000\r\nORGANIZER;CN=Boss:mailto:boss@work.example\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    msg.add_attachment(ics.encode(), maintype="text", subtype="calendar", filename="invite.ics")
    msg.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="agenda.pdf")
    parsed = parse_message(msg.as_bytes())
    assert parsed["invite"] == {
        "method": "REQUEST",
        "summary": "Quarterlyreview",
        "dtstart": "20261208T100000",
        "organizer": "boss@work.example",
    }
    assert {"name": "agenda.pdf", "type": "application/pdf"} in parsed["attachments"]


def test_parse_invite_unfolds_with_space():
    assert parse_invite("BEGIN:VEVENT\nSUMMARY:Team\n  sync\nEND:VEVENT")["summary"] == "Team sync"


def test_html_to_text_skips_script():
    assert html_to_text("<script>evil()</script><div>ok</div>") == "ok"


def test_parse_fetch_with_literal_and_trailing_flags():
    data = [
        (
            b'1 (UID 42 INTERNALDATE "06-Dec-2026 08:00:00 -0500" RFC822.SIZE 10 BODY[] {5}',
            b"hello",
        ),
        b" FLAGS (\\Seen \\Flagged))",
        (b"2 (UID 43 FLAGS () RFC822.SIZE 3 BODY[] {3}", b"bye"),
        b")",
    ]
    records = parse_fetch(data)
    assert [r["uid"] for r in records] == ["42", "43"]
    assert records[0]["flags"] == ["\\Seen", "\\Flagged"]
    assert records[0]["internaldate"].isoformat() == "2026-12-06T08:00:00-05:00"
    assert records[0]["literal"] == b"hello" and records[1]["size"] == 3


def test_quote_mailbox():
    assert quote_mailbox("[Gmail]/All Mail") == '"[Gmail]/All Mail"'
    assert quote_mailbox('a"b') == '"a\\"b"'


def test_parse_list_and_suggest_gmail():
    from jarvis.providers.imap import parse_list, suggest_folders

    lines = [
        b'(\\HasNoChildren) "/" "INBOX"',
        b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"',
        b'(\\HasNoChildren \\Junk) "/" "[Gmail]/Spam"',
        b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Trash"',
    ]
    folders = parse_list(lines)
    assert [f["name"] for f in folders][1] == "[Gmail]/All Mail"
    assert suggest_folders(folders) == {"archive": "[Gmail]/All Mail", "junk": "[Gmail]/Spam"}


def test_suggest_prefers_archive_flag_then_names():
    from jarvis.providers.imap import parse_list, suggest_folders

    folders = parse_list([b'(\\Archive) "." Archive', b'(\\HasNoChildren) "." "Junk E-mail"'])
    assert suggest_folders(folders) == {"archive": "Archive", "junk": "Junk E-mail"}
