#!/usr/bin/env python3
"""Pull snapshots from the unofficial NHL Web API and write human-readable .txt
files that rag-lab/index.py can index unchanged.

index.py reads every .txt/.md in a flat corpus/ folder, splits on blank lines
(paragraphs), and stores each paragraph in the local Chroma collection 'notes'.
This script writes one topic per file, with a Source line naming the endpoint
and retrieval date, then short paragraphs (well under the 1500-character
window used by index.py).

Only the Python standard library is required.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

WEB = "https://api-web.nhle.com"
USER_AGENT = "PuckAI-corpus-builder/1.0 (course project; stdlib urllib)"
TZ = ZoneInfo("America/New_York")
# api/data next to this file, independent of the process working directory.
DEFAULT_OUT = Path(__file__).resolve().parent / "data"
SLEEP_SECONDS = 0.2
TIMEOUT = 20
RETRIES = 2

# Game-type IDs observed on api-web.nhle.com (regular season redirects to /2).
GAME_TYPE = {2: "regular season", 3: "playoffs"}


def loc(value):
    """Return the English/default string from an NHL bilingual {default, fr} dict."""
    if isinstance(value, dict):
        if "default" in value:
            return value["default"]
        return next(iter(value.values()), "")
    return "" if value is None else value


def height_in_feet(inches):
    if not inches:
        return ""
    inches = int(inches)
    return f"{inches // 12}'{inches % 12}\""


def fmt_toi(value):
    """Format time on ice. Leaders and club-stats use seconds; landing pages use mm:ss."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return str(value)
    whole = int(round(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


def fmt_pct(value, digits=3):
    if value is None or value == "":
        return ""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if 0 <= v <= 1:
        return f"{v:.{digits}f}"
    return str(value)


def season_label(season_id):
    """Turn 20262027 into 2026-27."""
    s = str(season_id)
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[6:]}"
    return s


def birthplace(obj):
    parts = [loc(obj.get("birthCity")) or obj.get("birthCity"),
             loc(obj.get("birthStateProvince")) or obj.get("birthStateProvince"),
             obj.get("birthCountry") or obj.get("countryCode")]
    return ", ".join(p for p in parts if p)


def now_et():
    return datetime.now(TZ)


def source_paragraph(url, final_url, fetched_at):
    stamp = fetched_at.strftime("%Y-%m-%d %H:%M %Z")
    line = f"Source: {url}."
    if final_url and final_url.rstrip("/") != url.rstrip("/"):
        line += f" The server redirected to {final_url}."
    line += f" Retrieved {stamp}."
    return line


def http_get(url):
    """GET JSON, following redirects. Returns (data, final_url)."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    last_error = None
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
                final = resp.geturl()
                data = json.loads(raw.decode("utf-8"))
                return data, final
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt < RETRIES:
                time.sleep(SLEEP_SECONDS * attempt * 2)
                continue
            raise
    raise last_error


def write_txt(path: Path, paragraphs):
    text = "\n\n".join(p.strip() for p in paragraphs if p and p.strip()) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def polite():
    time.sleep(SLEEP_SECONDS)


# --- formatters -------------------------------------------------------------

def format_standings(data, url, final_url, fetched_at):
    teams = data.get("standings") or []
    as_of = (teams[0].get("date") if teams else None) or data.get("standingsDateTimeUtc") or "unknown date"
    season = season_label(teams[0].get("seasonId")) if teams else "current"
    paras = [
        source_paragraph(url, final_url, fetched_at),
        f"NHL standings for the {season} season, as of {as_of}. "
        f"This snapshot lists all {len(teams)} teams with conference and division rank, "
        f"wins-losses-overtime losses, points, and goals.",
    ]
    # Division and conference tables first, so a question like "who leads the Atlantic"
    # can match a compact paragraph.
    by_div = {}
    for t in teams:
        by_div.setdefault(t.get("divisionName") or "Unknown", []).append(t)
    for division, group in by_div.items():
        group = sorted(group, key=lambda t: t.get("divisionSequence") or 99)
        conference = group[0].get("conferenceName") if group else ""
        lines = [f"{division} Division standings ({conference} Conference) as of {as_of}:"]
        for t in group:
            lines.append(
                f"{t.get('divisionSequence')}. {loc(t.get('teamName'))} ({loc(t.get('teamAbbrev'))}) "
                f"{t.get('wins')}-{t.get('losses')}-{t.get('otLosses')}, {t.get('points')} points, "
                f"{t.get('gamesPlayed')} games played, goals {t.get('goalFor')}-{t.get('goalAgainst')}."
            )
        paras.append(" ".join(lines) if len(" ".join(lines)) < 1400 else "\n".join(lines))

    league = sorted(teams, key=lambda t: t.get("leagueSequence") or 99)
    lines = [f"League-wide standings as of {as_of}:"]
    for t in league:
        lines.append(
            f"{t.get('leagueSequence')}. {loc(t.get('teamName'))} ({loc(t.get('teamAbbrev'))}) "
            f"{t.get('wins')}-{t.get('losses')}-{t.get('otLosses')}, {t.get('points')} points."
        )
    # This list is longer than 1500 characters, so keep one short intro and one paragraph per team below.
    paras.append(
        f"League-wide order as of {as_of}, first to last: "
        + "; ".join(
            f"{t.get('leagueSequence')}. {loc(t.get('teamName'))} ({t.get('points')} pts)"
            for t in league
        )
        + "."
    )

    for t in league:
        name = loc(t.get("teamName"))
        abbr = loc(t.get("teamAbbrev"))
        streak = ""
        code, count = t.get("streakCode"), t.get("streakCount")
        streak_words = {"W": "winning", "L": "losing", "OT": "overtime-loss"}
        if code and count:
            kind = streak_words.get(str(code), str(code))
            streak = f" Current streak: {count}-game {kind} streak."
        wildcard = t.get("wildcardSequence")
        wild = ""
        if wildcard:
            wild = f" Wild-card sequence: {wildcard}."
        paras.append(
            f"The {name} ({abbr}) are {t.get('divisionSequence')} in the {t.get('divisionName')} Division "
            f"and {t.get('conferenceSequence')} in the {t.get('conferenceName')} Conference "
            f"({t.get('leagueSequence')} in the NHL). Through {t.get('gamesPlayed')} games they have "
            f"{t.get('wins')} wins, {t.get('losses')} losses, and {t.get('otLosses')} overtime losses "
            f"for {t.get('points')} points (point percentage {fmt_pct(t.get('pointPctg'))}). "
            f"They have scored {t.get('goalFor')} goals and allowed {t.get('goalAgainst')} "
            f"(goal differential {t.get('goalDifferential'):+d}). "
            f"Home record: {t.get('homeWins')}-{t.get('homeLosses')}-{t.get('homeOtLosses')}. "
            f"Road record: {t.get('roadWins')}-{t.get('roadLosses')}-{t.get('roadOtLosses')}. "
            f"Last 10 games: {t.get('l10Wins')}-{t.get('l10Losses')}-{t.get('l10OtLosses')}."
            f"{streak}{wild}"
        )
    return paras, teams


def format_roster(team_name, abbr, data, url, final_url, fetched_at):
    groups = [
        ("forwards", "forward"),
        ("defensemen", "defenseman"),
        ("goalies", "goalie"),
    ]
    counts = {label: len(data.get(key) or []) for key, label in groups}
    paras = [
        source_paragraph(url, final_url, fetched_at),
        f"The current {team_name} ({abbr}) roster has "
        f"{counts['forward']} forwards, {counts['defenseman']} defensemen, "
        f"and {counts['goalie']} goalies.",
    ]
    position_words = {
        "C": "center", "L": "left wing", "R": "right wing", "W": "wing",
        "D": "defenseman", "G": "goalie", "F": "forward",
    }
    for key, label in groups:
        for p in data.get(key) or []:
            name = f"{loc(p.get('firstName'))} {loc(p.get('lastName'))}".strip()
            pos = p.get("positionCode") or ""
            pos_word = position_words.get(pos, label)
            number = p.get("sweaterNumber")
            details = []
            if number is not None:
                details.append(f"wears sweater number {number}")
            shoots = p.get("shootsCatches")
            side = {"L": "left", "R": "right"}.get(shoots, shoots)
            if side:
                details.append(f"shoots/catches {side}")
            height = height_in_feet(p.get("heightInInches"))
            weight = p.get("weightInPounds")
            if height and weight:
                details.append(f"is {height} ({p.get('heightInInches')} inches) and {weight} pounds")
            elif height:
                details.append(f"is {height} ({p.get('heightInInches')} inches)")
            sentence = f"{name} is a {pos_word} ({pos}) for the {team_name}."
            if details:
                if len(details) == 1:
                    joined = details[0]
                else:
                    joined = ", ".join(details[:-1]) + ", and " + details[-1]
                sentence += " He " + joined + "."
            born = birthplace(p)
            if p.get("birthDate") or born:
                where = f" in {born}" if born else ""
                when = p.get("birthDate") or ""
                sentence += f" Born {when}{where}.".replace("Born  ", "Born ")
            sentence += f" Player ID {p.get('id')}."
            paras.append(sentence)
    return paras


LEADER_TITLES = {
    "points": "Points",
    "goals": "Goals",
    "assists": "Assists",
    "plusMinus": "Plus-minus",
    "goalsPp": "Power-play goals",
    "goalsSh": "Shorthanded goals",
    "penaltyMins": "Penalty minutes",
    "faceoffLeaders": "Faceoff percentage",
    "toi": "Time on ice per game",
    "wins": "Wins",
    "savePctg": "Save percentage",
    "goalsAgainstAverage": "Goals-against average",
    "shutouts": "Shutouts",
}


def format_leaders(kind, data, url, final_url, fetched_at, limit):
    title = "skater" if kind == "skater" else "goalie"
    paras = [
        source_paragraph(url, final_url, fetched_at),
        f"Current NHL {title} statistical leaders (top {limit} in each category) "
        f"for the season the /current endpoint resolved to.",
    ]
    # Keep a stable, useful order; then any unexpected categories.
    preferred = list(LEADER_TITLES)
    categories = [c for c in preferred if c in data] + [c for c in data if c not in preferred]
    for cat in categories:
        rows = data.get(cat) or []
        if not isinstance(rows, list) or not rows:
            continue
        heading = LEADER_TITLES.get(cat, cat)
        lines = [f"{heading} leaders:"]
        for i, row in enumerate(rows[:limit], 1):
            name = f"{loc(row.get('firstName'))} {loc(row.get('lastName'))}".strip()
            team = loc(row.get("teamAbbrev") or row.get("teamName"))
            pos = row.get("position") or ""
            value = row.get("value")
            if cat == "toi":
                shown = fmt_toi(value)
            elif cat in ("faceoffLeaders", "savePctg"):
                shown = fmt_pct(value, 3 if cat == "faceoffLeaders" else 3)
            elif cat == "goalsAgainstAverage":
                try:
                    shown = f"{float(value):.2f}"
                except (TypeError, ValueError):
                    shown = value
            else:
                shown = value
            lines.append(f"{i}. {name} ({team}{', ' + pos if pos else ''}) {shown}.")
        paras.append(" ".join(lines))
    return paras


def format_stats_block(label, stats):
    if not stats:
        return ""
    bits = [label]
    mapping = [
        ("gamesPlayed", "games played"),
        ("goals", "goals"),
        ("assists", "assists"),
        ("points", "points"),
        ("plusMinus", "plus-minus"),
        ("pim", "penalty minutes"),
        ("penaltyMinutes", "penalty minutes"),
        ("powerPlayGoals", "power-play goals"),
        ("powerPlayPoints", "power-play points"),
        ("shorthandedGoals", "shorthanded goals"),
        ("shorthandedPoints", "shorthanded points"),
        ("gameWinningGoals", "game-winning goals"),
        ("otGoals", "overtime goals"),
        ("shots", "shots"),
        ("shootingPctg", "shooting percentage"),
        ("avgToi", "average time on ice"),
        ("faceoffWinningPctg", "faceoff win percentage"),
        # goalie
        ("gamesStarted", "games started"),
        ("wins", "wins"),
        ("losses", "losses"),
        ("otLosses", "overtime losses"),
        ("overtimeLosses", "overtime losses"),
        ("goalsAgainstAverage", "goals-against average"),
        ("savePercentage", "save percentage"),
        ("shutouts", "shutouts"),
        ("shotsAgainst", "shots against"),
        ("saves", "saves"),
        ("goalsAgainst", "goals against"),
    ]
    used = set()
    parts = []
    for key, name in mapping:
        if key in stats and stats[key] is not None and key not in used:
            used.add(key)
            val = stats[key]
            if "Pctg" in key or key in ("shootingPctg", "faceoffWinningPctg", "savePercentage"):
                val = fmt_pct(val)
            elif key == "goalsAgainstAverage":
                try:
                    val = f"{float(val):.2f}"
                except (TypeError, ValueError):
                    pass
            parts.append(f"{val} {name}")
    bits.append(", ".join(parts) + ".")
    return " ".join(bits)


def format_player(data, url, final_url, fetched_at):
    name = f"{loc(data.get('firstName'))} {loc(data.get('lastName'))}".strip()
    team = loc(data.get("fullTeamName")) or loc(data.get("currentTeamAbbrev"))
    abbr = data.get("currentTeamAbbrev") or ""
    pos = data.get("position") or ""
    number = data.get("sweaterNumber")
    paras = [source_paragraph(url, final_url, fetched_at)]

    bio = f"{name} is a {pos} for the {team} ({abbr})." if team else f"{name} plays {pos}."
    if number is not None:
        bio += f" Sweater number {number}."
    if not data.get("isActive", True):
        bio += " This player is not listed as active."
    height = height_in_feet(data.get("heightInInches"))
    if height and data.get("weightInPounds"):
        bio += f" Height {height} ({data.get('heightInInches')} inches), weight {data.get('weightInPounds')} pounds."
    shoots = data.get("shootsCatches")
    if shoots:
        bio += f" Shoots/catches { {'L': 'left', 'R': 'right'}.get(shoots, shoots) }."
    born = birthplace(data)
    if data.get("birthDate") or born:
        bio += f" Born {data.get('birthDate') or ''}{' in ' + born if born else ''}."
    bio += f" Player ID {data.get('playerId')}."
    paras.append(bio)

    draft = data.get("draftDetails") or {}
    if draft:
        paras.append(
            f"{name} was drafted in {draft.get('year')} by {draft.get('teamAbbrev')}, "
            f"round {draft.get('round')}, pick {draft.get('pickInRound')} of that round "
            f"(overall pick {draft.get('overallPick')})."
        )

    featured = data.get("featuredStats") or {}
    season = season_label(featured.get("season")) if featured.get("season") else "the current season"
    reg = (featured.get("regularSeason") or {})
    if reg.get("subSeason"):
        paras.append(format_stats_block(f"{name}'s {season} regular-season stats:", reg["subSeason"]))
    career = data.get("careerTotals") or {}
    if career.get("regularSeason"):
        paras.append(format_stats_block(f"{name}'s NHL regular-season career totals:", career["regularSeason"]))
    if career.get("playoffs"):
        paras.append(format_stats_block(f"{name}'s NHL playoff career totals:", career["playoffs"]))

    nhl_seasons = [
        row for row in (data.get("seasonTotals") or [])
        if row.get("leagueAbbrev") == "NHL"
    ]
    if nhl_seasons:
        lines = [f"{name}'s NHL season-by-season record:"]
        for row in nhl_seasons:
            kind = GAME_TYPE.get(row.get("gameTypeId"), f"game type {row.get('gameTypeId')}")
            team_name = loc(row.get("teamName")) or loc(row.get("teamCommonName")) or ""
            bits = [
                season_label(row.get("season")),
                kind,
                team_name,
                f"{row.get('gamesPlayed')} GP",
            ]
            if "goals" in row and "assists" in row:
                bits.append(f"{row.get('goals')}-{row.get('assists')}-{row.get('points')}")
            elif "wins" in row:
                bits.append(f"{row.get('wins')} W")
            if row.get("plusMinus") is not None:
                bits.append(f"plus-minus {row.get('plusMinus')}")
            if row.get("avgToi"):
                bits.append(f"TOI {row.get('avgToi')}")
            lines.append("- " + ", ".join(b for b in bits if b) + ".")
        # Keep each season its own paragraph if the combined list would be windowed.
        seasons = [line[2:].rstrip(".") + "." if line.startswith("- ") else line for line in lines[1:]]
        blob = lines[0] + " " + " ".join(seasons)
        if len(blob) <= 1400:
            paras.append(blob)
        else:
            paras.append(lines[0])
            paras.extend(seasons)

    last5 = data.get("last5Games") or []
    if last5:
        lines = [f"{name}'s last {len(last5)} games:"]
        for g in last5:
            flag = {"H": "vs", "R": "at"}.get(g.get("homeRoadFlag"), "vs")
            lines.append(
                f"{g.get('gameDate')} {flag} {g.get('opponentAbbrev')}: "
                f"{g.get('goals')} goals, {g.get('assists')} assists, {g.get('points')} points, "
                f"{g.get('shots')} shots, TOI {g.get('toi')}."
            )
        paras.append(" ".join(lines))

    awards = data.get("awards") or []
    if awards:
        parts = []
        for award in awards:
            trophy = loc(award.get("trophy"))
            years = []
            for s in award.get("seasons") or []:
                years.append(season_label(s.get("seasonId") or s.get("season")))
            if trophy:
                parts.append(f"{trophy} ({', '.join(years)})" if years else trophy)
        if parts:
            paras.append(f"{name}'s awards: " + "; ".join(parts) + ".")
    return paras, name


def format_scores(data, url, final_url, fetched_at):
    date = data.get("currentDate") or "unknown date"
    games = data.get("games") or []
    paras = [
        source_paragraph(url, final_url, fetched_at),
        f"NHL scores for {date}. This snapshot has {len(games)} games. "
        f"Previous date {data.get('prevDate')}; next date {data.get('nextDate')}.",
    ]
    for g in games:
        away, home = g.get("awayTeam") or {}, g.get("homeTeam") or {}
        state = g.get("gameState") or ""
        state_bit = f" Game state: {state}."
        if state == "OFF":
            state_bit = " The game is final."
        elif state == "FUT":
            state_bit = " The game has not started."
        period = g.get("periodDescriptor") or {}
        period_bit = ""
        if period.get("periodType") and period.get("number"):
            period_bit = f" Ended after period {period.get('number')} ({period.get('periodType')})."
        venue = loc(g.get("venue"))
        venue_bit = f" Venue: {venue}." if venue else ""
        sog_bit = ""
        if away.get("sog") is not None or home.get("sog") is not None:
            sog_bit = f" Shots on goal: {away.get('abbrev')} {away.get('sog')}, {home.get('abbrev')} {home.get('sog')}."
        paras.append(
            f"{loc(away.get('name') or away.get('placeName') or away.get('abbrev'))} ({away.get('abbrev')}) "
            f"{away.get('score')} at {loc(home.get('name') or home.get('placeName') or home.get('abbrev'))} "
            f"({home.get('abbrev')}) {home.get('score')}, {g.get('gameDate')}.{state_bit}{period_bit}{venue_bit}{sog_bit}"
        )
    return paras


def et_from_utc(start_utc, offset=""):
    """Convert a startTimeUTC stamp to America/New_York, with a fallback offset."""
    if not start_utc:
        return ""
    try:
        # e.g. 2026-12-03T00:30:00Z
        dt = datetime.fromisoformat(start_utc.replace("Z", "+00:00")).astimezone(TZ)
        return dt.strftime("%Y-%m-%d %I:%M %p %Z").lstrip("0").replace(" 0", " ")
    except ValueError:
        return start_utc


def format_schedule(data, url, final_url, fetched_at):
    week = data.get("gameWeek") or []
    paras = [
        source_paragraph(url, final_url, fetched_at),
        f"NHL weekly schedule snapshot with {data.get('numberOfGames')} games. "
        f"Regular season runs {data.get('regularSeasonStartDate')} to {data.get('regularSeasonEndDate')}. "
        f"Previous week starts {data.get('previousStartDate')}; next week starts {data.get('nextStartDate')}.",
    ]
    for day in week:
        date = day.get("date")
        dow = day.get("dayAbbrev") or ""
        games = day.get("games") or []
        if not games:
            paras.append(f"{dow} {date}: no games scheduled.")
            continue
        lines = [f"{dow} {date}: {len(games)} games."]
        for g in games:
            away, home = g.get("awayTeam") or {}, g.get("homeTeam") or {}
            when = et_from_utc(g.get("startTimeUTC"))
            venue = loc(g.get("venue"))
            state = g.get("gameState") or ""
            a = f"{loc(away.get('placeName'))} {loc(away.get('commonName'))} ({away.get('abbrev')})".strip()
            h = f"{loc(home.get('placeName'))} {loc(home.get('commonName'))} ({home.get('abbrev')})".strip()
            extra = f" {when}." if when else "."
            if venue:
                extra = f" {when} at {venue}." if when else f" at {venue}."
            if state and state not in ("FUT",):
                extra += f" Game state: {state}."
            lines.append(f"{a} at {h}.{extra}")
        paras.append(" ".join(lines))
    return paras


def format_draft(data, url, final_url, fetched_at):
    year = data.get("draftYear")
    picks = data.get("picks") or []
    state = data.get("state") or "unknown"
    paras = [
        source_paragraph(url, final_url, fetched_at),
        f"NHL Entry Draft {year}. The draft state reported by the API is '{state}'. "
        f"This file lists {len(picks)} picks across rounds "
        f"{', '.join(str(r) for r in data.get('selectableRounds') or sorted({p.get('round') for p in picks}))}.",
    ]
    by_round = {}
    for p in picks:
        by_round.setdefault(p.get("round"), []).append(p)
    for rnd, group in by_round.items():
        group = sorted(group, key=lambda p: p.get("overallPick") or 0)
        lines = [f"Round {rnd} ({len(group)} picks):"]
        for p in group:
            name = f"{loc(p.get('firstName'))} {loc(p.get('lastName'))}".strip() or "unannounced"
            team = loc(p.get("teamName")) or p.get("teamAbbrev")
            pos = p.get("positionCode") or ""
            club = p.get("amateurClubName") or ""
            league = p.get("amateurLeague") or ""
            amateur = f" from {club}" + (f" ({league})" if league else "") if club else ""
            lines.append(
                f"Overall pick {p.get('overallPick')} ({p.get('teamAbbrev')}, pick {p.get('pickInRound')}): "
                f"{name} ({pos}) to the {team}{amateur}."
            )
        # One paragraph per pick so retrieval can cite a single selection.
        paras.append(lines[0])
        paras.extend(line.rstrip(".") + "." for line in lines[1:])
    return paras


# --- driver -----------------------------------------------------------------

def slug(text):
    out = []
    for ch in (text or "").lower():
        if ch.isalnum():
            out.append(ch)
        elif ch in " -_'." and (not out or out[-1] != "-"):
            out.append("-")
    return "".join(out).strip("-") or "unknown"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        default=None,
        help="Directory for the .txt files (default: api/data next to this script). Pass a path to override.",
    )
    parser.add_argument("--leader-limit", type=int, default=10, help="How many names per leader category (default 10).")
    parser.add_argument(
        "--max-players",
        type=int,
        default=10,
        help="How many player landing pages to fetch from the player spotlight (default 10).",
    )
    args = parser.parse_args()

    out = Path(args.out) if args.out else DEFAULT_OUT
    out.mkdir(parents=True, exist_ok=True)
    fetched_at = now_et()
    written = []
    failures = []

    def record_fail(label, url, exc):
        msg = f"{label}: {url} -> {type(exc).__name__}: {exc}"
        failures.append(msg)
        print("FAILED", msg, file=sys.stderr)
        traceback.print_exc()

    # 1) Standings — also the source of the 32 team abbreviations for rosters.
    standings_url = f"{WEB}/v1/standings/now"
    try:
        data, final = http_get(standings_url)
        paras, teams = format_standings(data, standings_url, final, fetched_at)
        written.append(write_txt(out / "nhl-standings.txt", paras))
        print(f"standings: {len(teams)} teams -> {written[-1].name}")
    except Exception as exc:
        teams = []
        record_fail("standings", standings_url, exc)
    polite()

    team_names = {loc(t.get("teamAbbrev")): loc(t.get("teamName")) for t in teams}

    # 2) All current rosters.
    for abbr in sorted(team_names):
        url = f"{WEB}/v1/roster/{abbr}/current"
        try:
            data, final = http_get(url)
            paras = format_roster(team_names[abbr], abbr, data, url, final, fetched_at)
            written.append(write_txt(out / f"roster-{abbr.lower()}.txt", paras))
            n = sum(len(data.get(k) or []) for k in ("forwards", "defensemen", "goalies"))
            print(f"roster {abbr}: {n} players -> {written[-1].name}")
        except Exception as exc:
            record_fail(f"roster {abbr}", url, exc)
        polite()

    # 3) Skater and goalie leaders.
    for kind, path, filename in (
        ("skater", f"/v1/skater-stats-leaders/current?limit={args.leader_limit}", "nhl-skater-leaders.txt"),
        ("goalie", f"/v1/goalie-stats-leaders/current?limit={args.leader_limit}", "nhl-goalie-leaders.txt"),
    ):
        url = WEB + path
        try:
            data, final = http_get(url)
            paras = format_leaders(kind, data, url, final, fetched_at, args.leader_limit)
            written.append(write_txt(out / filename, paras))
            print(f"{kind} leaders -> {written[-1].name}")
        except Exception as exc:
            record_fail(f"{kind} leaders", url, exc)
        polite()

    # 4) A modest set of player bios: the player-spotlight list.
    spotlight_url = f"{WEB}/v1/player-spotlight"
    player_ids = []
    try:
        spotlight, spot_final = http_get(spotlight_url)
        if isinstance(spotlight, list):
            player_ids = [p.get("playerId") for p in spotlight if p.get("playerId")]
            print(f"player spotlight: {len(player_ids)} ids (resolved {spot_final})")
        else:
            print("player spotlight: unexpected shape", type(spotlight).__name__, file=sys.stderr)
    except Exception as exc:
        record_fail("player spotlight", spotlight_url, exc)
    polite()

    for pid in player_ids[: args.max_players]:
        url = f"{WEB}/v1/player/{pid}/landing"
        try:
            data, final = http_get(url)
            paras, name = format_player(data, url, final, fetched_at)
            fname = f"player-{pid}-{slug(name)}.txt"
            written.append(write_txt(out / fname, paras))
            print(f"player {name} ({pid}) -> {fname}")
        except Exception as exc:
            record_fail(f"player {pid}", url, exc)
        polite()

    # 5) Daily scores and the current week schedule.
    for label, path, filename, formatter in (
        ("scores", "/v1/score/now", "nhl-scores.txt", format_scores),
        ("schedule", "/v1/schedule/now", "nhl-schedule.txt", format_schedule),
    ):
        url = WEB + path
        try:
            data, final = http_get(url)
            paras = formatter(data, url, final, fetched_at)
            written.append(write_txt(out / filename, paras))
            print(f"{label} -> {written[-1].name}")
        except Exception as exc:
            record_fail(label, url, exc)
        polite()

    # 6) Completed draft picks for the year /draft/picks/now resolves to.
    picks_now = f"{WEB}/v1/draft/picks/now"
    try:
        data, final = http_get(picks_now)
        year = data.get("draftYear")
        # /now resolved to a single round in testing; /{year}/all has every round.
        if year:
            all_url = f"{WEB}/v1/draft/picks/{year}/all"
            polite()
            data, final_all = http_get(all_url)
            paras = format_draft(data, all_url, final_all, fetched_at)
            # Mention the /now hop in the source line of a short extra paragraph if it differed.
            if final and final.rstrip("/") != all_url.rstrip("/"):
                paras.insert(1, source_paragraph(picks_now, final, fetched_at).replace("Source:", "Also checked:"))
        else:
            paras = format_draft(data, picks_now, final, fetched_at)
        written.append(write_txt(out / "nhl-draft-picks.txt", paras))
        print(f"draft picks -> {written[-1].name}")
    except Exception as exc:
        record_fail("draft picks", picks_now, exc)

    print()
    print(f"Wrote {len(written)} files under {out.resolve()}")
    if failures:
        print(f"{len(failures)} failed request(s):", file=sys.stderr)
        for msg in failures:
            print(" -", msg, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
