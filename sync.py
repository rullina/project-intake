"""One-way intake into the private rullina project. No repository writes."""
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timedelta
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

SOURCES = ("kvartal01", "map", "physgame", "assets", "sortit", "swarm-clock", "swarmitbrowser")
FIRST = "2026-12-27T11:45:00Z"
RUNS = "/repos/rullina/project-intake/actions/workflows/sync.yml/runs"
API = "https://api.github.com"
INVENTORY = Path("inventory.json")


def api(path, token, body=None):
    req = Request(API + path, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "project-intake"
    }, data=json.dumps(body).encode() if body is not None else None)
    for attempt in range(4):
        try:
            with urlopen(req, timeout=30) as response:
                return json.load(response)
        except (URLError, TimeoutError) as exc:
            if attempt == 3 or (isinstance(exc, HTTPError) and exc.code < 500):
                raise
            time.sleep(2 ** attempt)


def cutoff(runs):
    for run in runs:
        if run["display_title"] == "Daily intake" and run["head_branch"] == "main":
            start = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
            return max(FIRST, (start - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return FIRST


def inventory(get):
    runs = get(RUNS + "?status=success&per_page=100")["workflow_runs"]
    since = cutoff(runs)
    print("Intake since", since)
    items = {}
    for name in SOURCES:
        path = f"/repos/rullina/{name}"
        page = 1
        while True:
            rows = get(f"{path}/issues?state=all&sort=created&direction=desc&per_page=100&page={page}")
            for row in rows:
                if row["repository_url"] != API + path:
                    raise RuntimeError("Unexpected repository. Check repository ownership.")
                if row["created_at"] >= since:
                    items[row["node_id"]] = "pr" if "pull_request" in row else "issue"

            if len(rows) < 100 or rows[-1]["created_at"] < since:
                break
            page += 1
        print(f"Source check passed for {name}.")
    return items


BOARD = """
query($after:String) {
  user(login:"rullina") {
    projectV2(number:1) {
      id number public closed
      field(name:"Status") { ... on ProjectV2SingleSelectField { id options {id name} } }
      items(first:100, after:$after) {
        nodes { content { ... on Issue { id } ... on PullRequest { id } } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}"""
ADD = """
mutation($project:ID!, $content:ID!) {
  addProjectV2ItemById(input:{projectId:$project,contentId:$content}) {
    item {
      id isArchived
      content { ... on Issue { closed } ... on PullRequest { closed } }
      fieldValueByName(name:"Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
    }
  }
}"""
SET = """
mutation($project:ID!, $item:ID!, $field:ID!, $option:String!) {
  updateProjectV2ItemFieldValue(input:{
    projectId:$project, itemId:$item, fieldId:$field, value:{singleSelectOptionId:$option}
  }) { projectV2Item { id } }
}"""


def reconcile(items, graphql):
    known, after = set(), None
    while True:
        project = graphql(BOARD, after=after)["user"]["projectV2"]
        if not project or project["number"] != 1 or project["public"] or project["closed"]:
            raise RuntimeError("Project verification failed.")
        page = project["items"]
        known.update(row["content"]["id"] for row in page["nodes"] if row and row.get("content"))
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    field = project["field"]
    options = {o["name"]: o["id"] for o in field["options"]}
    if not {"Planned", "In Progress", "Done"} <= options.keys():
        raise RuntimeError("Unexpected status field. No cards added.")
    missing = items.keys() - known
    print("Board access verified.")
    for content in sorted(missing):
        card = graphql(ADD, project=project["id"], content=content)["addProjectV2ItemById"]["item"]
        status = (card["fieldValueByName"] or {}).get("name")
        if card["isArchived"] or status not in (None, "Planned"):
            continue
        # GitHub's item-added workflow applies Planned to open issues.
        target = "Done" if card["content"]["closed"] else "In Progress" if items[content] == "pr" else None
        if target:
            graphql(SET, project=project["id"], item=card["id"], field=field["id"], option=options[target])
    return len(missing)


def main(command):
    if command == "inventory":
        items = inventory(lambda path: api(path, os.environ["GH_TOKEN"]))
        INVENTORY.write_text(json.dumps(items), encoding="utf-8")
        return
    if command != "apply":
        raise SystemExit("Expected inventory or apply.")
    token = os.getenv("PROJECT_TOKEN")
    if not token:
        raise SystemExit("Set the PROJECT_TOKEN Actions secret with classic project scope.")
    def graphql(query, **variables):
        result = api("/graphql", token, {"query": query, "variables": variables})
        if result.get("errors"):
            raise RuntimeError("Project API request failed. Verify access and project settings.")
        return result["data"]
    reconcile(json.loads(INVENTORY.read_text(encoding="utf-8")), graphql)
    print("Daily intake complete.")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as exc:
        # Public logs must never contain project data or API response bodies.
        code = exc.code if isinstance(exc, HTTPError) else type(exc).__name__
        raise SystemExit(f"Intake failed ({code}). Check source access, project permissions and settings.") from None
