import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from app import create_app
from analytics import forecast, predict


class ProTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"data.db"
        self.app=create_app({"TESTING":True,"DATABASE":str(self.path)})
        self.client=self.app.test_client()
    def tearDown(self):
        self.tmp.cleanup()
    def tx(self, title="My merchant", category="Auto", day="2025-06-01", amount="100",kind="expense"):
        return self.client.post("/api/transactions",json={"title":title,"category":category,"day":day,"amount":amount,"kind":kind})
    def db(self,month="2025-06"):
        return self.client.get("/api/dashboard?month="+month).get_json()
    def schedule(self,day="2025-01-31",frequency="monthly",active=True):
        return {"title":"Test recurring","kind":"expense","amount":"50","category":"Housing","next_day":day,"frequency":frequency,"active":active}
    def test_category_memory_override(self):
        self.tx(category="Education")
        self.tx(title=" my MERCHANT  ")
        d=self.db()
        self.assertEqual(d["categories"]["Education"],20000)
        self.assertEqual(d["learned_categories"],1)
        self.tx(title="My merchant",category="Health")
        self.tx(title="MY MERCHANT")
        self.assertEqual(self.db()["categories"]["Health"],20000)
    def test_recurring_month_end_and_idempotence(self):
        rule=self.client.post("/api/recurring",json=self.schedule()).get_json()["id"]
        p=self.client.post("/api/recurring/post",json={"through":"2025-03-31"}).get_json()
        self.assertEqual(p["posted"],3)
        self.assertEqual(self.db("2025-02")["transactions"][0]["day"],"2025-02-28")
        self.assertEqual(self.db("2025-03")["transactions"][0]["day"],"2025-03-31")
        self.assertEqual(self.db()["recurring"][0]["next_day"],"2025-04-30")
        self.assertEqual(self.client.post("/api/recurring/post",json={"through":"2025-03-31"}).get_json()["posted"],0)
        # Rewind manually: posted dates are still protected.
        self.client.put(f"/api/recurring/{rule}",json=self.schedule())
        p=self.client.post("/api/recurring/post",json={"through":"2025-03-31"}).get_json()
        self.assertEqual((p["posted"],p["skipped"]),(0,3))
    def test_paused_weekly_and_delete_rule(self):
        rule=self.client.post("/api/recurring",json=self.schedule("2025-01-01","weekly",False)).get_json()["id"]
        self.assertEqual(self.client.post("/api/recurring/post",json={"through":"2025-01-15"}).get_json()["posted"],0)
        self.client.put(f"/api/recurring/{rule}",json=self.schedule("2025-01-01","weekly",True))
        self.assertEqual(self.client.post("/api/recurring/post",json={"through":"2025-01-15"}).get_json()["posted"],3)
        self.assertEqual(self.client.delete(f"/api/recurring/{rule}").status_code,200)
        self.assertEqual(len(self.db("2025-01")["transactions"]),3)
    def test_future_post_and_invalid_recurrence(self):
        self.assertEqual(self.client.post("/api/recurring/post",json={"through":"9998-12-31"}).status_code,400)
        self.assertEqual(self.client.post("/api/recurring",json=self.schedule(frequency="daily")).status_code,400)
    def test_import_preview_duplicate_and_atomic(self):
        header="Date,Description,Type,Category,Amount (INR)\n"
        row="2025-06-01,Milk,expense,Auto,100.50\n"
        content=header+row+row
        d=self.client.post("/api/import/preview",json={"csv":content}).get_json()
        self.assertEqual((d["valid"],d["duplicates"],d["error_count"]),(1,1,0))
        self.assertEqual(self.db()["transactions"],[])
        self.assertEqual(self.client.post("/api/import",json={"csv":content}).get_json()["imported"],1)
        self.assertEqual(self.client.post("/api/import",json={"csv":content}).get_json()["duplicates"],2)
        invalid=header+"2025-06-02,Bus,expense,Auto,35\n2025-06-03,Invalid,expense,Auto,-4\n"
        self.assertEqual(self.client.post("/api/import",json={"csv":invalid}).status_code,400)
        self.assertEqual(len(self.db()["transactions"]),1)
    def test_backup_readable(self):
        self.tx()
        res=self.client.get("/api/backup")
        self.assertEqual(res.status_code,200)
        backup=Path(self.tmp.name)/"backup.db";backup.write_bytes(res.data)
        conn=sqlite3.connect(backup)
        try:
            self.assertEqual(conn.execute("SELECT count(*) FROM transactions").fetchone()[0],1)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        finally:conn.close()
    def test_forecast_linear_and_backtest(self):
        h=[{"month":str(i),"expenses":10000+i*1000} for i in range(8)]
        f=forecast(h,"2025-09")
        self.assertEqual(f["method"],"Linear trend")
        self.assertEqual(f["estimate"],18000)
        self.assertEqual(f["holdouts"],5)
        self.assertEqual(next(x["mae"] for x in f["evaluation"] if x["model"]=="Linear trend"),0)
        self.assertEqual(predict("Linear trend",[100,50,0],2),0)
    def test_forecast_gap_and_no_selected_leakage(self):
        for m,n in [("2025-03-01","100"),("2025-04-01","200"),("2025-05-01","300"),("2025-06-01","9999")]:
            self.tx(day=m,amount=n)
        f=self.db()["advanced_forecast"]
        self.assertEqual(f["estimate"],20000)
        self.assertEqual(len(f["history"]),3)
        self.assertIsNone(self.db("2025-08")["advanced_forecast"]["estimate"])
    def test_compare(self):
        self.tx(day="2025-05-01",amount="20",category="Housing")
        self.tx(day="2025-06-01",amount="30",category="Housing")
        row=next(x for x in self.db()["comparison"]["category_changes"] if x["category"]=="Housing")
        self.assertEqual(row["change"],1000)
    def test_existing_v1_database_migrates(self):
        # New tables are created without changing the existing records/schema.
        old=Path(self.tmp.name)/"old.db"
        conn=sqlite3.connect(old)
        conn.execute("CREATE TABLE transactions(id INTEGER PRIMARY KEY,title TEXT NOT NULL,kind TEXT NOT NULL,amount INTEGER NOT NULL,category TEXT NOT NULL,day TEXT NOT NULL)")
        conn.execute("INSERT INTO transactions VALUES(1,'Legacy','expense',1000,'Other','2025-06-01')")
        conn.commit();conn.close()
        c=create_app({"TESTING":True,"DATABASE":str(old)}).test_client()
        d=c.get("/api/dashboard?month=2025-06").get_json()
        self.assertEqual(d["summary"]["expenses"],1000)
        self.assertEqual(d["recurring"],[])

if __name__=="__main__": unittest.main()
