import logging

import httpx

from helpers.legal_text import article_references, normalize_digits

logger = logging.getLogger(__name__)


class Reranker:
    def __init__(self, mode, model, key, client):
        self.mode = mode
        self.model = model
        self.key = key
        self.client = client

    async def rank(self, query, documents):
        if self.mode == "legal_reference":
            references = article_references(query)
            if not references:
                return documents

            def matching(document):
                article = (document.metadata or {}).get("article")
                candidates = article_references(document.text)
                if article is not None:
                    candidates.add(normalize_digits(str(article)))
                return bool(references & candidates)

            return sorted(documents, key=matching, reverse=True)

        if self.mode != "cohere" or not documents:
            return documents

        try:
            response = await self.client.post(
                "https://api.cohere.com/v2/rerank",
                headers={"Authorization": f"Bearer {self.key}"},
                json={"model": self.model, "query": query, "documents": [doc.text for doc in documents]},
            )
            response.raise_for_status()
            order = [entry["index"] for entry in response.json()["results"]]
            if sorted(order) != list(range(len(documents))):
                raise ValueError("Invalid candidate order")
            return [documents[index] for index in order]
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            logger.warning("Cohere reranking failed; retaining retrieval order")
            return documents
