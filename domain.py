"""Typed transport contracts for the local campaign service."""
from typing import Literal, NotRequired, TypedDict

class Member(TypedDict):
    id: str
    name: str
    role: Literal["dm", "player"]

class DamageComponent(TypedDict):
    type: str
    formula: str

class Feature(TypedDict):
    id: str
    name: str
    mode: Literal["attack", "save", "damage", "heal", "manual", "utility", "reaction"]
    components: NotRequired[list[DamageComponent]]
    slot: NotRequired[int]
    uses: NotRequired[int]
    area: NotRequired[dict]

class Actor(TypedDict):
    id: str
    name: str
    kind: Literal["pc", "npc"]
    owner: str
    abilities: dict[str, int]
    ac: int
    hp: int
    maxHp: int
    temp: int
    features: list[Feature]
    revision: int

class Token(TypedDict):
    id: str
    actor: str
    scene: str
    x: float
    y: float
    size: float
    layer: Literal["Token", "GM"]
    visible: bool

class RollCard(TypedDict):
    formula: str
    parts: list[dict]
    total: int
    critical: bool

class Command(TypedDict):
    commandId: str
    revision: int
    type: str
    fields: dict
