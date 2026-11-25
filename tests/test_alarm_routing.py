"""Test alarm code routing: image + explicit alarm code must not trigger clarification."""
from __future__ import annotations

import os
import tempfile
from unittest.mock import MagicMock


def test_image_with_alarm_code_no_clarification() -> None:
    """Image + AL-xx code in question -> no clarification, proceed to answer."""
    try:
        from PIL import Image as PILImage
    except ImportError:
        import pytest
        pytest.skip("Pillow not available")

    from app.agent.nodes import AgentNodes
    from app.agent.state import AgentState

    # Create a tiny test image
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        img_path = f.name
    try:
        PILImage.new("RGB", (10, 10), color=(255, 0, 0)).save(img_path)

        mock_llm = MagicMock()
        mock_llm.supports_vision = True
        mock_llm.generate.side_effect = Exception("connection timeout")
        mock_llm.model_name = "test-vlm"

        mock_searcher = MagicMock()
        mock_searcher.visual_embedder = None

        mock_history = MagicMock()
        mock_history.search_history.return_value = []

        nodes = AgentNodes(llm=mock_llm, searcher=mock_searcher, history_tool=mock_history)
        state = AgentState(
            question="Voici le panneau, le code affiche est AL-01, que signifie-t-il ?",
            image_path=img_path,
            user_groups=["techniciens_stockage"],
        )
        result = nodes.analyze_request(state)

        assert result.clarification_question is None, (
            f"Should not clarify when alarm code is present, got: {result.clarification_question}"
        )
        assert "alarm_code_in_question_no_clarification" in result.decisions, (
            f"Expected alarm_code decision, got: {result.decisions}"
        )
        # VLM timed out -> vlm_timed_out flag set
        assert result.vlm_timed_out is True, "VLM timeout should set vlm_timed_out=True"
    finally:
        os.unlink(img_path)


def test_image_without_alarm_code_triggers_clarification() -> None:
    """Image without alarm code in question -> clarification requested."""
    try:
        from PIL import Image as PILImage
    except ImportError:
        import pytest
        pytest.skip("Pillow not available")

    from app.agent.nodes import AgentNodes
    from app.agent.state import AgentState

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        img_path = f.name
    try:
        PILImage.new("RGB", (10, 10), color=(0, 255, 0)).save(img_path)

        mock_llm = MagicMock()
        mock_llm.supports_vision = True
        mock_llm.generate.side_effect = Exception("timeout")
        mock_llm.model_name = "test-vlm"

        mock_searcher = MagicMock()
        mock_searcher.visual_embedder = None

        mock_history = MagicMock()
        mock_history.search_history.return_value = []

        nodes = AgentNodes(llm=mock_llm, searcher=mock_searcher, history_tool=mock_history)
        state = AgentState(
            question="Qu'est-ce que ce voyant signifie ?",
            image_path=img_path,
            user_groups=["techniciens_stockage"],
        )
        result = nodes.analyze_request(state)

        assert result.clarification_question is not None, "Should request clarification without alarm code"
        assert "needs_clarification_photo_not_definitive" in result.decisions
    finally:
        os.unlink(img_path)
