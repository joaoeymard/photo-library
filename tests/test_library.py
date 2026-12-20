import tempfile
import unittest
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from photo_library.store import Library
from photo_library import imaging, metadata
from photo_library.api import create_app

class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.root=self.base/"photos"
        self.folder=self.root/"Viagem SC 2016"
        self.folder.mkdir(parents=True)
        self.a=self.folder/"a.jpg"
        self.b=self.folder/"b.jpg"
        im=Image.new("RGB",(640,480),"#76a9cf")
        d=ImageDraw.Draw(im)
        d.rectangle((0,290,640,480),fill="#376c42")
        d.ellipse((370,35,440,105),fill="#ffdd66")
        d.polygon([(0,290),(250,70),(450,290)], fill="#506957")
        im.save(self.a,quality=90)
        self.b.write_bytes(self.a.read_bytes())
        im.save(self.folder/"compressed.jpg",quality=72)
        self.lib=Library(self.base/"data")
        self.mock=patch("photo_library.metadata.exiftool",return_value=None)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.addCleanup(self.tmp.cleanup)
    def scan(self):
        result=self.lib.scan(self.root)
        self.assertEqual(result["errors"],[])
        return {p["name"]:p for p in self.lib.photos(limit=100)["items"]}

    def test_static_frontend_keeps_scripts_and_api_local(self):
        export = self.base / "frontend"
        assets = export / "_next"
        assets.mkdir(parents=True)
        script = b"self.bootstrap = true"
        index = b'<script src="/_next/app.js"></script><script>' + script + b"</script>"
        (export / "index.html").write_bytes(index)
        (assets / "app.js").write_text("console.log('app')", encoding="utf-8")

        with patch("photo_library.api.frontend_export", return_value=export):
            client = TestClient(create_app(self.lib))
        response = client.get("/")
        expected_hash = b64encode(sha256(script).digest()).decode()
        self.assertEqual(response.content, index)
        self.assertIn(f"'sha256-{expected_hash}'", response.headers["content-security-policy"])
        self.assertNotIn("unsafe-inline", response.headers["content-security-policy"])
        self.assertEqual(client.get("/_next/app.js").status_code, 200)
        self.assertEqual(client.get("/api/stats").json()["photos"], 0)
        self.assertEqual(client.get("/_next/app.js", headers={"Host": "external.test"}).status_code, 403)

    def test_history_summary_and_details(self):
        entry = {"id": 5, "action": "scan", "at": "2026-12-20", "details": {"large": "a" * 15000}}
        summary_entry = {"id": 5, "action": "scan", "at": "2026-12-20"}
        record = json.dumps(entry["details"])
        with (
            patch.object(self.lib, "history", side_effect=lambda *, summary=False: [summary_entry if summary else entry]),
            patch.object(self.lib, "history_record", side_effect=lambda entry_id: record if entry_id == 5 else None),
        ):
            client = TestClient(create_app(self.lib))
            self.assertEqual(client.get("/api/history").json(), [entry])
            self.assertEqual(client.get("/api/history?summary=true").json(), [summary_entry])
            details = client.get("/api/history/5").json()
            self.assertTrue(details["truncated"])
            self.assertEqual(len(details["preview"]), 12000)
            download = client.get("/api/history/5?download=true")
            self.assertEqual(download.json(), entry["details"])
            self.assertIn("attachment", download.headers["content-disposition"])
            self.assertEqual(client.get("/api/history/9").status_code, 404)

    def test_incremental(self):
        self.assertEqual(len(self.scan()),3)
        self.assertEqual(self.lib.scan(self.root)["unchanged"],3)
        self.a.unlink()
        self.lib.scan(self.root)
        self.assertEqual(self.lib.stats()["missing"],1)
    def test_tags_rebuild_and_original_preserved(self):
        photos=self.scan(); pid=photos["a.jpg"]["id"]; digest=imaging.sha256(self.a)
        self.lib.update_tags(pid,add=["Viagem SC 2016","Natureza"])
        self.assertEqual(imaging.sha256(self.a),digest)
        self.assertEqual(metadata.read_tags(self.a)[0],["Natureza","Viagem SC 2016"])
        self.assertEqual(self.lib.photos(tags=["natureza","Viagem SC 2016"])["total"],1)
        rebuild=Library(self.base/"rebuild")
        rebuild.scan(self.root)
        self.assertEqual(rebuild.photos(tags=["Natureza"])["total"],1)
        tid=next(t["id"] for t in self.lib.tags() if t["name"]=="Natureza")
        self.lib.change_tag(tid,"Paisagens")
        self.assertEqual(self.lib.photos(tags=["Paisagens"])["total"],1)
        tid=next(t["id"] for t in self.lib.tags() if t["name"]=="Paisagens")
        self.lib.change_tag(tid)
        self.assertEqual(metadata.read_tags(self.a)[0],["Viagem SC 2016"])
    def test_duplicate_detection(self):
        self.scan()
        results=self.lib.duplicates(98)["groups"]
        self.assertTrue(any(x["kind"]=="exact" and len(x["photos"])==2 for x in results))
        self.assertTrue(any(x["kind"]=="visual" and x["similarity"]>=98 for x in results),results)
    def test_quarantine_restore(self):
        pid=self.scan()["a.jpg"]["id"]
        self.lib.update_tags(pid,add=["Natureza"])
        digest=imaging.sha256(self.a)
        self.lib.quarantine(pid)
        self.assertFalse(self.a.exists())
        self.assertFalse(metadata.sidecar(self.a).exists())
        self.assertEqual(self.lib.stats()["quarantine"],1)
        self.lib.restore(pid)
        self.assertEqual(imaging.sha256(self.a),digest)
        self.assertEqual(metadata.read_tags(self.a)[0],["Natureza"])
    def test_restore_refuses_overwrite(self):
        pid=self.scan()["a.jpg"]["id"]
        self.lib.quarantine(pid)
        self.a.write_bytes(b"new file")
        with self.assertRaises(ValueError):
            self.lib.restore(pid)
        self.assertEqual(self.a.read_bytes(),b"new file")
    def test_external_change_refused(self):
        pid=self.scan()["a.jpg"]["id"]
        self.a.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.lib.update_tags(pid,add=["Natureza"])
    def test_suggestions(self):
        self.scan()
        self.assertEqual(self.lib.suggest_context()["created"],3)
        s=self.lib.suggestions()[0]
        self.lib.resolve_suggestion(s["photo_id"],s["name"],s["source"],True)
        self.assertEqual(self.lib.photos(tags=["Viagem SC 2016"])["total"],1)
    def test_overlapping_roots_refused(self):
        self.scan()
        with self.assertRaises(ValueError):
            self.lib.register(self.folder)
    def test_api(self):
        self.scan()
        client=TestClient(create_app(self.lib))
        self.assertEqual(client.get("/").status_code,200)
        self.assertEqual(client.get("/api/stats").json()["photos"],3)
        pid=client.get("/api/photos").json()["items"][0]["id"]
        self.assertEqual(client.get(f"/api/photos/{pid}/thumb").status_code,200)
        self.assertEqual(client.post(f"/api/photos/{pid}/quarantine",json={}).status_code,400)
        self.assertEqual(client.post("/api/tags",json={"name":"Natureza"},headers={"Origin":"https://evil.example"}).status_code,403)
        self.assertEqual(client.put(f"/api/photos/{pid}/tags",json={"add":["Natureza"]}).status_code,200)
        self.assertEqual(client.get("/api/photos",params={"tag":"Natureza"}).json()["total"],1)
    def test_invalid_xml_refused(self):
        self.scan()
        xmp=metadata.sidecar(self.a)
        xmp.write_text('<!DOCTYPE x [<!ENTITY a "a">]><x>&a;</x>')
        with self.assertRaises(ValueError):
            metadata.read_tags(self.a)
    def test_existing_xmp_is_preserved(self):
        self.scan()
        side=metadata.sidecar(self.a)
        side.write_text('<x:xmpmeta xmlns:x="adobe:ns:meta/" xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:dc="http://purl.org/dc/elements/1.1/"><rdf:RDF><rdf:Description><dc:title>Title</dc:title></rdf:Description></rdf:RDF></x:xmpmeta>')
        pid=self.scan()["a.jpg"]["id"]
        self.lib.update_tags(pid,add=["Natureza"])
        self.assertIn("Title",side.read_text())
        self.assertEqual(metadata.read_tags(self.a)[0],["Natureza"])

if __name__=="__main__":
    unittest.main()
