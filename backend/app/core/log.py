import json
import logging
from contextvars import ContextVar

logger = logging.getLogger("day100")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False
trace = ContextVar("trace", default="")
identity = ContextVar("identity", default=0)


def log(event: str, status: str, duration_ms: int = 0, error_code: str = "", **fields) -> None:
    record = dict(
        request_id=trace.get(),
        user_id=identity.get(),
        workflow_id="",
        agent_run_id=None,
        node_name="",
        event=event,
        duration_ms=duration_ms,
        status=status,
        error_code=error_code,
    )
    logger.info(json.dumps(record | fields, ensure_ascii=False))
