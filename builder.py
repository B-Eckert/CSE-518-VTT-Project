"""2014 character creation. Choice discovery and grant calculation share one implementation."""
from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json
import re

STATS = ("str", "dex", "con", "int", "wis", "cha")
STANDARD = [8, 10, 12, 13, 14, 15]
POINTS = {8:0, 9:1, 10:2, 11:3, 12:4, 13:5, 14:7, 15:9}
SUB_LEVEL = dict(barbarian=3, bard=3, cleric=1, druid=2, fighter=3, monk=3,
                 paladin=3, ranger=3, rogue=3, sorcerer=1, warlock=1, wizard=2)
RESOURCE_NAMES = {"rage_count":"Rage", "action_surges":"Action Surge", "indomitable_uses":"Indomitable",
                  "ki_points":"Ki", "sorcery_points":"Sorcery Points", "channel_divinity_charges":"Channel Divinity"}


@lru_cache(maxsize=1)
def records():
    return json.loads((Path(__file__).parent / "data/srd51.json").read_text())


@lru_cache(maxsize=1)
def index():
    table = defaultdict(dict)
    for row in records():
        table[row["kind"]][row["data"]["index"]] = row["data"]
    return table


def item(kind, slug):
    if not isinstance(slug,str) or slug not in index()[kind]:
        raise ValueError(f"Choose an SRD 5.1 {kind}.")
    return index()[kind][slug]


def number(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be a whole number from {low} to {high}.")
    return value


def bounded_text(value, limit, label):
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValueError(f"Invalid {label}.")
    return value.strip()


def mod(score):
    return (score-10)//2


def refs(rows):
    return [r["index"] for r in rows]


def option_label(opt):
    if isinstance(opt,str): return opt.title()
    if "choice" in opt: return opt["choice"].get("desc","Choose an option")
    if "items" in opt: return ", ".join(option_label(i) for i in opt["items"])
    if "of" in opt: return f"{opt['count']} × {opt['of']['name']}"
    if "ability_score" in opt: return f"{opt['ability_score']['name']} +{opt['bonus']}"
    return opt.get("item",opt).get("name",opt.get("string","Choice"))


def option_key(opt, position):
    if isinstance(opt,str): return opt
    return (opt.get("item") or opt.get("of") or opt.get("ability_score") or opt).get("index",str(position))


class Plan:
    def __init__(self, config, strict):
        if not isinstance(config,dict):
            raise ValueError("Invalid builder configuration.")
        self.config, self.strict = config, strict
        self.picks = config.get("choices",{})
        if not isinstance(self.picks,dict) or len(self.picks)>300:
            raise ValueError("Invalid choice list.")
        self.questions, self.features = [], {}
        self.profs, self.languages, self.inventory = set(), set(), Counter()
        self.spells, self.book, self.expertise = set(), set(), set()
        self.racial_spells, self.resist = set(), set()
        self.base = config.get("abilities",dict(zip(STATS,[15,14,13,12,10,8])))
        if not isinstance(self.base,dict) or set(self.base) != set(STATS):
            raise ValueError("Supply all six ability scores.")
        for stat in STATS: number(self.base[stat],1,20,stat.upper())
        method = config.get("method","standard")
        if method not in {"standard","point","manual","rolled"}: raise ValueError("Invalid ability method.")
        if strict and method=="standard" and sorted(self.base.values()) != STANDARD:
            raise ValueError("Assign the standard array once each (15, 14, 13, 12, 10, 8).")
        if strict and method=="point" and (not all(v in POINTS for v in self.base.values()) or sum(POINTS[v] for v in self.base.values())>27):
            raise ValueError("Point buy allows 27 points and scores from 8 to 15.")
        if strict and method=="rolled" and not all(3<=v<=18 for v in self.base.values()):
            raise ValueError("Rolled ability scores must be 3–18.")
        self.abilities = dict(self.base)
        self.level = number(config.get("level",1),1,20,"Level")
        self.cls = item("class",config.get("cls"))
        self.race = item("race",config.get("race"))
        self.bg = item("background",config.get("background","acolyte"))
        self.subrace = item("subrace",config.get("subrace")) if self.race["subraces"] else {}
        if self.subrace and self.subrace["race"]["index"]!=self.race["index"]:
            raise ValueError("Select a subrace belonging to the chosen race.")
        self.subclass = item("subclass",config.get("subclass")) if self.level>=SUB_LEVEL[self.cls["index"]] else {}
        if self.subclass and self.subclass["class"]["index"]!=self.cls["index"]:
            raise ValueError("Select a subclass belonging to the chosen class.")
        self.row = item("level",f"{self.cls['index']}-{self.level}")
        self.make_grants()

    def ask(self, key, label, values, count=1, repeat=False, optional=False):
        if not count: return []
        opts = {option_key(o,i):o for i,o in enumerate(values)}
        self.questions.append(dict(key=key,label=label,count=count,repeat=repeat,optional=optional,
                                   options=[dict(value=k,label=option_label(o)) for k,o in opts.items()]))
        picks = self.picks.get(key,[])
        if not isinstance(picks,list) or len(picks)>100 or any(not isinstance(x,str) for x in picks):
            raise ValueError(f"Invalid choices for {label}.")
        valid = [x for x in picks if x in opts]
        if self.strict and (len(valid)!=len(picks) or len(valid)>count or
                            (not optional and len(valid)!=count) or (not repeat and len(valid)!=len(set(valid)))):
            raise ValueError(f"{label} — choose {'up to ' if optional else ''}{count}.")
        return [opts[x] for x in valid]

    def tree(self,key,label,spec,kind):
        source = spec["from"]
        if "equipment_category" in source:
            options = item("equipment-category",source["equipment_category"]["index"])["equipment"]
        elif source.get("option_set_type")=="resource_list":
            options = list(index()[kind].values())
        else: options = source.get("options",[])
        if kind in ("feature","trait"):
            options=[o for n,o in enumerate(options) if f"srd51:{kind}:{option_key(o,n)}" not in self.features]
        if kind in ("proficiency","language"):
            used = self.profs if kind=="proficiency" else self.languages
            options = [x for n,x in enumerate(options) if option_key(x,n) not in used]
        for pos,opt in enumerate(self.ask(key,spec.get("desc") or label,options,spec["choose"],kind=="equipment")):
            self.consume(f"{key}/{pos}",label,opt,kind)

    def consume(self,key,label,opt,kind):
        if isinstance(opt,str): return
        if "choice" in opt: self.tree(key,label,opt["choice"],kind); return
        if "items" in opt:
            for i,child in enumerate(opt["items"]): self.consume(f"{key}/{i}",label,child,kind)
            return
        ref = opt.get("item") or opt.get("of") or opt.get("ability_score") or opt
        slug = ref.get("index")
        if kind=="equipment": self.inventory[slug]+=opt.get("count",1)
        elif kind=="proficiency": self.profs.add(slug)
        elif kind=="language": self.languages.add(slug)
        elif kind=="ability": self.abilities[slug]+=opt["bonus"]
        elif kind=="spell": self.spells.add(slug)
        elif kind in {"trait","feature"}: self.grant(kind,slug,label)

    def grant(self,kind,slug,origin):
        row = item(kind,slug)
        fid = f"srd51:{kind}:{slug}"
        if fid in self.features: return
        self.features[fid] = dict(id=fid, name=row["name"],mode="manual",description="\n\n".join(row.get("desc",[])),
                                  grant=dict(source="SRD 5.1",origin=origin,level=row.get("level",1),record=fid))
        self.profs.update(refs(row.get("proficiencies",[])))
        if slug=="bonus-proficiency" and self.subclass.get("index")=="life":self.profs.add("heavy-armor")
        if slug=="bonus-proficiencies" and self.subclass.get("index")=="lore":
            options=[r for k,r in index()["proficiency"].items() if k.startswith("skill-") and k not in self.profs]
            self.profs.update(refs(self.ask(fid+"/skills","College of Lore skill proficiencies",options,3)))
        if slug=="dwarven-resilience":self.resist.add("poison")
        if slug=="hellish-resistance":self.resist.add("fire")
        if slug=="infernal-legacy":
            self.spells.add("thaumaturgy");self.racial_spells.add("thaumaturgy")
            for required,spell in [(3,"hellish-rebuke"),(5,"darkness")]:
                if self.level>=required:self.spells.add(spell);self.racial_spells.add(spell)
        if slug.startswith("draconic-ancestry-"):
            self.resist.add(row["trait_specific"]["damage_type"]["index"])
        if slug=="additional-fighting-style" and self.strict:
            other=self.picks.get("srd51:feature:fighter-fighting-style/subfeature_options",[])
            current=self.picks.get(fid+"/subfeature_options",[])
            if set(other)&set(current):raise ValueError("Choose a different additional fighting style.")
        for field,typ in [("proficiency_choices","proficiency"),("language_options","language")]:
            if field in row: self.tree(f"{fid}/{field}",row["name"],row[field],typ)
        specific = row.get("feature_specific",row.get("trait_specific",{}))
        for field,typ in [("subfeature_options","feature"),("subtrait_options","trait"),("spell_options","spell"),
                          ("terrain_type_options","string"),("enemy_type_options","string")]:
            if field in specific:
                before=set(self.spells)
                self.tree(f"{fid}/{field}",row["name"],specific[field],typ)
                if kind=="trait":self.racial_spells.update(self.spells-before)
        if "expertise_options" in specific:
            options = [item("proficiency",s) for s in sorted(self.profs-self.expertise) if s.startswith("skill-") or s=="thieves-tools" and self.cls["index"]=="rogue"]
            selected = self.ask(fid+"/expertise",row["name"],options,2)
            self.expertise.update(refs(selected))

    def make_grants(self):
        race,sub,cls,bg = self.race,self.subrace,self.cls,self.bg
        self.profs.update(refs(bg["starting_proficiencies"]+cls["proficiencies"]))
        self.languages.update(refs(race["languages"]))
        for source in [race,sub]:
            for bonus in source.get("ability_bonuses",[]): self.abilities[bonus["ability_score"]["index"]]+=bonus["bonus"]
        if "ability_bonus_options" in race: self.tree("race/ability","Racial ability increases",race["ability_bonus_options"],"ability")
        for ref in race["traits"]+sub.get("racial_traits",[]): self.grant("trait",ref["index"],sub.get("name") if ref in sub.get("racial_traits",[]) else race["name"])
        if "language_options" in race: self.tree("race/language",race["name"]+" language",race["language_options"],"language")
        self.tree("background/language","Background languages",bg["language_options"],"language")
        for i,spec in enumerate(cls["proficiency_choices"]): self.tree(f"class/proficiency/{i}","Class proficiencies",spec,"proficiency")
        for label,source in [("class",cls),("background",bg)]:
            for ref in source["starting_equipment"]: self.inventory[ref["equipment"]["index"]]+=ref["quantity"]
            for i,spec in enumerate(source["starting_equipment_options"]):
                self.tree(f"{label}/equipment/{i}",source["name"]+" starting equipment",spec,"equipment")
        fid="srd51:background:"+bg["index"]
        self.features[fid]=dict(id=fid,name=bg["feature"]["name"],mode="manual",description="\n\n".join(bg["feature"]["desc"]),
                                grant=dict(origin=bg["name"],level=1,record=fid,source="SRD 5.1"))
        for level in range(1,self.level+1):
            for source in [cls,self.subclass]:
                row=index()["level"].get(f"{source.get('index')}-{level}",{})
                for ref in row.get("features",[]):
                    self.grant("feature",ref["index"],source["name"])
                    if ref["name"]=="Ability Score Improvement":
                        picks=self.ask("asi/"+ref["index"],f"Level {level} ability improvement",list(STATS),2,repeat=True)
                        for stat in picks:
                            if self.strict and self.abilities[stat]>=20: raise ValueError("An ASI cannot increase a score above 20.")
                            self.abilities[stat]+=1
        if "srd51:feature:primal-champion" in self.features:
            for stat in ("str","con"): self.abilities[stat]=min(24,self.abilities[stat]+4)
        self.spell_choices()

    def spell_choices(self):
        cls=self.cls["index"]
        casting=self.row.get("spellcasting",{})
        self.slot_max={str(i):casting[f"spell_slots_level_{i}"] for i in range(1,10) if casting.get(f"spell_slots_level_{i}")}
        highest=max(map(int,self.slot_max),default=0)
        domain=[]
        if self.subclass:
            for pick in self.subclass.get("spells",[]):
                minimum=int(pick["prerequisites"][0]["index"].rsplit("-",1)[1])
                if minimum<=self.level and all(p["type"]!="feature" or "srd51:feature:"+p["index"] in self.features for p in pick["prerequisites"]): domain.append(pick["spell"]["index"])
        allspells=[s for s in index()["spell"].values() if cls in refs(s["classes"]) or s["index"] in domain]
        def options(levelmin,levelmax):
            return [s for s in allspells if levelmin<=s["level"]<=levelmax and s["index"] not in self.spells]
        for s in self.ask("class/cantrips","Class cantrips",options(0,0),casting.get("cantrips_known",0)+int("srd51:feature:bonus-cantrip" in self.features)): self.spells.add(s["index"])
        if cls in ("paladin","cleric","druid"): self.spells.update(domain)
        if cls=="wizard":
            # Every spellbook starts with six 1st-level spells. At each further
            # level, only spells of levels available at that wizard level qualify.
            for n in range(1,self.level+1):
                cap=min(9,(n+1)//2)
                available=[s for s in options(1,cap) if s["index"] not in self.book]
                for s in self.ask(f"book/{n}",f"Level {n} spellbook additions",available,6 if n==1 else 2):
                    self.book.add(s["index"])
        secrets_count=0
        if cls=="bard":
            for fid in ("additional-magical-secrets","magical-secrets-1","magical-secrets-2","magical-secrets-3"):
                if "srd51:feature:"+fid not in self.features:continue
                grant_level=item("feature",fid)["level"]
                max_spell=min(9,(grant_level+1)//2)
                lawful=[s for s in index()["spell"].values() if s["level"]<=max_spell and s["index"] not in self.spells]
                selected=self.ask(fid+"/spells",f"Level {grant_level} magical secrets",lawful,2)
                self.spells.update(refs(selected))
                if fid!="additional-magical-secrets":secrets_count+=2
        if cls=="warlock":
            for tier,minimum in [(6,11),(7,13),(8,15),(9,17)]:
                if self.level>=minimum:
                    self.spells.update(refs(self.ask(f"arcanum/{tier}",f"Level {tier} Mystic Arcanum",options(tier,tier),1)))
        if casting.get("spells_known"):
            self.spells.update(refs(self.ask("class/known","Known spells",options(1,highest),casting["spells_known"]-secrets_count)))
        elif highest:
            ability=self.cls.get("spellcasting",{}).get("spellcasting_ability",{}).get("index","wis")
            count=max(1,mod(self.abilities[ability])+(self.level//2 if cls=="paladin" else self.level))
            available=[s for s in options(1,highest) if cls!="wizard" or s["index"] in self.book]
            self.spells.update(refs(self.ask("class/prepared","Prepared spells",available,count,optional=True)))
        for slug in self.spells:
            self.grant("spell",slug,self.cls["name"] if slug not in domain else self.subclass.get("name",self.cls["name"]))
        if "srd51:feature:eldritch-invocations" in self.features:
            known=set(self.features)
            invocations=item("feature","eldritch-invocations")["feature_specific"]["invocations"]
            def eligible(inv):
                row=item("feature",inv["index"])
                for pre in row.get("prerequisites",[]):
                    if pre["type"]=="level" and self.level<int(pre["level"]):return False
                    if pre["type"] in ("spell","feature") and f"srd51:{pre['type']}:{pre[pre['type']].split('/')[-1]}" not in known:return False
                return row.get("level",0)<=self.level
            choices=self.ask("class/invocations","Eldritch invocations",[r for r in invocations if eligible(r)],self.row["class_specific"]["invocations_known"])
            for r in choices:self.grant("feature",r["index"],self.cls["name"])


def choices_for(config):
    return Plan(config,False).questions


# Only reviewed spells receive preconfigured automation. The full SRD description
# stays on the actor for target restrictions and secondary effects.
AUTO_SPELLS = {"fire-bolt","ray-of-frost","shocking-grasp","chill-touch","guiding-bolt","inflict-wounds",
               "sacred-flame","acid-splash","poison-spray","burning-hands","fireball","shatter",
               "lightning-bolt","cone-of-cold","cure-wounds","healing-word","moonbeam"}


def spell_feature(slug, ability_mod, proficiency, actor_level=1, slot=None):
    spell=item("spell",slug)
    base=spell["level"]
    slot=base if slot is None else slot
    if slot<base or (not base and slot): raise ValueError("Invalid spell slot.")
    area=spell.get("area_of_effect",{})
    f=dict(id="srd51:spell:"+slug,name=spell["name"],mode="manual",slot=slot,
           range=5 if spell["range"]=="Touch" else int(spell["range"].split()[0]) if re.match(r"^\d+ feet",spell["range"]) else 0,
           description="\n\n".join(spell["desc"]+spell.get("higher_level",[])))
    if area and area["type"] in ("cube","sphere","line","cylinder","cone"):
        shape=area["type"]
        f["area"]=dict(shape="circle" if shape=="sphere" else shape)
        f["area"]["radius" if shape in ("sphere","cylinder") else "length"]=area["size"]
        if shape=="line":f["area"]["width"]=5
    if slug not in AUTO_SPELLS: return f
    if spell.get("heal_at_slot_level"):
        f.update(mode="heal",components=[dict(type="healing",formula=spell["heal_at_slot_level"][str(slot)].replace(" + MOD",f"{ability_mod:+d}"))])
    else:
        parts=[]
        for part in spell.get("damage",[]):
            if part.get("damage_at_slot_level"):
                formula=part["damage_at_slot_level"][str(slot)]
            else:
                scale=part.get("damage_at_character_level",{})
                threshold=max((int(k) for k in scale if int(k)<=actor_level),default=1)
                formula=scale[str(threshold)]
            parts.append(dict(type=part["damage_type"]["index"],formula=formula.replace(" + MOD",f"{ability_mod:+d}")))
        f.update(components=parts)
        if spell.get("attack_type"):f.update(mode="attack",bonus=ability_mod+proficiency)
        elif spell.get("dc"):
            f.update(mode="save",save=spell["dc"]["dc_type"]["index"],success="half" if spell["dc"]["dc_success"]=="half" else "zero")
    if slug=="moonbeam":
        f["area"].update(height=40,persistent=True,triggers=["entry","start"],frequency="turn",shared=True,
                         duration=10,concentration=True,forced=True)
    return f


def weapon_grant(k,plan):
    eq=item("equipment",k)
    if not eq.get("damage"):return None
    props=refs(eq.get("properties",[]))
    ability="dex" if eq.get("weapon_range")=="Ranged" or ("finesse" in props and plan.abilities["dex"]>plan.abilities["str"]) else "str"
    score=mod(plan.abilities[ability])
    # Category or weapon-specific training can supply proficiency.
    proficient=any(item("proficiency",prof).get("reference",{}).get("index")==k for prof in plan.profs)
    specific={k+"s",k+"es",k.replace("crossbow-","crossbows-"),k.replace("sword","swords")}
    proficient=proficient or bool(plan.profs & ({eq.get("weapon_category","").lower()+"-weapons"}|specific))
    damage=eq["damage"]
    fid="srd51:equipment:"+k
    return dict(id=fid,name=eq["name"],mode="attack",bonus=score+(plan.row["prof_bonus"] if proficient else 0),
                components=[dict(type=damage["damage_type"]["index"],formula=damage["damage_dice"]+f"{score:+d}")],
                range=eq.get("range",{}).get("normal",5),description="One weapon attack with the listed ability modifier.",
                grant=dict(source="SRD 5.1",record=fid,origin="Starting equipment",level=1))


def build_actor(config,previous=None):
    """Calculate a new actor or a compatible level-up, without changing either argument."""
    plan = Plan(config,True)
    name=bounded_text(config.get("name",""),100,"character name")
    if not name: raise ValueError("Name your character.")
    old=previous or {}
    base=old.get("buildConfig") or {}
    if previous and (not base or plan.level<old.get("level",1) or any(base.get(k)!=config.get(k) for k in ("cls","race","subrace","background"))):
        raise ValueError("Level up the original single-class build. Use the sheet for manual rebuilds.")
    calculated_abilities=dict(plan.abilities)
    for key,expected in base.get("abilityDefaults",{}).items():
        previous_value=old.get("abilities",{}).get(key,expected)
        if previous_value!=expected: plan.abilities[key]=previous_value
    die=plan.cls["hit_die"]
    rolls=config.get("hpRolls",{})
    if not isinstance(rolls,dict):raise ValueError("Invalid HP rolls.")
    hp=0
    hardiness=int("srd51:trait:dwarven-toughness" in plan.features)+int("srd51:feature:draconic-resilience" in plan.features)
    for n in range(1,plan.level+1):
        raw=die if n==1 else rolls.get(str(n),die//2+1)
        hp+=max(1,number(raw,1,die,"Hit die")+mod(plan.abilities["con"]))+hardiness
    slots=plan.slot_max
    oldslots=base.get("slotMax",{})
    available={i:max(0,v-max(0,oldslots.get(i,0)-old.get("slots",{}).get(i,0))) for i,v in slots.items()}
    casting_stat=plan.cls.get("spellcasting",{}).get("spellcasting_ability",{}).get("index","cha" if plan.cls["index"]=="warlock" else "int")
    for slug in plan.spells:
        fid="srd51:spell:"+slug
        effective_slot=min(map(int,slots),default=0) if plan.cls["index"]=="warlock" and item("spell",slug)["level"] else None
        is_arcanum=plan.cls["index"]=="warlock" and item("spell",slug)["level"]>5
        if slug in plan.racial_spells or is_arcanum:
            effective_slot=None
        stat=("cha" if plan.race["index"]=="tiefling" else "int") if slug in plan.racial_spells else casting_stat
        plan.features[fid].update(spell_feature(slug,mod(plan.abilities[stat]),plan.row["prof_bonus"],plan.level,effective_slot))
        if is_arcanum:plan.features[fid].update(uses=1,maxUses=1,slot=0)
        if slug in plan.racial_spells:
            plan.features[fid]["grant"]["origin"]=plan.race["name"]
            if item("spell",slug)["level"]:plan.features[fid].update(uses=1,maxUses=1,slot=0)
    for fid,feature in list(plan.features.items()):
        if not fid.startswith("srd51:trait:draconic-ancestry-"):continue
        breath=item("trait",fid.split(":")[-1])["trait_specific"]["breath_weapon"]
        area=breath["area_of_effect"]
        dmg=breath["damage"][0]
        value=max(int(k) for k in dmg["damage_at_character_level"] if int(k)<=plan.level)
        breath_id="srd51:trait:breath-weapon"
        f=plan.features.get(breath_id)
        if f:f.update(mode="save",save=breath["dc"]["dc_type"]["index"],dc=8+plan.row["prof_bonus"]+mod(plan.abilities["con"]),
                      success="half",uses=1,maxUses=1,range=0,area=dict(shape=area["type"],length=area["size"],width=5,includeSource=False),
                      components=[dict(type=dmg["damage_type"]["index"],formula=dmg["damage_at_character_level"][str(value)])])
    for k in plan.inventory:
        f=weapon_grant(k,plan)
        if f:plan.features[f["id"]]=f
    default_fields={fid:{k:deepcopy(v) for k,v in f.items() if k not in ("description","grant")} for fid,f in plan.features.items()}
    if oldslots and plan.cls["index"]=="warlock" and len(slots)==1:
        key=next(iter(slots))
        spent=max(0,sum(oldslots.values())-sum(old.get("slots",{}).values()))
        available[key]=max(0,slots[key]-spent)
    oldfeatures={f["id"]:f for f in old.get("features",[])}
    for fid,f in plan.features.items():
        if fid in oldfeatures:
            # Apply new derived rolls while retaining actor-specific edits and uses.
            prior_defaults=base.get("featureDefaults",{}).get(fid,{})
            for key,value in oldfeatures[fid].items():
                if key not in prior_defaults or value!=prior_defaults[key]: f[key]=deepcopy(value)
    removed=[f["name"] for fid,f in oldfeatures.items() if f.get("grant") and fid not in plan.features]
    if removed and not config.get("confirmRemoved"):raise ValueError("Confirm feature removal: "+", ".join(removed))
    manual=[f for fid,f in oldfeatures.items() if fid not in plan.features and not f.get("grant")]
    ability=plan.cls.get("spellcasting",{}).get("spellcasting_ability",{}).get("index","cha" if plan.cls["index"]=="warlock" else "int")
    prof=plan.row["prof_bonus"]
    cfg={k:deepcopy(config[k]) for k in ("name","cls","race","subclass","subrace","background","abilities","method","level","hpRolls","choices") if k in config}
    cfg.update(slotMax=dict(slots),calculatedHp=hp,featureDefaults=default_fields,abilityDefaults=calculated_abilities)
    resource_max={name:value for key,value in plan.row.get("class_specific",{}).items() for name in [RESOURCE_NAMES.get(key)] if name and value}
    if "srd51:feature:second-wind" in plan.features:resource_max["Second Wind"]=1
    if plan.cls["index"]=="bard": resource_max["Bardic Inspiration"]=max(1,mod(plan.abilities["cha"]))
    if plan.cls["index"]=="paladin":
        resource_max["Lay on Hands"]=5*plan.level
        resource_max["Divine Sense"]=max(1,1+mod(plan.abilities["cha"]))
    if plan.cls["index"]=="druid" and plan.level>=2: resource_max["Wild Shape"]=2 if plan.level<20 else 9999
    cfg["resourceMax"]=resource_max
    resources=deepcopy(old.get("resources",{}))
    if not isinstance(resources,dict): resources={}
    for key,total in resource_max.items():
        oldtotal=base.get("resourceMax",{}).get(key,0)
        resources[key]=max(0,total-max(0,oldtotal-resources.get(key,0)))
    max_hp=max(1,old.get("maxHp",0)+hp-base.get("calculatedHp",0))
    actor={**deepcopy(old),"name":name,"kind":"pc","hp": min(max_hp,max(0,old.get("hp",0)+max_hp-old.get("maxHp",0))),
           "maxHp":max_hp,"temp":old.get("temp",0),"abilities":dict(plan.abilities),"level":plan.level,"slots":available,
           "features":manual+list(plan.features.values()),"buildConfig":cfg,"race":plan.race["name"],"subrace":plan.subrace.get("name",""),
           "class":plan.cls["name"],"subclass":plan.subclass.get("name",""),"background":plan.bg["name"],"hitDie":die,
           "proficiencyBonus":prof,"saveProfs":refs(plan.cls["saving_throws"]),"castingAbility":ability,
           "resources":resources,"spellDC":8+prof+mod(plan.abilities[ability]),"spellAttack":prof+mod(plan.abilities[ability]),
           "proficiencies":sorted(set(old.get("proficiencies",[]))|{item("proficiency",k)["name"] for k in plan.profs}),
           "languages":sorted(set(old.get("languages",[]))|{item("language",k)["name"] for k in plan.languages}),
           "expertise":sorted(plan.expertise),"knownSpells":sorted(plan.spells),"spellbook":sorted(plan.book),"notes":old.get("notes","")}
    dexmod=mod(plan.abilities["dex"])
    body_ac=10+dexmod
    armor=[item("equipment",k) for k in plan.inventory if "armor_class" in item("equipment",k) and k!="shield"]
    # A starting suit is worn when it improves the result. The sheet can override AC.
    for gear in armor:
        val=gear["armor_class"]
        body_ac=max(body_ac,val["base"]+(min(dexmod,val.get("max_bonus",dexmod)) if val["dex_bonus"] else 0))
    if plan.cls["index"]=="barbarian":body_ac=max(body_ac,10+dexmod+mod(plan.abilities["con"]))
    if plan.cls["index"]=="monk" and not plan.inventory["shield"]:body_ac=max(body_ac,10+dexmod+mod(plan.abilities["wis"]))
    if "srd51:feature:draconic-resilience" in plan.features:body_ac=max(body_ac,13+dexmod)
    equipped_ac=body_ac+2*int(bool(plan.inventory["shield"]))
    if armor and "srd51:feature:fighter-fighting-style-defense" in plan.features:equipped_ac+=1
    calculated=dict(ac=equipped_ac, initiative=dexmod, spellDC=actor["spellDC"], spellAttack=actor["spellAttack"])
    prev_derived=base.get("derived",{})
    for key,val in calculated.items():
        actor[key]=old[key] if key in old and old[key]!=prev_derived.get(key,old[key]) else val
    cfg["derived"]=calculated
    actor["resist"]=sorted(set(old.get("resist",[]))|plan.resist)
    actor["hitDice"]=f"{plan.level}d{die}"
    actor["role"]=plan.race["name"]+" "+plan.cls["name"].lower()
    derived_skills={}
    for skill,row in index()["skill"].items():
        slug="skill-"+skill
        derived_skills[skill]=mod(plan.abilities[row["ability_score"]["index"]])+(prof*(2 if slug in plan.expertise else 1) if slug in plan.profs else 0)
    actor["skills"]={k:old.get("skills",{}).get(k,v) if old.get("skills",{}).get(k,v)!=base.get("skillDefaults",{}).get(k,old.get("skills",{}).get(k,v)) else v for k,v in derived_skills.items()}
    cfg["skillDefaults"]=derived_skills
    if not previous:
        actor.update(speed=plan.race["speed"],
                     inventory="\n".join(f"{qty} × {item('equipment',k)['name']}" for k,qty in plan.inventory.items()),
                     currency={"gp":plan.bg["starting_gold"]["quantity"]},conditions=[],defenses={})
    return actor

_DAMAGE_TYPES = {"acid","bludgeoning","cold","fire","force","lightning","necrotic","piercing","poison","psychic","radiant","slashing","thunder"}
_ABILITY_NAMES = ("strength","dexterity","constitution","intelligence","wisdom","charisma")


def import_record(record_id, previous=None):
    """Copy a compendium entry into the caller's sheet or a new NPC template."""
    if not isinstance(record_id,str) or len(record_id)>150 or not record_id.startswith("srd51:"):
        raise ValueError("Select a 2014 SRD 5.1 record.")
    parts=record_id.split(":")
    if len(parts)!=3:raise ValueError("Invalid SRD record ID.")
    _,kind,slug=parts
    r=item(kind,slug)
    if previous is None:
        if kind!="monster":raise ValueError("Choose a monster to create an NPC template.")
        feats=[]
        for section in ("special_abilities","actions","bonus_actions","reactions","legendary_actions"):
            for n,entry in enumerate(r.get(section,[])):
                f=dict(id=f"{record_id}:{section}:{n}",name=entry["name"],description=entry.get("desc",""),mode="manual",
                       sourceRecord=record_id,activation=section.replace("_"," "))
                damage=entry.get("damage",[])
                if section=="actions" and "attack_bonus" in entry and damage and all(
                    isinstance(p,dict) and re.fullmatch(r"\d+d\d+(?:\s*[+-]\s*\d+)?|\d+",p.get("damage_dice",""))
                    and "damage_type" in p for p in damage
                ):
                    f.update(mode="attack",bonus=entry["attack_bonus"],components=[
                        dict(type=p["damage_type"]["index"],formula=p["damage_dice"].replace(" ","")) for p in damage])
                    reach=re.search(r"(?:reach|range) (\d+)",entry["desc"],re.I)
                    if reach:f["range"]=int(reach[1])
                feats.append(f)
        profs={p["proficiency"]["index"]:p["value"] for p in r.get("proficiencies",[])}
        hp=r["hit_points"]
        return dict(name=r["name"],kind="npc",template=True,sourceRecord=record_id,hp=hp,maxHp=hp,temp=0,
                    ac=r["armor_class"][0]["value"],level=1,role=f"{r['size']} {r['type']} · CR {r['challenge_rating']}",
                    abilities=dict(zip(STATS,(r[k] for k in _ABILITY_NAMES))),saveProfs=[],saves={k:profs["saving-throw-"+k] for k in STATS if "saving-throw-"+k in profs},
                    skills={k[6:]:v for k,v in profs.items() if k.startswith("skill-")},
                    resist=[d for d in r["damage_resistances"] if d in _DAMAGE_TYPES],immune=[d for d in r["damage_immunities"] if d in _DAMAGE_TYPES],
                    vulnerable=[d for d in r["damage_vulnerabilities"] if d in _DAMAGE_TYPES],conditionImmune=refs(r["condition_immunities"]),
                    conditions=[],slots={},speed=int(re.search(r"\d+",r["speed"].get("walk","0"))[0]),hitDice=r["hit_points_roll"],
                    languages=[x.strip() for x in r["languages"].split(",") if x.strip()],senses=", ".join(f"{k}: {v}" for k,v in r.get("senses",{}).items()),
                    notes="\n".join([r.get("desc",""),"Movement: "+", ".join(f"{k} {v}" for k,v in r["speed"].items())]+
                               [field.replace("_"," ").title()+": "+", ".join(r[field]) for field in ("damage_resistances","damage_immunities","damage_vulnerabilities") if r[field]]),
                    features=feats)
    if kind not in {"spell","feature","feat","trait","equipment","magic-item"}:raise ValueError("This record cannot be added to a character sheet.")
    a=deepcopy(previous)
    if any(f["id"]==record_id for f in a.get("features",[])):raise ValueError("This record is already on the sheet.")
    desc=r.get("desc",[])
    f=dict(id=record_id,name=r["name"],description="\n\n".join(desc) if isinstance(desc,list) else desc,mode="manual")
    if kind=="spell":f.update(spell_feature(slug,mod(a["abilities"][a.get("castingAbility","int")]),2+(a.get("level",1)-1)//4,a.get("level",1)))
    if kind in {"equipment","magic-item"}:
        inv=a.get("inventory","")
        if isinstance(inv,str):a["inventory"]=(inv+"\n"+r["name"]).strip()
    f["sourceRecord"]=record_id
    a.setdefault("features",[]).append(f)
    return a
