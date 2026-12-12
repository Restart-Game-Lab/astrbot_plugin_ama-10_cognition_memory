from types import SimpleNamespace

from ama_memory_test_plugin.core.event_handler import EventHandler
from ama_memory_test_plugin.core.base.constants import MEMORY_INJECTION_HEADER, MEMORY_INJECTION_FOOTER


def test_cleanup_preserves_user_prompt_and_unmarked_parts():
    text = MEMORY_INJECTION_HEADER + "memory" + MEMORY_INJECTION_FOOTER
    user_part = SimpleNamespace(text=text, _no_save=False)
    temp_part = SimpleNamespace(text=text, _no_save=True)
    req = SimpleNamespace(prompt=text, system_prompt=text,
                          contexts=[{"role": "user", "content": text}],
                          extra_user_content_parts=[user_part, temp_part])
    handler = EventHandler(None, None, None, None, None)
    assert handler._remove_injected_memories_from_context(req, "session") == 1
    assert req.prompt == text and req.system_prompt == text
    assert req.contexts == [{"role": "user", "content": text}]
    assert req.extra_user_content_parts == [user_part]
