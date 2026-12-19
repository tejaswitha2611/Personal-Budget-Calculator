import base64
import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from app import app, create_app, CATEGORIES
from public_demo import create_public_demo, sign_snapshot

SECRET = "test-only" * 8

class DemoTests(unittest.TestCase):
    def setUp(self):
        self.app = create_public_demo(create_app, CATEGORIES, {"TESTING": True, "DEMO_SECRET": SECRET})
        self.c = self.app.test_client()
        self.month = date.today().strftime("%Y-%m")
        self.snapshot = None

    def call(self, method, path, body=None, client=None, snapshot=...):
        return (client or self.c).post("/demo-api", json={"method": method, "path": path,
                    "snapshot": self.snapshot if snapshot is ... else snapshot, "body": body})

    def ok(self, method, path, body=None):
        r = self.call(method, path, body)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:200])
        result = r.get_json()
        self.snapshot = result["snapshot"]
        return result

    def dash(self):
        return self.ok("GET", "/api/dashboard?month="+self.month)["data"]

    def test_home_assets_no_direct_database_access(self):
        home = self.c.get("/").get_data(as_text=True)
        self.assertIn("Interactive portfolio demo", home)
        for path in ("/static/app.js", "/static/styles.css"):
            with self.c.get(path) as response:
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.c.get("/api/dashboard").status_code, 404)

    def test_auto_seed_and_forecast(self):
        d = self.dash()
        self.assertGreater(d["summary"]["income"], 0)
        self.assertIsNotNone(d["advanced_forecast"]["estimate"])
        self.assertFalse(d["can_seed"])
        self.assertEqual(self.c.get("/").headers["Cache-Control"], "no-store")

    def test_isolated_visitors_and_cold_start(self):
        d = self.dash()
        original = d["summary"]["expenses"]
        self.ok("POST", "/api/transactions", {"title": "Test cab", "kind": "expense", "amount": 10,
                 "category": "Auto", "day": date.today().isoformat()})
        self.assertEqual(self.dash()["summary"]["expenses"], original+1000)
        cold = create_public_demo(create_app, CATEGORIES, {"TESTING": True, "DEMO_SECRET": SECRET}).test_client()
        r = self.call("GET", "/api/dashboard?month="+self.month, client=cold).get_json()
        self.assertEqual(r["data"]["summary"]["expenses"], original+1000)
        r = self.call("GET", "/api/dashboard?month="+self.month, client=cold, snapshot=None).get_json()
        self.assertEqual(r["data"]["summary"]["expenses"], original)

    def test_tampering_and_routing(self):
        self.dash()
        token = self.snapshot
        bad = ("A" if token[0] != "A" else "B") + token[1:]
        self.assertEqual(self.call("GET", "/api/dashboard", snapshot=bad).status_code, 400)
        self.assertEqual(self.call("GET", "/api/dashboard", snapshot=123).status_code, 400)
        self.assertEqual(self.call("GET", "https://example.com/api/dashboard").status_code, 400)
        self.assertEqual(self.call("POST", "/").status_code, 400)
        self.assertEqual(self.call("GET", "/api/transactions/1").status_code, 400)

    def test_downloads(self):
        self.dash()
        for path in ("/api/export?month="+self.month,"/api/import/template"):
            out = self.ok("GET", path)
            self.assertIn(b"Amount (INR)", base64.b64decode(out["download"]))
        out = self.ok("GET","/api/backup")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"backup.db";p.write_bytes(base64.b64decode(out["download"]))
            with sqlite3.connect(p) as conn:
                self.assertGreater(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)

    def test_goal_budget_recurring_and_csv(self):
        d = self.dash()
        self.ok("POST", "/api/goals", {"name":"Demo goal","target":100,"saved":10})
        self.ok("POST", "/api/budgets", {"month":self.month,"category":"Education","amount":1500})
        self.ok("POST", "/api/recurring", {"title":"Demo rent","kind":"expense","amount":100,
                "category":"Auto","frequency":"monthly","next_day":date.today().isoformat()})
        self.ok("POST", "/api/recurring/post", {})
        csv = "Date,Description,Type,Category,Amount (INR)\n"+date.today().isoformat()+",Demo coffee,expense,Auto,50\n"
        self.assertEqual(self.ok("POST","/api/import/preview",{"csv":csv})["data"]["valid"],1)
        self.assertEqual(self.ok("POST","/api/import",{"csv":csv})["data"]["imported"],1)
        self.assertTrue(any(t["title"]=="Demo coffee" for t in self.dash()["transactions"]))

    def test_missing_secret(self):
        c = create_public_demo(create_app, CATEGORIES, {"TESTING":True, "DEMO_SECRET":""}).test_client()
        self.assertEqual(self.call("GET","/api/dashboard",client=c).status_code,503)

    def test_errors_dont_change_previous_snapshot(self):
        before = self.dash()
        token = self.snapshot
        bad = self.call("POST", "/api/transactions", {"title":"Bad","kind":"expense","amount":-1})
        self.assertEqual(bad.status_code,400)
        self.assertEqual(self.snapshot,token)
        self.assertEqual(self.dash()["summary"],before["summary"])

if __name__ == "__main__":
    unittest.main()
