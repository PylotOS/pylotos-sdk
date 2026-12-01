"""IDE type stubs for the PylotOS runtime capability policy gate (`pylotos.policy`)."""

ALLOW: str
ASK: str
DENY: str
HARD_DENIED_KEYS: tuple[str, ...]
ALLOW_ACTIONS: tuple[str, ...]
ASK_ACTIONS: tuple[str, ...]

class PolicyEngine:
    session_allow_all: bool
    def __init__(self) -> None: ...
    def reset_session(self) -> None: ...
    def is_hard_denied(self, action: str, target: str | None = None, source: str = "lan") -> bool: ...
    def evaluate(self, action: str, target: str | None = None, source: str = "lan") -> tuple[str, str]: ...

policy: PolicyEngine

def evaluate(action: str, target: str | None = None, source: str = "lan") -> tuple[str, str]: ...
