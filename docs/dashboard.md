# Dashboard

The operator page is a React app. Its source is in `Dashboard/` and the built page is in
`Gateway/static/dashboard/`, so the demo PC needs neither Node.js nor internet.

## First use

Create the only account once on the gateway PC:

```powershell
.\.venv\Scripts\python.exe scripts/setup_login.py
```

It is saved in `.tools/operator-login.json`, which stays off GitHub. The password itself is not stored, only a
scrypt hash. The gateway does not start without this file. Then start the gateway and open
<http://127.0.0.1:8000>.

## What is on the page

| Part | What it shows |
|---|---|
| Line | Each box is a real part with its number. It waits on the belt, is scanned in B, then goes to the accepted or rejected crate. The tower light shows the state, and B closes its eyes when it sleeps |
| Buttons | Only what makes sense now: Connect stations, Start batch, Pause, Resume or Stop |
| Live status | Both stations and the gateway: connected, awake or asleep, encrypted, firmware version |
| Latest parts | Part number, job number and result |
| What happened | Every event. A command shows delivered, accepted and completed separately |
| Settings (gear) | Batch and N/K rule, stations, sleep mode, firmware, sound |
| Benchmarking | The six protocol tests and their results |

Start batch sends the batch settings first when the stations do not have them yet.

## Sound

- While a batch runs, the page plays `Gateway/static/sounds/production.mp3` in a loop. A paused batch pauses it at the
  same place. Without that file a built-in tune plays. Choose either one, or none, in Settings.
- The track is "Local Forecast - Elevator" by Kevin MacLeod (incompetech.com), Creative Commons Attribution.
  Its license asks for this credit, so also name it in the report.
- When B falls asleep, the page plays a built-in tune. To use another sound, put `sleep.mp3` in
  `Gateway/static/sounds/`. Sound files stay off GitHub, so copy them when the gateway moves to another PC.
- Browsers allow sound only after the first click on the page.

## Sign-in

Every `/api` address and the live status need a signed-in session, except the sign-in itself. After five wrong
passwords the gateway refuses more tries for 30 seconds. A session lasts 12 hours. Both accepted and refused
sign-ins are in the event log. MQTT operators have their own accounts, see [MQTT](mqtt-operator.md).

Limit: the page uses plain HTTP. When the operator PC is not the gateway PC, the password crosses the local
network unencrypted, so use a password that is not used anywhere else.

## Change the page

```powershell
npm install --prefix Dashboard
npm run build --prefix Dashboard
```

`scripts/preview_dashboard.py` shows the page with simulated stations on port 8010, for design work without the
boards. Nothing from the preview is evidence. The earlier page is still at `/classic`.
