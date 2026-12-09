"""Character creation, edition/provenance, spell grants, and reproducible level-up fixtures."""
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from builder import build_actor, choices_for, index, item, records, spell_feature, import_record, SUB_LEVEL


def fixture(cls="fighter",level=1,race="human",wanted=None):
    config=dict(name="Briarwatch Acolyte",cls=cls,race=race,background="acolyte",level=level,
                method="standard",abilities=dict(str=15,dex=14,con=13,int=12,wis=10,cha=8),choices={})
    config["subrace"]=(item("race",race)["subraces"] or [{"index":""}])[0]["index"]
    config["subclass"]=item("class",cls)["subclasses"][0]["index"] if level>=SUB_LEVEL[cls] else ""
    for _ in range(100):
        changed=False
        for q in choices_for(config):
            if q["key"] in config["choices"]:continue
            opts=[o["value"] for o in q["options"]]
            if wanted and q["key"] in wanted: selected=wanted[q["key"]]
            elif q["key"].startswith("asi/"):
                counts={s:sum(v.count(s) for k,v in config["choices"].items() if k.startswith("asi/")) for s in opts}
                selected=[min(opts,key=lambda s:config["abilities"][s]+counts[s])]*2
            else:selected=opts[:q["count"]]
            if selected:
                config["choices"][q["key"]]=selected
                changed=True
                break
        if not changed:break
    return config


class DataTests(unittest.TestCase):
    def test_A18_catalog_provenance_and_edition(self):
        rows=records()
        self.assertEqual(len(rows),len({r["id"] for r in rows}))
        self.assertEqual(len(index()["class"]),12)
        self.assertEqual(len(index()["spell"]),319)
        self.assertEqual(len(index()["monster"]),334)
        for r in rows:
            self.assertEqual((r["source"],r["edition"],r["license"]),("SRD 5.1","2014","CC-BY-4.0"))
            self.assertNotIn("/api/2024/",json.dumps(r["data"]))
            self.assertTrue(r["id"].startswith("srd51:"))
        for c in index()["class"]:
            self.assertEqual([item("level",f"{c}-{n}")["prof_bonus"] for n in range(1,21)],[2+(n-1)//4 for n in range(1,21)])
        self.assertIn("rage", [v["index"] for v in item("level","barbarian-1")["features"]])
        self.assertIn("SRD 5.1 is licensed under", (Path(__file__).resolve().parents[1]/"data/ATTRIBUTION.md").read_text())

    def test_A14_grants(self):
        cfg=fixture(race="dwarf"); a=build_actor(cfg)
        self.assertEqual(a["abilities"]["con"],15)
        self.assertEqual(a["abilities"]["wis"],11)
        self.assertEqual(a["maxHp"],13)
        self.assertEqual(a["saveProfs"],["str","con"])
        self.assertIn("Skill: Insight",a["proficiencies"])
        self.assertIn("Dwarvish",a["languages"])
        names={f["name"] for f in a["features"]}
        self.assertTrue({"Dwarven Toughness","Second Wind","Shelter of the Faithful"}.issubset(names))
        self.assertEqual(build_actor(cfg,a)["features"],a["features"])

    def test_A15_subclass_asi_and_manual_grants(self):
        a=build_actor(fixture(level=2))
        a["features"].append(dict(id="custom",name="Watch oath",mode="manual"))
        a["resources"]["Second Wind"]=0
        a["ac"]=18
        cfg=fixture(level=4)
        b=build_actor(cfg,a)
        self.assertEqual(b["ac"],18)
        self.assertTrue(any(x["name"]=="Improved Critical" for x in b["features"]))
        self.assertIn("custom",{x["id"] for x in b["features"]})
        self.assertEqual(sum(b["abilities"].values()),sum(a["abilities"].values())+2)
        self.assertEqual(b["resources"]["Second Wind"],0)
        self.assertEqual(b["features"],build_actor(cfg,b)["features"])

    def test_A14_all_single_classes_start(self):
        for cls in index()["class"]:
            with self.subTest(cls=cls):
                a=build_actor(fixture(cls))
                self.assertGreater(a["hp"],0)
                self.assertGreater(len(a["features"]),0)

    def test_A15_all_classes_to_level_twenty(self):
        for cls in index()["class"]:
            for level in (3,10,20):
                with self.subTest(cls=cls,level=level):
                    a=build_actor(fixture(cls,level))
                    self.assertEqual(a["level"],level)
                    self.assertEqual(a["proficiencyBonus"],2+(level-1)//4)
                    self.assertEqual(len(a["features"]),len({f["id"] for f in a["features"]}))

    def test_A14_all_races(self):
        for race in index()["race"]:
            with self.subTest(race=race):
                a=build_actor(fixture(race=race))
                self.assertEqual(a["race"],item("race",race)["name"])
                self.assertEqual(a["speed"],item("race",race)["speed"])

    def test_A18_monster_import_and_actor_specific_override(self):
        from engine import legal_actor
        for slug in index()["monster"]:legal_actor(import_record("srd51:monster:"+slug))
        a=build_actor(fixture())
        b=import_record("srd51:spell:fireball",a)
        self.assertNotIn("srd51:spell:fireball",{f["id"] for f in a["features"]})
        b["features"][-1]["components"][0]["formula"]="2d6"
        self.assertEqual(spell_feature("fireball",3,2)["components"][0]["formula"],"8d6")
        with self.assertRaises(ValueError):import_record("srd52:spell:fireball",a)

    def test_A14_unresolved_choice_and_invalid_scores(self):
        cfg=fixture()
        cfg["choices"]["background/language"]=[]
        with self.assertRaisesRegex(ValueError,"Background languages"):build_actor(cfg)
        cfg["method"]="point";cfg["abilities"]={k:15 for k in cfg["abilities"]}
        with self.assertRaisesRegex(ValueError,"Point buy"):build_actor(cfg)
        cfg["method"]="standard"
        with self.assertRaisesRegex(ValueError,"standard array"):build_actor(cfg)

    def test_A16_spell_configuration(self):
        fireball=spell_feature("fireball",3,3,5)
        self.assertEqual(fireball["components"],[dict(type="fire",formula="8d6")])
        self.assertEqual(fireball["area"],dict(shape="circle",radius=20))
        self.assertEqual(fireball["success"],"half")
        self.assertEqual(spell_feature("fire-bolt",3,3,5)["components"][0]["formula"],"2d10")
        self.assertEqual(spell_feature("cure-wounds",-1,2)["components"][0]["formula"],"1d8-1")
        self.assertEqual(spell_feature("moonbeam",3,2)["area"]["triggers"],["entry","start"])

    def test_A15_spent_slots_preserved(self):
        a=build_actor(fixture("wizard",1)); a["slots"]["1"]=0
        cfg=fixture("wizard",2)
        b=build_actor(cfg,a);self.assertEqual(b["slots"]["1"],1)
        self.assertEqual(b["slots"],build_actor(cfg,b)["slots"])


if __name__=="__main__":unittest.main()
