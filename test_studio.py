"""Regressions for report, chat, PDF and the optional model transport."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfReader

import local_ai
from app import app
from engine import ROOT, analyze

DEMO = json.loads((ROOT/"demo.json").read_text(encoding="utf8"))
CV = """PROJECTS
Dispatch
C++, Python, OpenStreetMap
- Implemented Dijkstra for routing between 8 nodes.
- Processed 20,000 delivery events per day.
"""
JOB = "C++ and Python\nProblem solving\nREST APIs"
PAIR = {"job": JOB, "resume": CV, "extra": ["Dijkstra", "C++ STL"]}


def stream(client, question, **kw):
    data = {"question":question, "input":DEMO, **kw}
    response = client.post("/api/chat", json=data)
    assert response.status_code == 200, response.text
    events = [json.loads(line) for line in response.text.splitlines()]
    assert events[-1]["done"]
    answer = ""
    for event in events:
        if event.get("replace"):
            answer = ""
        answer += event.get("delta", "")
    return answer,events


class Review(unittest.TestCase):
    def test_tracking_neutral(self):
        base = analyze(CV, JOB)
        extra = analyze(**PAIR)
        for k in ("score","totals","skills","points","possible","requirements"):
            self.assertEqual(base[k],extra[k])
        self.assertEqual(len(extra["tracking"]),2)
        self.assertEqual(extra["score"],50)

    def test_no_score_for_tracking_only(self):
        report = analyze(CV,"Prepare proposals for the team.",["Dijkstra"])
        self.assertIsNone(report["score"])
        self.assertNotEqual(report["tracking"][0]["status"],"missing")

    def test_project_context_and_clue(self):
        report = analyze(CV,JOB)
        rows = {s["skill"]:s for s in report["skills"]}
        self.assertIn("adjacent",rows["Python"]["source"])
        self.assertEqual(rows["Problem solving"]["status"],"missing")
        self.assertIn("Dijkstra",rows["Problem solving"]["hint"]["text"])
        self.assertEqual(report["review"]["quantified"],2)
        self.assertFalse(any("20,000" in x["original"] for x in report["review"]["edits"]))

    def test_avoid_bad_link(self):
        for s in ["SKILLS\nPython, C++\n- Implemented a delivery tracker.",
                  "PROJECTS\nPython, C++\n\n- Implemented a delivery tracker."]:
            self.assertEqual(analyze(s,"Python")["skills"][0]["status"],"listed")
        self.assertEqual(analyze("github.com/example\nPython","GitHub")["score"],0)

    def test_no_implicit_claims(self):
        result = analyze("Built a small service using FastAPI.","Implement REST APIs.")
        self.assertEqual(result["score"],0)
        self.assertTrue(result["skills"][0]["hint"])
        result = analyze("Never used FastAPI in my work.","Implement REST APIs.")
        self.assertFalse(result["skills"][0]["hint"])

    def test_wrap_and_copy(self):
        result = analyze("PROJECTS\n- Built a service in\nPython using Redis.\nSKILLS\nJava","Python and Java")
        self.assertEqual(result["totals"]["supported"],1)
        self.assertIn("[",result["review"]["edits"][0]["draft"])


class ChatAndReport(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_hello(self):
        for q in ("hello","Hello!","Hi bro","hey matchlens"):
            text,_=stream(self.client,q,input=None,use_ai=True)
            self.assertIn("Hello! What can I help you with?",text)

    def test_followup(self):
        text,events=stream(self.client,"What skills should I learn?")
        self.assertIn("Kubernetes",text)
        self.assertIn("Kubernetes",events[0]["refs"])
        text,_=stream(self.client,"How should I learn it in 14 days?",
                      history=[{"role":"assistant","content":text}])
        self.assertIn("Kubernetes",text)
        self.assertIn("14",text)

    def test_score_and_change(self):
        text,_=stream(self.client,"Explain my score",input=PAIR,use_ai=True)
        self.assertIn("50%",text)
        text,_=stream(self.client,"Compare my drafts",input=PAIR,previous="Just Python")
        self.assertIn("25% to 50%",text)
        text,_=stream(self.client,"What about the extra skills?",input=PAIR)
        self.assertIn("1 of 2",text)

    def test_advice(self):
        text,_=stream(self.client,"where should i improve?")
        self.assertIn("Kubernetes",text)
        self.assertIn("Git",text)
        text,_=stream(self.client,"Rewrite a bullet")
        self.assertIn("[",text)
        text,_=stream(self.client,"Interview practice")
        self.assertIn("trade-off",text)

    def test_empty(self):
        text,_=stream(self.client,"Where should I improve?",input=None)
        self.assertIn("new analysis",text)

    def test_bad_requests(self):
        for form in ({"question":" "}, {"question":"a"*1201},
                     {"question":"study","history":[{"role":"system","content":"test"}]},
                     {"question":"learn","input":[]}, {"question":"learn","history":[None]*9}):
            self.assertEqual(self.client.post("/api/chat",json=form).status_code,422)
        self.assertEqual(self.client.post("/api/pdf",json={}).status_code,422)

    def test_pdf(self):
        result=self.client.post("/api/pdf",json={"input":{**PAIR,"title":"C++ <Backend> & Systems"},
                                                 "previous":"Python"})
        self.assertTrue(result.content.startswith(b"%PDF-"))
        pages=PdfReader(BytesIO(result.content)).pages
        text=" ".join(p.extract_text() for p in pages)
        for word in ["Matchlens","50%","Draft comparison","Additional terms","Dijkstra","Backend","Problem solving"]:
            self.assertIn(word,text)


class FakeModel(BaseHTTPRequestHandler):
    """Exercise actual HTTP clients with controlled data, without downloading weights."""
    def log_message(self,*args):
        pass

    def ok(self):
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.end_headers()

    def send(self, data):
        self.wfile.write((json.dumps(data)+"\n").encode("utf8"))
        self.wfile.flush()

    def do_GET(self):
        self.ok()
        self.send({"models":[{"name":"qwen2.5:1.5b"},{"name":"all-minilm:l6-v2"}]})

    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.ok()
        if self.path=="/api/embed":
            self.send({"embeddings":[[1.,0.] for _ in data["input"]] if not self.server.broken else []})
        elif self.path=="/api/chat":
            self.server.prompt=data
            self.send({"message":{"content":"First "},"done":False})
            if self.server.broken:
                self.send({"error":"Stopped"})
            else:
                self.send({"message":{"content":"step."},"done":True})


class ModelBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),FakeModel)
        cls.worker=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.worker.start()
        cls.url=patch.object(local_ai,"LOOPBACK","http://127.0.0.1:"+str(cls.server.server_port))
        cls.url.start()

    @classmethod
    def tearDownClass(cls):
        cls.url.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def setUp(self):
        self.client=TestClient(app)
        self.server.broken=False

    def test_model_discovery_and_chunks(self):
        self.assertEqual(self.client.get("/api/models").json()["chat"],"qwen2.5:1.5b")
        text,events=stream(self.client,"Where should I improve? me@example.com",use_ai=True)
        self.assertEqual(text,"First step.")
        self.assertEqual(len([e for e in events if "delta" in e]),2)
        msg=self.server.prompt["messages"][-1]["content"]
        self.assertIn("Kubernetes",msg)
        self.assertNotIn("me@example.com",msg)

    def test_embedding_only_ranks(self):
        x=self.client.post("/api/analyze",json={**PAIR,"local_ai":True}).json()
        self.assertEqual(x["score"],50)
        self.assertEqual(x["model"],"all-minilm:l6-v2")
        self.assertIsNotNone(x["requirements"][0]["semantic"])

    def test_resilient(self):
        self.server.broken=True
        x=self.client.post("/api/analyze",json={**PAIR,"local_ai":True}).json()
        self.assertEqual(x["score"],50)
        self.assertIsNone(x["model"])
        text,events=stream(self.client,"What skills should I learn?",use_ai=True)
        self.assertNotIn("First ",text)
        self.assertIn("Kubernetes",text)
        self.assertTrue(any(e.get("replace") for e in events))


if __name__=="__main__":
    unittest.main()
