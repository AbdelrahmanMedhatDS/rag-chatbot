import logging
from urllib.parse import urlparse

import httpx

from schemas import RetrievedDocumentSchema

logger = logging.getLogger(__name__)


class BraveSearch:
    def __init__(self, client, api_key, domains):
        self.client = client
        self.api_key = api_key
        self.domains = tuple(domain.lower().strip(".") for domain in domains)

    async def search(self, query):
        params = {"q": query[:400], "count": 5}
        try:
            response = await self.client.get(
                "https://api.search.brave.com/res/v1/web/search", params=params,
                headers={"X-Subscription-Token": self.api_key},
            )
            response.raise_for_status()
            results = response.json().get("web", {}).get("results", [])
        except (httpx.HTTPError, ValueError):
            logger.warning("Brave search request failed")
            return []
        matches = []
        for result in results:
            url = result.get("url", "")
            parsed = urlparse(url)
            host = parsed.hostname or ""
            if parsed.scheme != "https" or not any(host == domain or host.endswith("." + domain) for domain in self.domains):
                continue
            snippet = result.get("description")
            if snippet:
                matches.append(RetrievedDocumentSchema(
                    id=url, collection="web", score=0, text=snippet[:1500],
                    metadata={"url": url, "title": result.get("title", "")[:200]},
                ))
        return matches
