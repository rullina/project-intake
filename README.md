# Project intake

The [daily workflow](https://github.com/rullina/project-intake/actions/workflows/sync.yml) checks a fixed list of seven public repositories at 06:00 UTC. It adds missing issues and pull requests to a private GitHub project. It does not edit source repositories.

Run **Inventory check** by selecting `inventory_only` in the manual workflow form. This skips the private project entirely. A full run requires the repository Actions secret `PROJECT_TOKEN` with the classic `project` scope. Rotate it before expiry. Only trusted maintainers should have write access to this repository.

The last successful full run sets the checkpoint. A two-hour overlap catches delayed changes. An item removed manually during this overlap can reappear. Existing cards retain their status.

Run `python3 -m unittest -v` with Python 3.11 or newer to test against simulated data. The scheduled workflow runs only on the default branch. Keep the schedule enabled when GitHub sends inactivity notices.
