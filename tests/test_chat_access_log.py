from helpers.agent_fixtures import wrap_with_alignment_intercept
from helpers.voice_announce import silence_announce_voice

from tests.test_activity import _FakeClient


def test_chat_logs_accepted_preview(api_client, monkeypatch, caplog) -> None:
    silence_announce_voice(monkeypatch)
    monkeypatch.setattr(
        "app.assistant.orchestrator.get_llm_client",
        lambda: wrap_with_alignment_intercept(_FakeClient()),
    )

    with caplog.at_level("INFO", logger="app.api.chat"):
        response = api_client.post(
            "/api/chat",
            json={"message": "Hello", "mode": "agent"},
        )

    assert response.status_code == 200
    assert any("Chat accepted" in record.message for record in caplog.records)
    assert any("message_len=5" in record.message for record in caplog.records)
