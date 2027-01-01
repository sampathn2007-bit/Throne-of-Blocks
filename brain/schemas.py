from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from brain.config import REPO_ROOT

ACTION_MENU_PATH = REPO_ROOT / "shared" / "action_menu.json"


def load_action_menu() -> list[str]:
    data = json.loads(ACTION_MENU_PATH.read_text(encoding="utf-8"))
    types = data.get("types")
    if not isinstance(types, list) or not types:
        raise ValueError(f"Invalid action menu: {ACTION_MENU_PATH}")
    return [str(t) for t in types]


ACTION_MENU: list[str] = load_action_menu()
ACTION_MENU_SET: frozenset[str] = frozenset(ACTION_MENU)

VALID_RULER_OPS: frozenset[str] = frozenset({
    "goto", "mine", "place", "say", "wait", "repeat",
    "craft", "smelt", "equip", "eat", "attack", "follow", "if",
})
VALID_AIM_KINDS: frozenset[str] = frozenset({
    "mine", "fell_trees", "farm", "build", "haul", "guard", "patrol", "follow", "idle",
})
VALID_EVENT_TYPES: frozenset[str] = frozenset({
    "villager_hit", "villager_killed", "villager_protected", "item_stolen",
    "property_destroyed", "gift_given", "trade_done", "village_discovered",
    "village_won_over", "character_killed", "ruler_died", "build_started",
    "build_finished", "region_exhausted", "caravan_raided", "battle_started",
    "battle_ended", "captive_taken", "captive_escaped", "slave_revolt_started",
    "speech_heard",
})


def new_msg_id() -> str:
    return f"m_{uuid.uuid4()}"


def new_order_id() -> str:
    return f"o_{uuid.uuid4()}"


class Position(BaseModel):
    model_config = ConfigDict(extra="ignore")
    x: int
    y: int
    z: int
    dim: Literal["overworld", "nether"]


class Envelope(BaseModel):
    model_config = ConfigDict(extra="ignore")
    v: int
    type: str
    id: str = Field(pattern=r"^m_")
    tick: int | None = Field(default=None, ge=0)
    reply_to: str | None = None
    payload: dict[str, Any]


# --- Mod -> Brain payloads ---

class HelloPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    protocol: int
    mod_version: str
    mc_version: str
    world_id: str
    tick: int = Field(ge=0)
    project_world: bool


class EventPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    type: str
    actors: list[str]
    target: str | None = None
    pos: Position | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    witnesses: list[str] = Field(default_factory=list)


class InterruptPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    character: str
    reason: Literal["aim_done", "aim_failed", "attacked", "spoken_to", "low_hp", "plan_blocked", "idle"]
    snapshot: dict[str, Any] = Field(default_factory=dict)


class InventoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    item: str
    count: int = Field(ge=0)


class StateUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    character: str
    hp: float
    food: int
    pos: Position
    inventory: list[InventoryItem] = Field(default_factory=list)
    body: Literal["player", "npc"]


class WorldStatsPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    tps: float
    entities: int
    loaded_chunks: int
    players: int
    dynasties: int
    jvm_used_mb: float


class DeathPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    character: str
    cause: str
    killer: str | None = None
    pos: Position


class OrderResultPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: str
    status: Literal["accepted", "rejected", "completed", "failed", "cancelled"]
    reason: str | None = None
    progress: Any = None


class ErrorPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: Literal[
        "invalid_payload",
        "unsupported_version",
        "unknown_type",
        "unknown_character",
        "order_rejected",
        "internal",
    ]
    message: str
    about: str | None = None


# --- Brain -> Mod payloads ---

class SetAimPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: str = Field(default_factory=new_order_id)
    characters: list[str]
    aim: dict[str, Any]
    priority: int = 5

    @field_validator("aim")
    @classmethod
    def check_aim_kind(cls, val: dict[str, Any]) -> dict[str, Any]:
        if val.get("kind") not in VALID_AIM_KINDS:
            raise ValueError(f"Unknown aim.kind: {val.get('kind')!r}")
        return val


class RulerActionPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: str = Field(default_factory=new_order_id)
    character: str
    plan_id: str = "p_test"
    steps: list[dict[str, Any]]

    @field_validator("steps")
    @classmethod
    def check_steps(cls, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for step in steps:
            if step.get("op") not in VALID_RULER_OPS:
                raise ValueError(f"Unknown step op: {step.get('op')!r}")
        return steps


class SayPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: str = Field(default_factory=new_order_id)
    character: str
    text: str
    radius: int = Field(default=24, ge=1)


class BodySwapPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: str = Field(default_factory=new_order_id)
    character: str
    to: Literal["player", "npc"]


class WorldActionPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: str = Field(default_factory=new_order_id)
    type: Literal["random_event", "provocateur", "ceremony", "tick_freeze", "tick_unfreeze", "camera_focus"]
    data: dict[str, Any] = Field(default_factory=dict)


INBOUND_PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "hello": HelloPayload,
    "event": EventPayload,
    "interrupt": InterruptPayload,
    "state_update": StateUpdatePayload,
    "world_stats": WorldStatsPayload,
    "death": DeathPayload,
    "order_result": OrderResultPayload,
    "error": ErrorPayload,
}

OUTBOUND_PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "set_aim": SetAimPayload,
    "ruler_action": RulerActionPayload,
    "say": SayPayload,
    "body_swap": BodySwapPayload,
    "world_action": WorldActionPayload,
}


# --- Decision JSON Schema & dynamic validator ---

def build_decision_schema(caps: dict[str, int]) -> dict[str, Any]:
    return {
        "type": "object",
        "required": ["thought", "action", "line"],
        "additionalProperties": False,
        "properties": {
            "thought": {"type": "string", "minLength": 1, "maxLength": int(caps["thought"])},
            "action": {
                "type": "object",
                "required": ["type", "target", "detail"],
                "additionalProperties": False,
                "properties": {
                    "type": {"type": "string", "enum": ACTION_MENU},
                    "target": {"type": "string", "maxLength": int(caps["target"])},
                    "detail": {"type": "string", "maxLength": int(caps["detail"])},
                },
            },
            "line": {"type": "string", "maxLength": int(caps["line"])},
        },
    }


def make_decision_model(caps: dict[str, int]) -> type[BaseModel]:
    t_cap = int(caps["thought"])
    tgt_cap = int(caps["target"])
    det_cap = int(caps["detail"])
    line_cap = int(caps["line"])

    class ActionModel(BaseModel):
        model_config = ConfigDict(extra="forbid")
        type: str
        target: str = Field(max_length=tgt_cap)
        detail: str = Field(max_length=det_cap)

        @field_validator("type")
        @classmethod
        def valid_action(cls, value: str) -> str:
            if value not in ACTION_MENU_SET:
                raise ValueError(f"Action {value!r} not in action menu")
            return value

    class DecisionModel(BaseModel):
        model_config = ConfigDict(extra="forbid")
        thought: str = Field(min_length=1, max_length=t_cap)
        action: ActionModel
        line: str = Field(max_length=line_cap)

    return DecisionModel