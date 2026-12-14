"""Experiment 4: check the fields a note is saved with. The note's own words beat the model's guess.

A 3B model reads a note and returns a date, a body part and a pain level. It often gets them wrong in the
same few ways, and a wrong value saved here is wrong in every later count (askDatabase, the tools):
- the date: it takes a date from the middle of the text ("signed up for a race on September 19");
- the pain level: it makes one up when the note gives none;
- the body part: it leaves it out, or names one that is not in the note ("ankle" for an Achilles note).

check_fields keeps a value only when the note's text supports it. It never invents anything: no support
means the value is dropped (a date, a pain level) or the model's value stays (a body part, if it is in the text).
"""

import re
from datetime import date, datetime

from app.semantic_search.extraction.schema import Injury

PARTS = (
    "lower back", "upper back", "back", "neck", "shoulder", "elbow", "wrist", "hand", "finger", "thumb",
    "hip flexor", "hip", "groin", "hamstring", "quad", "thigh", "knee", "shin", "calf", "achilles", "ankle",
    "heel", "foot", "big toe", "toe",
)
PART = "|".join(sorted(PARTS, key=len, reverse=True))  # longest first: "big toe" before "toe"
PART_WORD = re.compile(rf"\b({PART})(?:s|es)?\b", re.IGNORECASE)
SIDE_PART = re.compile(rf"\b(left|right)\s+({PART})(?:s|es)?\b", re.IGNORECASE)
SAME_PART = {"low back": "lower back"}  # one name for one place, so a count by body part adds up
SIDES = {"left", "right"}

MONTHS = {name.lower(): number for number, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
     "November", "December"], start=1)}
NAMED_DATE = re.compile(r"^([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\s*$")
ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})\s*$")
SLASH_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})\s*$")
PAIN = re.compile(r"\b(\d{1,2})\s*(?:/|out of)\s*10\b|\bpain(?:\s+level)?(?:\s+(?:of|is|was|at))?\s+(\d{1,2})\b",
                  re.IGNORECASE)


def first_line(text: str) -> str:
    return text.strip().split("\n", 1)[0].strip()


def month_number(word: str) -> int | None:
    """'April', 'Apr' and 'Sept' are April, April and September; 'Ma' is nothing."""
    word = word.lower()
    return next((number for name, number in MONTHS.items() if len(word) >= 3 and name.startswith(word)), None)


def readings(line: str) -> set[date]:
    """The dates a note's first line can mean. Empty if it is not a date line."""
    try:
        if m := NAMED_DATE.match(line):
            month = month_number(m[1])
            return {date(int(m[3]), month, int(m[2]))} if month else set()
        if m := ISO_DATE.match(line):
            return {date(int(m[1]), int(m[2]), int(m[3]))}
        if m := SLASH_DATE.match(line):  # 3/4/2022 is March 4 or April 3: both are possible readings
            found: set[date] = set()
            for month, day in ((int(m[1]), int(m[2])), (int(m[2]), int(m[1]))):
                try:
                    found.add(date(int(m[3]), month, day))
                except ValueError:
                    pass
            return found
    except ValueError:
        return set()
    return set()


def check_date(text: str, saved: str | None) -> str | None:
    """The date on the note's first line. Without one, no date: "Tuesday evening" has none, and the model's
    guess comes from a date elsewhere in the text (a race, a plan), not from the day the note was written."""
    options = readings(first_line(text))
    if not options:
        return None
    if len(options) == 1:
        return next(iter(options)).isoformat()
    try:
        chosen = datetime.strptime(saved, "%Y-%m-%d").date() if saved else None
    except ValueError:
        chosen = None
    return chosen.isoformat() if chosen in options else None  # 3/4/2022 with no way to tell: no date


def check_severity(text: str) -> int | None:
    """The pain level the note states ("a 3 out of 10", "4/10", "pain 6"). No statement, no level."""
    for m in PAIN.finditer(text):
        value = int(m[1] or m[2])
        if 1 <= value <= 10:
            return value
    return None


def plain(part: str) -> str:
    words = " ".join(part.lower().replace(".", " ").split())
    return SAME_PART.get(words, words)


def check_body_part(text: str, saved: str | None, hurts: bool) -> str | None:
    """One "left knee" in the text wins. Otherwise the model's body part stays if the text mentions it. If it
    does not, the first body part the text names takes its place. If the model left it out, the text fills it
    in only when the note states a pain level (hurts): "wrist extension exercises" is not an injury."""
    phrases = {f"{m[1].lower()} {plain(m[2])}" for m in SIDE_PART.finditer(text)}
    if len(phrases) == 1:
        return next(iter(phrases))
    kept = plain(saved) if saved and saved.strip() else None
    if kept:
        words = [w for w in kept.split() if w not in SIDES]
        if words and any(re.search(rf"\b{re.escape(w)}", text, re.IGNORECASE) for w in words):
            return kept
    first = PART_WORD.search(text)
    if first is None or (kept is None and not hurts):
        return kept
    return plain(first[1])


def check_fields(text: str, fields: Injury) -> Injury:
    severity = check_severity(text)
    return fields.model_copy(update={
        "date": check_date(text, fields.date),
        "severity": severity,
        "body_part": check_body_part(text, fields.body_part, hurts=severity is not None),
    })
