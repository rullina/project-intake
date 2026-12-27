import unittest
from unittest.mock import Mock
import contextlib
import io

import sync


def board(ids=(), more=False):
    return {"user": {"projectV2": {
        "id": "project", "number": 1, "public": False, "closed": False,
        "field": {"id": "status", "options": [{"name": n, "id": n}
                  for n in ("Planned", "In Progress", "Done")]},
        "items": {"nodes": [{"content": {"id": i}} for i in ids] + [{"content": None}],
                  "pageInfo": {"hasNextPage": more, "endCursor": "next"}}
    }}}


def card(closed=False, status=None, archived=False):
    return {"addProjectV2ItemById": {"item": {
        "id": "new", "isArchived": archived, "content": {"closed": closed},
        "fieldValueByName": {"name": status} if status else None
    }}}


class Intake(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_checkpoint(self):
        runs = [{"display_title": "Inventory check", "head_branch": "main"},
                {"display_title": "Daily intake", "head_branch": "main",
                 "created_at": "2026-12-31T06:00:00Z"}]
        self.assertEqual(sync.cutoff(runs), "2026-12-31T04:00:00Z")
        self.assertEqual(sync.cutoff([]), sync.FIRST)

    def test_owner_and_pagination(self):
        seen = set()
        def get(path):
            if path.startswith(sync.RUNS):
                return {"workflow_runs": []}
            repo = path.split("/")[3]
            seen.add(repo)
            if repo != "map":
                return []
            base = dict(created_at=sync.FIRST, repository_url=sync.API + "/repos/rullina/map")
            if path.endswith("&page=1"):
                return [dict(base, node_id=str(i)) for i in range(100)]
            return [dict(base, node_id="p", pull_request={}),
                    dict(base, node_id="older", created_at="2026-12-27T11:44:59Z")]
        items = sync.inventory(get)
        self.assertEqual(len(items), 101)
        self.assertEqual(items["p"], "pr")
        self.assertEqual(seen, {"kvartal01","physgame","assets","map","sortit","swarm-clock","swarmitbrowser"})

    def test_transfer_rejected(self):
        with self.assertRaises(RuntimeError):
            sync.inventory(Mock(side_effect=[{"workflow_runs": []}, [{"repository_url":"https://api.github.com/repos/other/map"}]]))

    def test_existing_cards_across_pages_unchanged(self):
        api = Mock(side_effect=[board(["one"], True), board(["two"])])
        self.assertEqual(sync.reconcile({"one":"issue","two":"pr"}, api), 0)
        self.assertEqual(api.call_count, 2)
        self.assertEqual(api.call_args.kwargs["after"], "next")

    def test_transitions(self):
        for kind, result, expected in [
            ("issue", card(), None), ("pr", card(), "In Progress"),
            ("pr", card(True), "Done"), ("issue", card(True), "Done"),
            ("pr", card(status="Testing"), None), ("pr", card(status="Awaiting owner"), None),
            ("pr", card(archived=True), None)
        ]:
            api = Mock(side_effect=[board(), result, {}])
            self.assertEqual(sync.reconcile({"new":kind}, api), 1)
            self.assertEqual(api.call_count, 3 if expected else 2)
            if expected:
                self.assertEqual(api.call_args.kwargs["option"], expected)

    def test_wrong_target(self):
        for updates in ({"public": True}, {"closed": True}, {"number":2}):
            data = board()
            data["user"]["projectV2"].update(updates)
            api = Mock(return_value=data)
            with self.assertRaises(RuntimeError):
                sync.reconcile({"x":"issue"}, api)
            self.assertEqual(api.call_count, 1)
