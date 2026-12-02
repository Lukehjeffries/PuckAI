# NHL API corpus builder

Luke's piece of the PuckAI group project: pull live NHL data and write it as plain `.txt` files that the existing RAG pipeline can index. Nothing here talks to Ollama or Chroma directly.

The endpoints come from the unofficial reference [Zmalski/NHL-API-Reference](https://github.com/Zmalski/NHL-API-Reference). There are two NHL hosts. This script uses **api-web.nhle.com**, which is what nhl.com itself calls for standings, rosters, leaders, player pages, scores, the schedule, and draft picks. `api.nhle.com/stats/rest` was probed (see caveats) and is not used here.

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

From this `rag-lab/` directory. Python 3 only. No third-party packages (stdlib `urllib`).

```bash
python3 fetch_nhl_api.py
# or
python3 fetch_nhl_api.py --out corpus --leader-limit 10 --max-players 10
```

This writes a flat folder of `.txt` files into `corpus/`, one per standings snapshot, roster, leaders list, player bio, scores day, schedule week, and draft, **alongside** the existing rulebook section files. Each file starts with a Source paragraph naming the endpoint and the retrieval time in America/New_York, then blank-line-separated paragraphs.

The generated names (`nhl-*.txt`, `roster-*.txt`, `player-*.txt`) do not collide with the rulebook files (`section*.txt`, `glossary.txt`, `reference-tables.txt`). Re-run the script whenever you want a fresher snapshot; it overwrites the same API filenames only.

## How it plugs into `index.py`

`index.py` already does this:

- reads every `*.txt` and `*.md` in this flat `corpus/` directory (it does not walk subfolders)
- splits each file on blank lines (`\n\n`) into paragraphs
- windows any paragraph longer than 1500 characters
- upserts the chunks into the local Chroma collection `notes`

You do not need to change `index.py`. After a fetch (or after pulling this branch), rebuild the index from `rag-lab/`:

```bash
python3 index.py
```

Leave the existing `section*.txt`, `glossary.txt`, and `reference-tables.txt` in place. This PR does **not** update `chroma_db/`; each collaborator should rerun `index.py` locally so the new files are searchable. After a re-index, `rag_agent.py` can answer questions from both the rulebook and this NHL data, and it will cite filenames such as `nhl-standings.txt` or `roster-tor.txt`.

## Caveats

- This is an **unofficial, undocumented public API**. It can change or start requiring headers without notice. It needs no API key today.
- The Zmalski reference does not document a rate limit. The script sleeps 0.2s between calls and sends a simple User-Agent.
- `/v1/draft/rankings/now` still returns 2026 Central Scouting-style rankings, but `/v1/draft/picks/now` reports the 2026 draft as `state: over` (Gavin McKenna 1st overall to Toronto). The script therefore indexes **completed picks**, not the pre-draft ranking list. `/v1/draft/rankings/2027/1` returned 404 when tested on 2026-12-02.
- `GET https://api.nhle.com/stats/rest/en/leaders/skaters/points` works, but it is **all-time single-season** leaders (Wayne Gretzky, 215 points), not the current season. The current-season leaders from api-web are the ones in the corpus. `.../leaders/goalies/gaa` returned rows with `gaa: null`.
- `GET /v1/club-stats/TOR/now` returned HTTP 200 but listed Sergei Bobrovsky among Toronto's goalies, which looks wrong, so club-stats is not included in this modest run.
- Snapshots go stale. The files in this PR were generated on 2026-12-02 (America/New_York). Standings, scores, and leaders should be refreshed; the rulebook corpus does not.
