"""Exercise builder, catalog, persistence, and player isolation through the HTTP API."""
import http.cookiejar
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
import urllib.error
import urllib.request
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from test_data import fixture


class BuilderHTTP(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=TemporaryDirectory()
        cls.old_db=server.DB
        server.DB=Path(cls.temp.name)/"test.sqlite3"
        server.init()
        cls.service=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        cls.thread=Thread(target=cls.service.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.service.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.service.shutdown();cls.service.server_close();cls.thread.join()
        server.DB=cls.old_db;cls.temp.cleanup()

    def client(self):
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self,client,path,body=None):
        req=urllib.request.Request(self.url+"/api/"+path,data=None if body is None else json.dumps(body).encode(),
                                   headers={"Content-Type":"application/json"})
        with client.open(req, timeout=5) as response:return json.load(response)

    def test_A14_A15_A18_creation_level_up_and_catalog(self):
        dm=self.client(); p1=self.client(); p2=self.client()
        self.call(dm,"start",{})
        for player,name in [(p1,"Ash"),(p2,"Wren")]:
            invite=self.call(dm,"invite",{"name":name})["invite"]
            self.call(player,"join",{"invite":invite})
        def command(c,op,fields):
            return self.call(c,"command",dict(type=op,fields=fields,revision=self.call(c,"state")["revision"],commandId=uuid.uuid4().hex))["result"]
        cfg=fixture(level=1,race="dwarf")
        self.assertTrue(self.call(p1,"build-options",{"config":cfg})["choices"])
        preview=self.call(p1,"build-preview",{"config":cfg})["actor"]
        self.assertEqual(preview["maxHp"],13)
        ident=command(p1,"build",{"config":cfg})["id"]
        self.assertEqual(self.call(p1,"state")["actors"][ident]["features"],preview["features"])
        self.assertNotIn(ident,self.call(p2,"state")["actors"])
        with self.assertRaises(urllib.error.HTTPError):
            self.call(p2,"build-preview",dict(config=cfg,actorId=ident))
        cfg=fixture(level=4,race="dwarf")
        command(p1,"build",dict(config=cfg,actorId=ident))
        updated=self.call(p1,"state")["actors"][ident]
        self.assertEqual(updated["level"],4)
        self.assertIn("Improved Critical",[f["name"] for f in updated["features"]])
        with self.assertRaises(urllib.error.HTTPError):command(p2,"catalogImport",dict(recordId="srd51:spell:fireball",actorId=ident))
        command(p1,"catalogImport",dict(recordId="srd51:spell:fireball",actorId=ident))
        self.assertEqual(len(self.call(dm,"catalog")),2216)
        goblin=command(dm,"catalogImport",dict(recordId="srd51:monster:goblin"))["id"]
        monster=self.call(dm,"state")["actors"][goblin]
        self.assertTrue(monster["template"])
        self.assertEqual(monster["features"][-1]["components"][0]["formula"],"1d6+2")

    def test_empty_campaign_and_statblock_import(self):
        dm=self.client()
        self.call(dm,"start",{})
        state=self.call(dm,"state")
        self.assertEqual((state["actors"],state["tokens"],state["enc"]["order"]),({},{},[]))
        def command(op,fields):
            return self.call(dm,"command",dict(type=op,fields=fields,revision=self.call(dm,"state")["revision"],commandId=uuid.uuid4().hex))["result"]["id"]
        imported=command("catalogImport",{"recordId":"srd51:monster:goblin"})
        state=self.call(dm,"state")
        self.assertEqual(list(state["actors"]),[imported])
        self.assertTrue(state["actors"][imported]["template"])
        self.assertEqual(state["actors"][imported]["name"],"Goblin")
        self.assertEqual(state["tokens"],{})
        placed=command("place",dict(actor=imported,x=25,y=25))
        self.assertIn(placed,self.call(dm,"state")["tokens"])
