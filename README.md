<div align="center">

# Reality Check

### Did the AI see what really happened next?

**A world model imagines the next five seconds of a real street. We check it against what actually happened, and turn every miss into data worth collecting.**

[![Watch the trailer](docs/media/trailer-thumb.jpg)](https://youtu.be/dPg0tX5JUVw?si=Pka7DFCSAdt8cunU)

**[▶ Watch the 3.5-minute trailer on YouTube](https://youtu.be/dPg0tX5JUVw?si=Pka7DFCSAdt8cunU)**  ·  **[Live About page](https://reality-check-about.wasmer.app)**

`FastPAN2 world model` · `GPT-5.5 vision judge` · `Expo iOS app` · `FastAPI` · `MapLibre + OpenStreetMap` · `Wasmer Edge`

</div>

---

## What it is

Every self-driving car and every delivery robot is constantly imagining the next few seconds. **Reality Check measures how often that imagination is right.**

1. **Film:** anyone records a short street clip in the iPhone app, from car, bike or sidewalk-robot height. An on-screen agent guides the shot, and GPS pins it to the block.
2. **Predict:** Reactor's **FastPAN2** world model sees only the first frame plus the camera's own motion, and generates the next 5 to 10 seconds.
3. **Score:** a vision judge asks the same fixed questions of the prediction and of reality: people, vehicles, signals, path, end state. The answers give a 0 to 100 match score.
4. **Analyze:** AV, ADAS and robot teams see where the model fails, by scene, light, weather and OpenStreetMap road type, and replay **what-ifs** (brake at 1 s, brake at 2 s, change lanes).
5. **Bounty:** coverage gaps and low scores become paid bounties in the app (pilot estimates), so contributors film exactly what the model needs.

The whole loop, from upload to scored and mapped, takes about **35 seconds**. Describing the scene, the ego action and the real-clip answers all run in parallel with generation.

## The verdict

<p align="center"><img src="docs/media/verdict.gif" width="760" alt="AI imagined vs reality, match score 67"></p>

This is a real case filmed at sidewalk-robot height on Montgomery St, San Francisco. FastPAN2 correctly predicted that the person would step aside, but **it never imagined the car that crossed the robot's path.** Score: 67/100. This is the kind of miss the system exists to find.

## Phone app (iOS, Expo Go)

<table>
<tr>
<td align="center"><img src="docs/media/phone-agent.gif" width="260"><br><b>An agent guides every shot</b><br><sub>live tilt, pace and framing hints</sub></td>
<td align="center"><img src="docs/media/phone-street.gif" width="260"><br><b>Film the real street</b><br><sub>Street-View-style mini map with your character</sub></td>
</tr>
</table>

<p align="center">
<img src="docs/media/phone-dashboard.jpg" width="200" alt="Dashboard">
<img src="docs/media/phone-record-brief.jpg" width="200" alt="Record a clip">
<img src="docs/media/phone-recording-hint.jpg" width="200" alt="Recording with a hint">
<img src="docs/media/phone-recording-street.jpg" width="200" alt="Recording a crossing">
</p>

<sub>Real recordings of the app running on an iPhone, live on the street in San Francisco.</sub>

- **Dashboard:** total earned, clips, accuracy stats, today's progress, live bounty cards and recent checks.
- **Record now:** pick Sidewalk robot, Car or Bike, then read a short brief. The camera screen shows live directions from the accelerometer and GPS ("point the camera straight ahead, not at the ground"), an 8 to 20 s progress band, and a draggable, resizable mini map whose character walks your GPS trail.
- **Verdict and reward:** prediction vs reality, the score, and an animated "You earned +$1.50" card with the full breakdown. Rewards are a pilot ledger: estimates only, and the app says so.
- **Help chatbot:** answers questions about recording, scores, privacy, rewards and the current bounties.

## Web app for AV, ADAS and robot teams

<p align="center"><img src="docs/media/teams-dashboard.gif" width="760" alt="Team dashboard"></p>

**Team dashboard (`/teams.html`)** shows the miss rate per judge question (traffic signals miss 57% of the time on car clips), the score distribution, a scenario × conditions heatmap with coverage gaps, live bounties, a map, what-if outcome bars, a failure explorer and CSV export.

<p align="center"><img src="docs/media/analyst-chat.gif" width="760" alt="Analyst assistant"></p>

**Ask the data:** an analyst assistant grounded only in the scored clips. It cites clickable case IDs and flags small samples.

<table>
<tr>
<td><img src="docs/media/web-sfmap.jpg"><br><b>SF live map:</b> every clip is a pin coloured by score. Public-safe: it serves generated clips only, never real footage.</td>
<td><img src="docs/media/web-hub.jpg"><br><b>One hub:</b> live KPIs, open bounties and every tool behind one link.</td>
</tr>
</table>

### What-if replays

<p align="center"><img src="docs/media/whatifs.gif" width="900" alt="Three counterfactual replays"></p>

Each replay keeps the same start frame and the same seed, and changes only what the driver does. Each branch gets an outcome: clear, close or contact.

### 3D About page

<p align="center"><img src="docs/media/about-3d.gif" width="720" alt="3D About page"></p>

**[reality-check-about.wasmer.app](https://reality-check-about.wasmer.app)** has a perspective-tilted hero that follows the pointer. The forecast plays with an animated overlay of the robot's path, the agent it got right, the car it missed and the what-if branches. The page also covers phone illustrations, use cases and the business case.

## Sponsor tech and how we used it

| | How Reality Check uses it |
|---|---|
| **Reactor · FastPAN2** | The world model behind everything. Generations API (`POST /generations`) for every forecast, counterfactual and scenario. It uses the caption-edit + `raw` mode + **same seed** pattern for faithful what-ifs, never retries a POST, respects the 3-concurrent / 10-per-minute limits, and saves all results locally before the 48 h expiry. The API key lives only in the backend. |
| **OpenAI** | **GPT-5.5** vision judge on the Responses API with strict JSON schemas: scene description, ego-action extraction, per-question answers and end-state comparison. It also powers the help chatbot and the analyst assistant. **Whisper** transcribed the street demo, and **gpt-4o-mini-tts** voiced the trailer narrator. |
| **Wasmer Edge** | Hosts the public About page ([reality-check-about.wasmer.app](https://reality-check-about.wasmer.app)), deployed through the Wasmer MCP server (`deploy/about-site/`). |
| **Expo** | The iOS app on SDK 58 in Expo Go: expo-camera recording, expo-location GPS trail, expo-sensors tilt and shake hints, react-native-maps mini map, and expo-screen-orientation (portrait-first). |
| **OpenStreetMap + Overpass** | Map context for every pin (road class, footway, crossings) and street-sign intersection geocoding for imported clips. ODbL. |
| **MapLibre GL** | The SF live map, the worldwide robots map and the dashboard map. |
| **Wikimedia Commons / FrodoBots-2K / Mapillary** | Openly licensed dashcam, sidewalk-robot and street-level footage for the benchmark. Every source is recorded in `data/clips/SOURCES.txt`. |

## Architecture

```mermaid
flowchart LR
  A[iPhone app<br/>Expo Go] -- clip + GPS --> B[FastAPI backend]
  W[Web: hub, dashboard,<br/>SF map, evaluator] <--> B
  B -- first frame + prompt --> R[Reactor FastPAN2<br/>Generations API]
  R -- forecast video --> B
  B -- frames, questions --> J[GPT-5.5 judge]
  J -- answers + score --> B
  B -- map context --> O[OpenStreetMap<br/>Overpass]
  B --> D[(data/ cases,<br/>scores, rewards,<br/>bounties)]
```

| Path | What |
|---|---|
| `backend/` | FastAPI app, pipeline (parallel describe, generate and score), Reactor client, judge, map context, rewards, bounties, team analytics |
| `mobile/` | Expo iOS app: dashboard, recorder with live directions and mini map, rewards, help chat |
| `web/` | hub, team dashboard, evaluator, SF live map, 3D About page |
| `scripts/` | importers (Wikimedia SF, FrodoBots, Mapillary), setup and dev scripts, `trailer/` (how the trailer was made) |
| `deploy/about-site/` | the Wasmer Edge bundle for the public About page |

### How the trailer was made

`scripts/trailer/` is fully scripted:
- `record_web.js` records the web app with Playwright.
- `build.py` builds 24 ffmpeg segments: titles, lower thirds, a portrait-in-landscape layout for the street footage, and the verdict split screen.
- `score.py` synthesizes the cinematic score in NumPy: braams, taiko, string ostinato, risers and reverb, timed to the cuts.
- `vo.py` generates the narrator lines with TTS.
- `mix.py` ducks the music under the narrator and the street-demo voice, then masters to -15 LUFS.

## Business case: speculative, near term

**AV/ADAS scenario ideation and insurance "what-happens-next" visualization.**
- **Who pays:** smaller AV teams, ADAS suppliers, insurers, and telematics and driver-coaching firms.
- **What they buy:** "From this dashcam frame, show 5 plausible next 10 seconds if the driver brakes late."
- **Why it is speculative:** PAN 2 is not validated for safety-critical physics, it starts from a single frame, and NVIDIA Cosmos is a strong competitor.
- **The sellable piece is the scoring layer:** how often the model's crash / no-crash call matched reality, per scenario, condition and city block.

> Generated clips are illustrations: not evidence, and not a safety assessment. Rewards are pilot estimates, with no payouts.

---

# Technical docs

Reality Check tests a video world model (Reactor's **FastPAN2**) against real dashcam footage:

1. **Forecast check:** pick a frame from a real clip. FastPAN2 predicts the next 5 to 10 seconds from that one still image and a text prompt. A vision LLM judge then scores the prediction against the footage that actually followed.
2. **Counterfactual replay:** the same frame and seed, with a different action for the camera car ("brakes at 1 s", "brakes at 2 s", "steers left"). Each outcome is labelled `clear`, `close` or `contact`.
3. **Scenario catalog:** rare variations of an ordinary scene, exported as `catalog.json`.
4. **Accuracy table:** mean score by scene type, light and weather. **Map:** one pin per case, coloured by score.

> Generated illustration - not evidence, not a safety assessment. This tool measures how often one world model's forecast matched real traffic in the cases tested. It does not validate any AV or ADAS system.

## Setup

Quick path: `scripts/setup.sh` installs everything (Python env, Expo packages, checks), and `scripts/dev.sh` starts the backend and the Expo dev server. Details below.

Needs Python 3.10+ ([uv](https://docs.astral.sh/uv/)), plus `ffmpeg` and `ffprobe` on `PATH`.

```bash
uv venv --python 3.12 && uv pip install -r pyproject.toml
cp .env.example .env    # add REACTOR_API_KEY (rk_...) and OPENAI_API_KEY
```

The judge is a vision LLM. With `JUDGE_PROVIDER=openai` it uses OpenAI's Responses API with strict JSON schemas (default `gpt-5.5`). With `JUDGE_PROVIDER=anthropic` it uses Claude (default `claude-opus-5-5`, via `ANTHROPIC_API_KEY` or `ant auth login`). `JUDGE_MODEL` overrides the model for either.

## Run

```bash
# 1. one generation from the command line
.venv/bin/python -m backend.reactor_client data/some_case/start.png "Forward-facing dashcam view ..." --out data/test

# 2-3. forecast check end to end, no server
.venv/bin/python -m backend.cli forecast ~/clips/drive.mp4 --t0 12 --seconds 5 --source "own dashcam"

# 4. server + web page at http://localhost:8000
.venv/bin/uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

## iOS app (Expo Go)

`mobile/` is an Expo (TypeScript, SDK 58) app that runs in **Expo Go**, with no Xcode needed. It is portrait-first; recording and the side-by-side follow the phone (upright or sideways).

- **Screen 1:** pick a dashcam video, scrub, tap **Use this frame** (5 or 10 s). The video uploads natively from disk with a progress readout.
- **Screen 2:** the side-by-side with the score, a map of where the clip was filmed, and **What if?** (brake at 1 s, brake at 2 s, change lane left, plus an optional event that happens in every replay). Results get clear, close or contact labels and play side by side.

**Location is where the clip was filmed, not where you upload.** The server reads the location saved inside the video (iPhone `.mov`, Android `.mp4`), and that wins. Otherwise the app sends the video's location from Photos. Only if neither exists does it ask before using the phone's current position. Each case records which of these it used (`location_source`).

The backend URL comes from `EXPO_PUBLIC_API_URL`. The app holds no secrets. If Expo Go on the phone is signed in to Expo, the CLI must be too (`EXPO_TOKEN` in `.env`, or `npx expo login`).

```bash
cd mobile && npm install
echo "EXPO_PUBLIC_API_URL=http://$(ipconfig getifaddr en0):8000" > .env   # phone and Mac on the same Wi-Fi
npx expo start --lan            # scan the QR code with the iPhone camera, which opens Expo Go
```

The backend URL can also be changed inside the app (bottom of screen 1).

## SF live map

`http://<mac>:8000/sf.html` is a full-screen live map of San Francisco. It checks `/map/feed` every 5 s: new uploads appear as grey pins and turn green, amber or red when scored. It has car/robot filters, a **Blocks** view (about 250 m squares with the mean score, footway vs road from OpenStreetMap) and a side panel per clip.

**The map is public-safe by design.** `/map/feed` returns pins, scores, question ticks, map context and generated clips only. It never returns the uploaded footage, the start frame or the side-by-side, which contains real footage. The app asks for one-time consent saying exactly this before the first upload, and links to the map. The `/media` folder still serves everything to anyone on the network, so keep the backend on a private network.

URL options: `?bbox=W,S,E,N` shows another area, `?case=<id>` opens a clip, `?view=blocks` opens the block view. The page needs WebGL.

## Sidewalk delivery robots

`camera=robot` treats the clip as filmed by a small delivery robot: a low camera about 0.5 m up, moving at walking pace. The prompt says so, and the judge uses robot questions (path ahead, crossing agents, vehicles, robot motion, sidewalk vs road), robot scene types and robot what-ifs (stop, crawl, veer right). Robot scores answer different questions from car scores, so compare them within a camera (`/stats` → `camera`).

**FrodoBots-2K** (CC BY-SA 4.0): about 2,000 h of teleoperated sidewalk robots in more than 10 cities, with GPS. The parts are 6 to 95 GB each. The importer reads them with HTTP range requests and pulls only one 16.5 s front-camera segment per ride (about 3 MB). It picks a window where the control log shows the robot rolling steadily forward and pins the case at the dataset's GPS fix. **Faces are not blurred in this dataset: internal use only, never post.**

```bash
.venv/bin/python scripts/import_frodobots.py --part 0 --rides 5 --dry-run   # then drop --dry-run
```

## Street-level imagery (Mapillary)

`scripts/import_mapillary.py --bbox W,S,E,N --camera car` finds Mapillary sequences whose photos are no more than 2 s apart and stitches them at their real capture times into the "real" clip. Mapillary imagery is CC BY-SA 4.0, and Mapillary has already blurred faces and plates. It needs a free `MAPILLARY_TOKEN` in `.env`. Google Street View is not used: its terms do not allow building datasets from the imagery, and it has no time-ordered continuation.

## Map context (OpenStreetMap)

Every pinned case gets `map_context` from the public Overpass API (free, no key, ODbL): the nearest road class, whether the pin is on a mapped footway, the sidewalk tag, and the distance to a crossing. `/stats` → `map_road` groups accuracy by what the map says. Backfill with `.venv/bin/python -m backend.cli map-context`.

## Sharing clips

```bash
.venv/bin/python -m backend.cli share <case_id> --width 832 --blur "x,y,w,h@t1-t2"
```

This burns in the label, optionally downscales, and blurs the boxes you mark. **There is no automatic face or plate detection.** OpenCV's bundled detectors were tried and missed readable plates, so watch the whole clip before posting it. Prefer clips where nothing is readable.

## How a forecast is built and scored

- `clips.py` uses one shared ffmpeg filter (`scale=1248:704:force_original_aspect_ratio=increase,crop=1248:704`) for both `start.png` and the real continuation `real.mp4` (24 fps, no audio), so the two match frame for frame. If the dashcam burns in a timestamp or logo, pass `crop` (`w:h:x:y`). The crop is applied before scaling.
- **Prompts never leak the answer.** The forecast prompt holds only the visible scene and the camera car's own action. The judge reads that action from 6 frames of the real clip and is told never to mention other road users. What other road users do next is what the forecast is tested on.
- The judge answers the same fixed questions about each clip: lead vehicle, crossing agents, oncoming/side traffic, ego motion, signal state, and end state. It then compares the two final frames. **Score = 100 × (matching answers + end-state match) / (questions answered + 1).** A question answered "not visible" for both clips is skipped. The UI shows each question with a tick or a cross.
- Counterfactuals reuse the forecast's FastPAN2 caption. The judge edits only the camera car's actions and camera motion, the edit is checked (key order unchanged, event times cover 0 to N seconds with no gaps), and it is resubmitted in `raw` mode with the **same seed**. If the edit fails, the run falls back to rewrite mode with the same seed, and the UI says so.

## Rules the code enforces

- `REACTOR_API_KEY` stays in the backend `.env` only. It is never sent to the presigned URLs, the web page or a mobile app.
- `POST /generations` is never retried. At most 3 generations run at once, with at most 10 created per minute. A `402` stops all generation until the server restarts.
- All three result files (`output.mp4`, `last_frame.png`, `result.json`) are saved at once to `data/<case>/<variant>/`, because Reactor deletes them after 48 h. Clients only ever see local `/media/...` URLs.
- `rewrite_status: fallback_raw` triggers one fresh generation with the next seed.
- Moderated prompts show a plain "rephrase neutrally" message. Outcome wording stays neutral.

## Footage

Use only footage you have the right to use: your own dashcam clips or openly licensed datasets. Each case records its `source`. **Blur faces and number plates before posting any clip publicly.** For demos, prefer clips where none are readable.

## API

| Endpoint | |
|---|---|
| `POST /cases` | multipart `clip`, `t0`, `seconds`, `source`, optional `lat`, `lng`, `crop` → `{case_id}` |
| `GET /cases`, `GET /cases/{id}` | list / status, media URLs, score table |
| `POST /cases/{id}/counterfactuals` | `{"actions": [...]}` (max 3) |
| `POST /cases/{id}/scenarios` | `{"events": [...]}` or empty to let the judge propose 3 |
| `POST /cases/{id}/rerun` | re-run a failed forecast |
| `GET /stats`, `GET /pins`, `GET /export` | accuracy groups, map pins, full dataset |

## In-app recording, help assistant and rewards (iOS app)

- **Record now**: choose Sidewalk robot / Car / Bike, read the short directions, then record. The camera screen shows
  a timer with the 8–20 s target band and live tips from the accelerometer and GPS (turn sideways, point ahead not at
  the ground, hold steadier, walk at a normal pace, keep moving). It stops by itself at 20 s, with audio off. The pin is
  the phone's GPS while recording (`location_source = "phone GPS while recording in the app"`), unless the file itself
  carries a location.
- **Help**: a chat assistant (`POST /help/chat`) that only answers about recording, scores, the map, privacy and
  rewards. It runs on the backend with the judge's provider, so no key is in the app.
- **My rewards** (`GET /contributors/{id}/earnings`): a **pilot ledger with estimates only. Payouts are not live,
  and the app says so.** The contributor ID is random and stored on the phone. Rules: base amount per accepted clip
  (done and pinned), plus bonuses for SF, sidewalk-robot view, night/rain/fog, and hard cases (score under 50).
  There is a daily cap. Rates are set in `.env` (`REWARD_*`). To pay real money you still need identity/KYC, a payout
  provider, terms, and fraud and duplicate checks.

## One link: the hub (`/` → `/hub.html`)

The hub has tabs for the overview (live KPIs and open bounties), team dashboard, evaluator (`/index.html`), SF live map, robots worldwide, and the phone app (an Expo Go QR code for the same Wi-Fi). Tabs are deep-linkable with `#teams`, `#evaluator`, `#sf`, `#robots` and `#app`.

## Team dashboard for ADAS / AV / robot teams (`/teams.html`)

This is an internal page: case details include real footage. It has:
- **Filters:** camera, scene, light, weather, OSM road, location (SF/pinned), score band, missed question, and text search. Filters are kept in the URL hash, so a view can be shared as a link.
- **KPIs:** mean score, miss rate, weakest scenario (n≥3), what-if contact rate, and the share of clips geolocated.
- **Charts:**
  - "Where the model fails": the miss rate for each judge question, which can be clicked to drill in
  - the score histogram
  - a scenario × conditions heatmap, with coverage gaps hatched
  - collection priorities, which link to the contributor app's bonuses
  - a map
  - what-if outcomes by action
- **Failure explorer:** sorted worst first. Each row opens a drawer with the predicted vs real video, the judge's answers and the what-ifs. It also has CSV export of the current filter and the full JSON export.
- **Analyst assistant:** `POST /teams/chat` answers only from the current case data and is scoped to the visible filter. It cites case IDs, which are clickable, flags small samples, and makes no safety claims.

## Bounties (`GET /bounties`)

The dashboard's collection priorities are offered to contributors as bounties: a camera × scene × light × weather slice
with fewer than 5 clips, or a mean score under 60. The top 5 bounties per camera type are open at once. Each pays
`BOUNTY_BASE_CENTS` (100), plus `BOUNTY_LOW_SCORE_CENTS` (50) where the model scores low.
- **When a clip earns a bounty:** when the judge's scene tags match a bounty that was open at upload time. Clips
  uploaded before bounties launched don't earn them.
- **In the phone app:** bounties appear as cards on the dashboard. Tapping one opens the recorder with the right mode
  and that bounty's filming tip. A matched clip shows a "Bounty: …" line on its reward card.
- **On the team dashboard:** the priorities panel shows the same live list.

This is a pilot ledger: estimates only, no payouts.
