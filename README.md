# Project intake

Scheduled intake is **disabled**. Keep it off unless the owner explicitly requests a restart. An inactivity notice or a cron entry grants no such permission.

## Offline tests

Run `python3 -m unittest -v` with Python 3.11 or newer. Tests use simulated data without credentials, live project access or a workflow run.

## If explicitly resumed

The [workflow](https://github.com/rullina/project-intake/blob/main/.github/workflows/sync.yml) defines 06:00 UTC (09:00 Moscow) on the default branch. GitHub can delay runs. A manual run on `main` with **inventory_only** selected reads the seven public repositories without touching the project. **Unchecked is the default and allows writes.** Full intake requires the `PROJECT_TOKEN` Actions secret with the classic `project` scope. Restrict write access to trusted maintainers and rotate that credential before it expires.

The workflow adds missing issues and pull requests to a private GitHub project. It never edits the source repositories. The last successful full run sets the checkpoint. A two-hour overlap catches delayed changes and may restore a recently removed item. Existing cards keep their status.
