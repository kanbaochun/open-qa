from openai import OpenAI

LLM_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
LLM_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
LLM_MODEL: str = "text-embedding-v4"

input_text = """# 输入文本"""

client = OpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL
)

resp = client.embeddings.create(
    model=LLM_MODEL,
    input=input_text
)

print(resp.model_dump_json())
