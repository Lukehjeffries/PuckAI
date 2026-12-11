# NHL API fetch script

Pull live NHL data and write it as plain `.txt` files. Python 3 only. No third-party packages (stdlib `urllib`). Nothing here talks to Ollama or Chroma.

The endpoints come from the unofficial reference [Zmalski/NHL-API-Reference](https://github.com/Zmalski/NHL-API-Reference). This script uses **api-web.nhle.com**, which is what nhl.com itself calls for standings, rosters, leaders, player pages, scores, the schedule, and draft picks. `api.nhle.com/stats/rest` was probed (see caveats) and is not used here.

## Endpoints used

| Endpoint | Why |
|---|---|
| `GET /v1/standings/now` | Current league, conference, and division standings for all 32 teams. |
| `GET /v1/roster/{team}/current` | Current roster (forwards, defensemen, goalies) for each team. |
| `GET /v1/skater-stats-leaders/current?limit=10` | Current-season skater leaders (points, goals, assists, and other categories). |
| `GET /v1/goalie-stats-leaders/current?limit=10` | Current-season goalie leaders (wins, GAA, save percentage, shutouts). |
| `GET /v1/player-spotlight` | Short list of featured player IDs, used to pick a modest set of bios. |
| `GET /v1/player/{id}/landing` | Player bio, draft history, current-season and career stats, recent games, awards. |
| `GET /v1/score/now` | Scores for the most recently completed (or in-progress) slate. |
| `GET /v1/schedule/now` | The current week of games, with start times. |
| `GET /v1/draft/picks/{year}/all` | Every pick from the draft year that `/v1/draft/picks/now` resolves to. |

`/now` and `/current` URLs 307-redirect to a dated or season-specific path (for example `/v1/standings/now` → `/v1/standings/2026-12-01`, and `/v1/roster/TOR/current` → `/v1/roster/TOR/20262027`). The script follows those redirects and writes the final URL into the Source line of each file.

## How to run

From the repository root, or from this `api/` directory. The default output directory is `api/data/` next to `fetch_nhl_api.py`, so the working directory does not matter and nothing is written outside `api/` unless you pass `--out`.

```bash
python3 api/fetch_nhl_api.py
# or, from api/
python3 fetch_nhl_api.py --leader-limit 10 --max-players 10
# write somewhere else
python3 api/fetch_nhl_api.py --out /tmp/nhl-snapshot
```

## Output

The script creates a flat folder of `.txt` files (it does not commit them):

- `nhl-standings.txt`, `nhl-skater-leaders.txt`, `nhl-goalie-leaders.txt`
- `nhl-scores.txt`, `nhl-schedule.txt`, `nhl-draft-picks.txt`
- `roster-{team}.txt` for each team abbreviation
- `player-{id}-{name}.txt` for the spotlight players (default 10)

Each file starts with a Source paragraph naming the endpoint and the retrieval time in America/New_York, then blank-line-separated paragraphs. Re-running overwrites the same filenames.

## Caveats

- This is an **unofficial, undocumented public API**. It can change or start requiring headers without notice. It needs no API key today.
- The Zmalski reference does not document a rate limit. The script sleeps 0.2s between calls and sends a simple User-Agent.
- `/v1/draft/rankings/now` still returns 2026 Central Scouting-style rankings, but `/v1/draft/picks/now` reports the 2026 draft as `state: over` (Gavin McKenna 1st overall to Toronto). The script therefore writes **completed picks**, not the pre-draft ranking list. `/v1/draft/rankings/2027/1` returned 404 when tested on 2026-12-02.
- `GET https://api.nhle.com/stats/rest/en/leaders/skaters/points` works, but it is **all-time single-season** leaders (Wayne Gretzky, 215 points), not the current season. The current-season leaders from api-web are the ones this script writes. `.../leaders/goalies/gaa` returned rows with `gaa: null`.
- `GET /v1/club-stats/TOR/now` returned HTTP 200 but listed Sergei Bobrovsky among Toronto's goalies, which looks wrong, so club-stats is not included.
- Snapshots go stale. Re-run the script when you want a fresher copy.

## Index the output in PuckAI

From the repository root, run `python api/fetch_nhl_api.py`, then `python rag-lab/index.py`. The index automatically reads these text files directly from `api/data/` as well as the NHL rulebook corpus. No copying or format conversion is needed. See the [repository README](../README.md) for refresh instructions and custom output directories.
