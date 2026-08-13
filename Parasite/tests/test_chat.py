from parasite.v02.chat import Chat


def test_chat_auto_initializes_and_controlled_fallback_stays_model_free(tmp_path):
    chat = Chat(tmp_path, "main")
    assert chat.runtime.verify()["verified"]
    result = chat._controlled("Who are you?")
    assert result["disposition"] == "identity"
    assert chat.runtime.bridge is None
