"""Small AstrBot API stubs for tests; PostgreSQL is exercised separately."""
import logging
import sys
import types
from enum import Enum
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
plugin = types.ModuleType("ama_memory_test_plugin")
plugin.__path__ = [str(ROOT)]
sys.modules[plugin.__name__] = plugin


def package(name):
    mod = types.ModuleType(name)
    mod.__path__ = []
    sys.modules[name] = mod
    return mod


astrbot = package("astrbot")
api = package("astrbot.api")
api.logger = logging.getLogger("astrbot-test")
api.sp = types.SimpleNamespace()
event = package("astrbot.api.event")
event.AstrMessageEvent = type("AstrMessageEvent", (), {})
event.MessageEventResult = type("MessageEventResult", (), {})
platform = package("astrbot.api.platform")
platform.MessageType = Enum("MessageType", ["FRIEND_MESSAGE", "GROUP_MESSAGE"])
provider = package("astrbot.api.provider")
provider.LLMResponse = type("LLMResponse", (), {})
provider.ProviderRequest = type("ProviderRequest", (), {})
star = package("astrbot.api.star")
star.Context = type("Context", (), {})
star.Star = type("Star", (), {})
star.StarTools = type("StarTools", (), {})
star.register = lambda *args, **kwargs: lambda obj: obj

package("astrbot.core")
package("astrbot.core.db")
package("astrbot.core.db.vec_db")
base = package("astrbot.core.db.vec_db.base")
base.BaseVecDB = type("BaseVecDB", (), {})
class Result:
    def __init__(self, similarity=0, data=None):
        self.similarity = similarity
        self.data = data
base.Result = Result
package("astrbot.core.provider")
core_provider = package("astrbot.core.provider.provider")
core_provider.Provider = type("Provider", (), {})
core_provider.EmbeddingProvider = type("EmbeddingProvider", (), {})
