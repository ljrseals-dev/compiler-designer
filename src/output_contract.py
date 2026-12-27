"""
Strict output contract for every NextDC-Agent response.
"""

from typing import List, Dict, Any, Literal, Optional
from dataclasses import dataclass, asdict, field
import json


Confidence = Literal["low", "medium", "high"]


@dataclass
class Action:
    pass_: str          # "pass" is a reserved keyword
    target: str
    expected_gain: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "pass": self.pass_,
            "target": self.target,
            "expected_gain": self.expected_gain,
        }


@dataclass
class QoR:
    area_um2: float
    wns_ns: float
    fmax_mhz: float
    leak_uW: float
    dyn_uW: float


@dataclass
class AgentResponse:
    diagnosis: str
    actions: List[Action] = field(default_factory=list)
    qor: Optional[QoR] = None
    confidence: Confidence = "low"
    artifacts: List[str] = field(default_factory=list)
    caveats: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "diagnosis": self.diagnosis,
            "actions": [a.to_dict() for a in self.actions],
            "confidence": self.confidence,
            "artifacts": self.artifacts,
            "caveats": self.caveats,
        }
        if self.qor is not None:
            d["qor"] = asdict(self.qor)
        return d

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


def make_response(
    diagnosis: str,
    actions: Optional[List[Dict[str, str]]] = None,
    qor: Optional[Dict[str, float]] = None,
    confidence: Confidence = "low",
    artifacts: Optional[List[str]] = None,
    caveats: Optional[List[str]] = None,
) -> AgentResponse:
    """Convenience factory that accepts plain dicts."""
    act_list = []
    if actions:
        for a in actions:
            act_list.append(Action(
                pass_=a.get("pass", ""),
                target=a.get("target", ""),
                expected_gain=a.get("expected_gain", ""),
            ))
    qor_obj = QoR(**qor) if qor else None
    return AgentResponse(
        diagnosis=diagnosis,
        actions=act_list,
        qor=qor_obj,
        confidence=confidence,
        artifacts=artifacts or [],
        caveats=caveats or [],
    )
