from markitdown import MarkItDown
from openai import OpenAI

class ThinkingOffCompletions:
    def __init__(self, completions):
        self._completions = completions

    def create(self, *args, **kwargs):
        extra_body = kwargs.pop("extra_body", {}) or {}
        extra_body["chat_template_kwargs"] = {
            **extra_body.get("chat_template_kwargs", {}),
            "enable_thinking": False,
        }
        kwargs["extra_body"] = extra_body
        return self._completions.create(*args, **kwargs)


class ThinkingOffChat:
    def __init__(self, chat):
        self.completions = ThinkingOffCompletions(chat.completions)


class ThinkingOffClient:
    def __init__(self, client):
        self._client = client
        self.chat = ThinkingOffChat(client.chat)

    def __getattr__(self, name):
        return getattr(self._client, name)


base_url = "http://llm.a800.prod-ai.cai-inc.com/v1"
model_name = "Qwen3.6-27B"

raw_client = OpenAI(
    base_url=base_url,
    api_key="xxxxx",
)

client = ThinkingOffClient(raw_client)

md = MarkItDown(
    enable_plugins=True,
    llm_client=client,
    llm_model=model_name,
)

result = md.convert("/Users/zcy/Desktop/open-qa/backend/app/tests/data/政采云需求交付规范V1.0.pdf")

print(result.text_content)