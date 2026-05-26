import requests

from app.config import settings


def get_embedding_dim() -> int:
    return 1024


def get_embeddings(texts: list[str]) -> list[list[float]]:
    response = requests.post(
            settings.EMBEDDING_URL,
            json={"input": texts, "model": settings.EMBEDDING_MODEL},
        )

    data = response.json()
    sorted_items = sorted(data["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in sorted_items]


if __name__ == "__main__":
    print(get_embeddings(["hello world"]))
