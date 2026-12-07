"""FR #13843: release in-process Handed keys when a seat disconnects after ACK."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"
IRC_LINK = ROOT / "Jeeves.Host" / "IrcLink.cs"


def test_fr13843_hold_offer_records_handed_owner():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("public static void HoldOffer", 1)[1].split("\n    public static void NotePending", 1)[0]
    assert "HandedOwner[key]" in chunk


def test_fr13843_release_offer_clears_handed_owner():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("public static void ReleaseOffer", 1)[1].split("\n    static HashSet<string> PinKeys", 1)[0]
    assert "HandedOwner.Remove(key)" in chunk


def test_fr13843_drop_pending_releases_departed_handed():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("public static bool DropPending", 1)[1].split("\n    public static void KeepIssued", 1)[0]
    assert "ReleaseHandedForDepartedNick(nick)" in chunk
    release = src.split("static bool ReleaseHandedForDepartedNick", 1)[1].split("\n    public static void KeepIssued", 1)[0]
    assert "DoneKeys()" in release
    assert "ReleaseOffer(row.Repo, row.Kind, row.Number)" in release


def test_fr13843_irc_link_still_drops_on_quit():
    src = IRC_LINK.read_text(encoding="utf-8")
    assert "StatusFacts.DropPending(gone)" in src


def test_fr13843_try_parse_job_key_round_trip():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    assert "static bool TryParseJobKey" in src
    assert re.search(r'return repo \+ "\|" \+ task\.ToUpperInvariant\(\) \+ "\|" \+ number;', src)