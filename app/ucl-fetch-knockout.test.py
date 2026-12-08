#!/usr/bin/env python3
"""Does the ingest path stage the knockout rounds correctly?

Nothing here had ever been exercised with knockout data: the fetcher has only
ever seen league-phase events, so the first real test of this code would have
been the February play-offs, where a mis-stage is not cosmetic — stage picks
the points multiplier (PO/R16 x2, QF x3, SF x4, FINAL x5) and the "who goes
through" bonus.

Two ways in, and ESPN may use either:

  * LABELLED — the notes or season type name the round, and the patterns win.
  * UNLABELLED — generic season type, no notes, and the DATE FALLBACK decides.
    This is not hypothetical: the January MD7/MD8 fixtures arrived with
    matchday null, so no "Matchday 7" text reached the parser and the fallback
    is what staged them.

The unlabelled cases below use the real 2026/27 knockout dates from UEFA's
calendar, so they check the fallback against the season it will actually run
in rather than against a generic one.
"""
import importlib.util
import pathlib
import sys

# Relative to this file, so the test runs from any working directory.
_SRC = pathlib.Path(__file__).resolve().parent / "ucl-fetch.py"
spec = importlib.util.spec_from_file_location("uclfetch", _SRC)
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)

FAILS = []


def event(date, *, notes="", season_type="Regular Season", name="Home vs Away",
          home=("83", "Barcelona"), away=("86", "Real Madrid"),
          hs=None, aws=None, completed=False):
    """An ESPN scoreboard event, shaped the way parse_event reads one."""
    def side(team, score, where):
        return {"homeAway": where, "score": score,
                "team": {"id": team[0], "displayName": team[1],
                         "shortDisplayName": team[1], "abbreviation": team[1][:3].upper()},
                "winner": False}
    return {
        "id": "40100" + date.replace("-", "")[4:],
        "date": date + "T20:00Z",
        "name": name,
        "shortName": name,
        "season": {"type": {"name": season_type}},
        "competitions": [{
            "notes": ([{"headline": notes, "text": ""}] if notes else []),
            "competitors": [side(home, hs, "home"), side(away, aws, "away")],
            "status": {"type": {"state": "post" if completed else "pre",
                                "completed": completed}},
            "venue": {"fullName": "Camp Nou", "address": {"city": "Barcelona"}},
        }],
    }


def check(label, ev, stage, leg=None, matchday=None):
    got = F.parse_event(ev)
    if got is None:
        FAILS.append(f"{label}: parse_event returned None")
        print(f"  ✗ {label}: unparseable")
        return
    bad = []
    if got["stage"] != stage:
        bad.append(f"stage {got['stage']!r} != {stage!r}")
    if got["leg"] != leg:
        bad.append(f"leg {got['leg']!r} != {leg!r}")
    if got["matchday"] != matchday:
        bad.append(f"matchday {got['matchday']!r} != {matchday!r}")
    if bad:
        FAILS.append(f"{label}: " + "; ".join(bad))
        print(f"  ✗ {label}: " + "; ".join(bad))
    else:
        print(f"  ✓ {label}  → {stage}" + (f" leg {leg}" if leg else "")
              + (f" MD{matchday}" if matchday else ""))


print("\n── LABELLED: ESPN names the round ──")
check("Knockout Round Play-offs - 1st Leg",
      event("2027-02-16", notes="UEFA Champions League Knockout Round Play-offs - 1st Leg"), "PO", 1)
check("Knockout play-off, 2nd Leg",
      event("2027-02-23", notes="Knockout Round Play-offs - 2nd Leg"), "PO", 2)
check("Round of 16 - 1st Leg",
      event("2027-03-09", notes="Round of 16 - 1st Leg"), "R16", 1)
check("Last 16, Leg 2",
      event("2027-03-16", notes="Last 16 - Leg 2"), "R16", 2)
check("Quarterfinals - 1st Leg",
      event("2027-04-06", notes="Quarterfinals - 1st Leg"), "QF", 1)
check("Semifinals - 2nd Leg",
      event("2027-05-04", notes="Semifinals - 2nd Leg"), "SF", 2)
check("Final",
      event("2027-06-05", notes="UEFA Champions League Final"), "FINAL")

print("\n── the hyphen trap: 'quarter-final' contains the word 'final' ──")
# \bfinals?\b matches inside "quarter-finals" and "semi-finals", so these are
# only QF/SF because the quarter and semi patterns are tested FIRST. If anyone
# ever reorders STAGE_PATTERNS, every two-legged tie silently becomes the
# final and scores at x5 with no tie bonus.
check("quarter-finals (hyphenated)",
      event("2027-04-06", notes="UEFA Champions League quarter-finals, 1st Leg"), "QF", 1)
check("semi-final (hyphenated, singular)",
      event("2027-04-27", notes="UEFA Champions League semi-final - 1st Leg"), "SF", 1)
check("Last 16 wording with 'final' absent",
      event("2027-03-09", notes="Round of 16"), "R16")

print("\n── UNLABELLED: real 2026/27 dates, fallback decides ──")
for date, want in [
    ("2027-01-19", "LEAGUE"),  # MD7
    ("2027-01-27", "LEAGUE"),  # MD8
    ("2027-02-16", "PO"), ("2027-02-24", "PO"),
    ("2027-03-09", "R16"), ("2027-03-17", "R16"),
    ("2027-04-06", "QF"), ("2027-04-14", "QF"),
    ("2027-04-27", "SF"), ("2027-05-05", "SF"),
    ("2027-06-05", "FINAL"),
]:
    check(f"{date} unlabelled", event(date, notes="", season_type="Post Season"), want)

print("\n── pre-draw placeholders must not look like real teams ──")
for ph in ["TBD", "Winner Match 1", "Runner-up Group A", "Loser SF2", "To Be Determined"]:
    got = F.parse_event(event("2027-02-16", home=("0", ph), notes="Round of 16 - 1st Leg"))
    ok = got["home"].get("tbd") is True
    print(f"  {'✓' if ok else '✗'} {ph!r} flagged tbd={got['home'].get('tbd')}")
    if not ok:
        FAILS.append(f"placeholder {ph!r} not flagged tbd")

print("\n── league phase still reads its matchday when ESPN sends one ──")
check("Matchday 7 labelled",
      event("2027-01-19", notes="League Phase - Matchday 7"), "LEAGUE", None, 7)

print()
if FAILS:
    print(f"❌ {len(FAILS)} failure(s):")
    for f in FAILS:
        print("   -", f)
    sys.exit(1)
print("✅ knockout ingest: all cases pass")
