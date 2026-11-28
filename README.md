<p align="center"><sub>Lift Intelligence</sub></p>

<h1 align="center">Train smarter<br>Grow stronger</h1>

<p align="center">From workout data to AI-powered training reports</p>

![Hevy sends a webhook to the Cloudflare Worker, which fetches the session through the Hevy API. The Fitness Agent loads your history, compares the session, analyzes it with AI and evaluates your metrics and trends against previous reports. Gmail sends a private link to your Lift Intelligence report.](docs/architecture/diagrams/lift-intelligence.svg)

The agent helps you understand how your training is progressing. When you finish a session in Hevy, you get an email with a link to an interactive Lift Intelligence report.

The report compares the session with your history and highlights what matters: personal records, volume changes and stalled exercises. An AI-generated analysis evaluates your training metrics, both for the session and against previous reports, and explains how your progress is evolving.

![Lift Intelligence features: a Gmail notification when your report is ready, evidence-backed claims, AI workout summaries, trend analysis, performance change, exercise analysis, opportunities from your personal AI coach, the coach's final verdict, Hevy integration and pattern recognition.](docs/architecture/diagrams/lift-intelligence-features.svg)

## Try the report

Generate the Lift Intelligence preview with synthetic data. It works without Hevy or Gmail credentials. Use Python 3.12 and Node.js 22.18 or later.

```sh
npm ci --prefix frontend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-agent.txt
.venv/bin/python -m fitness_agent coach preview
```

The command opens the React interface of the private report in your browser with a sample session.

![Full Lift Intelligence report in light theme for a synthetic Upper Body session: performance change, executive intelligence, muscle distribution and workload history, workout heart rate, exercise intelligence, progressive overload, trends and the coach's final verdict](docs/architecture/diagrams/lift-intelligence-report-upper-body.png)

The image uses fictional data: an Upper Body session from a fictional lifter with five years of training across a five-day split, with simulated Apple Health heart rate and sample coach commentary. Reproduce it with `.venv/bin/python -m fitness_agent coach preview --fixture synthetic-upper`.

## Connect your account

Basic sync requires Python 3.10 or later and Hevy Pro. It runs on the Python standard library.

1. Generate an API key at <https://hevy.com/settings?developer>.
2. From this project's terminal, run:

   ```sh
   python3 -m fitness_agent setup
   ```

3. Paste the key into the hidden field. It is validated with Hevy and saved to `.env` with `600` permissions, excluded from Git. Don't paste it into the chat.
4. Download your routines and history:

   ```sh
   python3 -m fitness_agent sync
   ```

You can also set `HEVY_API_KEY` in the environment or copy `.env.example` to `.env`. The environment variable takes precedence.

### Output

Sync reviews **B - Lower**, **D - I Am The Shadows** and **E - Redemption (Now or Never)**. The per-workout report accepts workouts from any routine.

- `data/snapshot.json`: the three full routines, their sessions from the last 12 weeks and the catalog of exercises used. It keeps the notes, sets, weights, reps, RPE, rest times and supersets that Hevy provides.
- `data/review.md`: a summary of the programming, observed frequency, sets per primary muscle and missing fields in D. It applies `data/preferences.json` if present: it separates planned sets from those kept only as reference (omissions), and flags rest times or ordering in D that differ from what was agreed. It compares the last two D sessions per exercise: loads in kg and lb, reps at equal load, sets outside the planned range and changes in conditions.

An invalid `preferences.json` stops `sync` before querying Hevy and keeps the previous download.

The files contain personal information and are excluded from Git. Each run replaces the previous download. The command performs a manual sync.

## New workouts via webhook

The receiver on **Cloudflare Workers + D1** stores new workouts from the moment you enable the subscription in Hevy. Routine and history sync runs separately on your machine. [Worker deployment](cloudflare/README.md)

The Worker stores the notification before responding with 200, fetches the workout by ID in the background and recovers pending ones with a cron.

To download the workouts the webhook received:

```sh
python3 -m fitness_agent pull
```

It reads `READ_API_AUTH` from the environment or `.env`. It adds workouts to `data/cloud-workouts.json` by ID and saves the cursor to `data/cloud-cursor.json` only after writing them; if interrupted, the next run repeats the page without duplicating. `CLOUD_API_URL` lets you use a different Worker.

## Per-workout report

```sh
python3 -m fitness_agent report                 # downloads what the webhook received and reports new workouts
python3 -m fitness_agent report --workout <ID>  # a specific Hevy workout, from any routine
```

Generates `data/reports/<id>.md` and `.json`. It finds the previous session of each exercise in your Hevy history, separates warm-ups, respects omissions and flags conditions that invalidate a comparison. Figures and missing data are computed locally. For the interactive version, use [Lift Intelligence](#lift-intelligence-by-email).

Each report stores the analysis version and a fingerprint of the workout: repeating the command doesn't duplicate it, and it's regenerated only if Hevy shows an edit or the version changes. `--force` regenerates it anyway. If a received workout is no longer in Hevy, the report says so.

## Lift Intelligence by email

The agent publishes the report on Cloudflare. The report is built from the metrics computed in Python. Gmail sends the signed link to the report. If there is a heart-rate capture, the report includes the original chart.

To enable the full flow, set up the [preview dependencies](#try-the-report) and configure `READ_API_AUTH`, `CHART_UPLOAD_AUTH`, `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` in `.env`. Authorize Gmail from the project root. [Example variables](.env.example)

```sh
.venv/bin/python -m fitness_agent coach gmail-auth
```

```sh
.venv/bin/python -m fitness_agent coach preview --fixture b-lower --no-browser --out /tmp/b-lower.html
.venv/bin/python -m fitness_agent coach run --workout <ID> --dry-run --deterministic
.venv/bin/python -m fitness_agent coach status
```

`preview` without a fixture uses synthetic data. With `--fixture b-lower` it reads a private capture in `data/coach/llm-input-b-lower.json`. `coach run --dry-run` generates local HTML with the same view as the signed link. To keep a workout's heart rate, run `heart-rate <ID> --username <user>` while it is still the latest on the public profile. For that command, set `HEVY_WEB_API_KEY` to Hevy Web's public client identifier. The actual exercise order requires set-completion timestamps. The coach uses previous captures already in `data/heart-rate/`.

To process pending sessions and send the report, run `coach run --deterministic` with the virtual environment. `data/coach/<id>.json` records the context and delivery state. `analyzed` allows retrying a confirmed failure. `sent`, `sending` and `uncertain` prevent another automatic send. Credentials and OAuth sessions stay in `.env`, excluded from Git. `coach gmail-auth` saves the session and the coach updates the tokens when they are refreshed. To import a token authorized with `gmail.send`, use `coach config --gmail-token-file <path>`.

## Change a routine with a backup

```sh
python3 -m fitness_agent routine export "D - I Am The Shadows"
# edit data/routines/<id>.json
python3 -m fitness_agent routine apply data/routines/<id>.json            # dry run: shows differences
python3 -m fitness_agent routine apply data/routines/<id>.json --confirm  # applies in Hevy
```

`apply` validates the file and checks that the routine is still at the exported version; finishing a workout also updates it, so export right before editing. With `--confirm` it saves the previous state to `data/changes/`, writes with `PUT /v1/routines/{id}` and reads the routine back to verify the result. It is the project's only write.

## Gym space (3D)

Install the frontend dependencies with `npm ci --prefix frontend` before opening the editor.

```sh
python3 -m fitness_agent gym space   # opens the 3D floor plan in the browser to place machines
```

Opens a page on `127.0.0.1` to place machines on the gym floor plan. The list offers every machine in the Hevy catalog grouped by physical machine (40 models: leg press, cable, pec deck, lat pulldown, Smith, dumbbells…), each with its 3D model and the Hevy exercises done on it. When you add a machine you drag it across the floor, rotate it with `R` and choose which exercises it supports. Stations from your routines that aren't on the plan yet appear separately, and placing them merges those that use the same machine. It saves to `data/gyms.json` with validation, one backup per session in `data/changes/` and a rejection if the file changed outside the page.

**Plan: rooms and doors** mode works like a painting game, without drawing lines or vertices:

1. **Rooms:** in the panel, pick a room or create one with **+ New room** (free weights, cardio, locker room…) and type its name.
2. **Paint:** with 🖌️ Paint or ▭ Rectangle you paint its cells on the grid; each cell is 1 m × 1 m. With 🧽 Erase you remove cells that aren't part of the gym, so an L-shaped or other irregular space keeps its real outline. **Lot size** sets the rectangle you paint in.
3. **Doors:** with 🚪 Doors, tap the wall (dark line) between two rooms to open or close a 1 m door; tapping the wall next to it makes it wider.

Walls appear automatically between different rooms. A room without the **Walls** checkbox is just a marked zone inside an open hall, and you can walk freely to its neighbors. ⌘/Ctrl+Z undoes and ⇧⌘/Ctrl+Shift+Z redoes.

The painted plan (`layout.grid`) produces what the graph and `gym path` use: the outline, one section per room and the walls between rooms with their doors. Each machine shows its section, and those outside the outline or on top of a wall are flagged for review. If the plan isn't usable yet (separate parts, or two parts touching only at a corner), the page says what to fix and doesn't save it.

Hevy doesn't offer 3D models: the models are drawn with three.js from the classification in `fitness_agent/machines.py`. Three.js is compiled locally with the frontend. The plan and inventory are served on loopback. The catalog is downloaded the first time to `data/exercise-catalog.json` and updated with `gym catalog`.

## Proximity graph

```sh
python3 -m fitness_agent gym graph   # distances between placed machines and proposed order per routine
```

It's a separate feature from the 3D space. Using the saved positions, it connects stations within 6 m walking distance (`settings.near_meters` for each gym). If the gym has a drawn shape, the distance is the shortest path inside the outline, going around walls and through doors (`fitness_agent/layout.py`); without a shape, it's a straight line. Machines outside the outline aren't included in the graph, two rooms without a door between them stay disconnected, and the report lists which machines are in each section. It reports nearby groups and computes the meters walked for B, D and E. For B and E it proposes an order that moves the busiest machines earlier and shortens the route without straying from the current order. D keeps the agreed order. Typical occupancy is noted per station in `busy` (0 to 3). Details go to `data/gym-graph.json`; the proposals don't change Hevy.

## 3D route

```sh
python3 -m fitness_agent gym path   # opens each routine's route over the machines in the browser
```

It's another page, separate from `gym space` and read-only (port 8766 by default, so both can be open at once). It shows the placed machines with their 3D models, the proximity graph on the floor and, per routine, the route as numbered glowing arcs from the first to the last exercise. The ring around each machine shows its typical occupancy.

Being next to each other isn't being close: with a drawn shape, each leg of the routine and each graph edge follows the walking path through doors instead of crossing walls. Machines on both sides of a wall are joined with red dashes and listed under **Next to each other, but separated by a wall**, with straight-line and walking meters (or "no path" if there's no door). They don't count as close or for the proposed order. Without a drawn shape, the page warns that distances are straight-line and don't know about walls.

- **Current / Proposed / Compare:** the routine's order, the one `gym graph` proposes or both overlaid, with the meters for each and where each exercise was before.
- **Walk through:** a light moves from machine to machine with the camera following it; the arrows step forward and clicking a step or a machine focuses it.
- **Reload:** re-reads `data/gyms.json` after saving changes in `gym space`.

The calculations are those of `gym graph`; the page saves nothing. `#routine=e&mode=compare&view=top` in the URL opens a routine, a mode and the top view directly.

`gym init` creates `data/gyms.json` from the routines and `gym check` validates it and counts zone changes.

## A different history window

To download a different number of weeks with `sync`:

```sh
python3 -m fitness_agent sync --weeks 8
```

The download queries every page of the history to filter by date without relying on the server's order. It only saves sessions of the selected routines within the window.

## Local history copy

```sh
python3 -m fitness_agent store backfill   # full Hevy history and exercise catalog into data/fitness.db
python3 -m fitness_agent store import     # copy existing data/ files (webhook workouts, heart rate, coach ledgers)
python3 -m fitness_agent store push       # upload summaries, catalog and each routine's latest session to the Worker
python3 -m fitness_agent store status
```

`data/fitness.db` is the complete on-premise copy in SQLite (`600` permissions, excluded from Git): workouts, catalog, heart-rate captures, every report version and delivery state. Workouts no longer in Hevy are marked as deleted, not removed. [What stays local and what goes to the cloud](docs/architecture/data-storage.md)

## Review criteria

Routine selection requires the full name; it tolerates case, spaces, dash variants and emoji decorations. If one is missing or names are duplicated, it reports the problem before generating files. You can adjust the `ACTIVE_ROUTINES` list in `fitness_agent/hevy.py` if the names change.

Sessions are linked by `routine_id`. When that field is missing, the exact title is accepted as a provisional link and flagged for review. These title-based links aren't included in volume per muscle. Warm-ups are excluded from the working count. Sets are attributed only to Hevy's primary muscle; indirect work isn't estimated and different set types aren't compared as equivalent.

The review is descriptive: it doesn't diagnose plateaus, invent loads or automatically generate an AI-improved routine. For a personalized proposal for D, the downloaded data is reviewed and available days, weekly order, time per session, equipment and limitations are filled in.

The Python client makes `GET` requests and a single write, `routine apply --confirm`, with version checking, backup and read-back. The API key may also allow changes in Hevy: keep it local and private. Official documentation: <https://api.hevyapp.com/docs/>.

## Documentation

- [Architecture](docs/architecture/overview.md) and [webhook sequence](docs/architecture/diagrams/workout-ingestion.svg).
- [Hevy integration](docs/integrations/hevy.md) and [Worker and gym API](docs/integrations/worker.md).
- [Operations and troubleshooting](docs/operations/runbook.md), [frontend](frontend/README.md) and [report design](DESIGN.md).
- [Documentation index](docs/README.md), [training preferences](docs/business/training-preferences.md) and [backlog](docs/backlog.md).

## Verification

Use Node.js 22.18 or later to build and test the frontend and the Worker.

```sh
npm ci --prefix frontend
npm ci --prefix cloudflare
npm --prefix frontend run build:gym
.venv/bin/python -m unittest discover -s tests -v
npm --prefix cloudflare test
npm --prefix frontend test
npm --prefix cloudflare run typecheck
npm --prefix frontend run build:report
```

The tests cover pagination, authentication without exposing keys, retries, routine selection, dates, ambiguous links, warm-up exclusion, preferences, Cloudflare download, reports, routine changes, the analyst agent (graph, validation, retries, email idempotency and HTML), inventory, machine classification, 3D space and the proximity graph, using mocked responses. To verify real access to your account you need to configure the credential.
