"""Tool functions for the DeepAgent — synchronous functions for LangChain compatibility."""

from app.config import settings
from langchain_openai import ChatOpenAI
from app.schemas.agent_prompt import AGENT_REWRITE_PROMPT

model = ChatOpenAI(
    model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
    api_key=settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY,
    base_url=settings.LLM_TEXT_BASE_URL or settings.LLM_BASE_URL,
    temperature=0,
    timeout=settings.LLM_TIMEOUT_SECONDS,
    max_retries=settings.LLM_MAX_RETRIES,
    extra_body={
        "top_k": 20,
        "chat_template_kwargs": {"enable_thinking": False},
    },
)

def get_rewrite_prompt(chat_history, cur_question):
    """Get the agent rewrite prompt."""
    content = AGENT_REWRITE_PROMPT.format(chat_history=chat_history, question=cur_question)
    resp = model.invoke(content)
    return resp.content


if __name__ == "__main__":
    chat_history = [
        {
            "role": "user",
            "content": "风扇怎么上架"
        },
        {
            "role": "assistant",
            "content": "请参考官方商品发布流程",
        }
    ]
    cur_question = "那spu怎么申请呢"
    print()
    print(get_rewrite_prompt(chat_history=chat_history, cur_question=cur_question))

