import os
import pytest
from app.llm.gateway import request
from app.core.config import settings
from app.schemas import Verdict


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE") != "yes", reason="需明确启用真实模型")
def test_live():
    result, _, _ = request(
        "Evaluation",
        {"goal": "练习 Python", "tasks": []},
        Verdict.model_json_schema(),
        settings.llm_model,
    )
    assert Verdict.model_validate_json(result).reason
