# Scheduling market-radar

Two options: `launchd` on macOS, `cron` on Linux (or macOS, if you prefer it).
Both call the same command: `python3 -m radar.run --config radar.yaml`. Neither
loads `.env` for you automatically, since neither macOS nor cron sources shell
profile files for scheduled jobs, so both examples below source it explicitly
before running.

Create the log directory once, since it is gitignored and neither scheduler
creates it for you:

```bash
mkdir -p state
```

## macOS: launchd

`com.example.market-radar.plist` has a `__REPO__` placeholder instead of a
literal path, since the correct path is wherever you cloned this repo, not
anything this repo can know in advance. `install.sh` fills it in for you.

1. Install and load it:

   ```bash
   bash schedule/launchd/install.sh
   ```

   This substitutes `__REPO__` with this clone's actual absolute path, copies
   the result to `~/Library/LaunchAgents/com.example.market-radar.plist`, and
   loads it. Safe to re-run (it unloads any existing copy first). To change the
   day or time, edit `StartCalendarInterval` in
   `schedule/launchd/com.example.market-radar.plist` before running the
   installer; `Weekday 0` is Sunday, `Hour`/`Minute` are 24-hour in the Mac's
   local timezone.

2. Test it immediately, without waiting for Sunday:

   ```bash
   launchctl start com.example.market-radar
   tail -f state/run.log
   ```

3. To stop and remove it:

   ```bash
   bash schedule/launchd/uninstall.sh
   ```

launchd runs missed jobs at the next opportunity if the Mac was asleep, but does
not catch up on jobs missed while it was fully powered off. If you need it to
run reliably on a machine that is regularly off overnight, cron on a small
always-on Linux box (or a cheap VM) is more dependable.

## Linux (or macOS): cron

1. Open your crontab:

   ```bash
   crontab -e
   ```

2. Paste the line from `schedule/cron.example`, with the path edited to your
   actual clone location:

   ```
   0 6 * * 0 cd /path/to/market-radar && set -a && . ./.env && set +a && /usr/bin/env python3 -m radar.run --config radar.yaml >> state/run.log 2>&1
   ```

3. Save and check it registered:

   ```bash
   crontab -l
   ```

4. Test it without waiting for Sunday by running the same command by hand:

   ```bash
   cd /path/to/market-radar && set -a && . ./.env && set +a && python3 -m radar.run --config radar.yaml
   ```

Cron's default timezone is the system timezone. If your cron supports it, you
can pin one explicitly with a `CRON_TZ=Australia/Sydney` line above the entry
(not all cron implementations honour this - check `man 5 crontab` on your system).

## Either way

- Both examples run against `radar.yaml` (your real config), not
  `radar.yaml.example`. Copy and edit that first.
- Both examples run live (no `--offline`, no `--dry-run`): they will make real
  HTTP requests and spend a real LLM call each time they run.
- If a run fails, both write to `state/run.log` (and `run.err.log` for launchd).
  Check there first before assuming the pipeline itself is broken: a single dead
  feed does not fail the run (see the fetch adapters' `continueOnFail` behaviour
  in the README design notes), but a bad API key or a malformed `radar.yaml`
  will.
