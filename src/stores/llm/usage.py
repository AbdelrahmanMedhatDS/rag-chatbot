import re
from contextlib import contextmanager
from contextvars import ContextVar

from helpers.legal_text import article_references, normalize_digits

_calls = ContextVar("rag_model_calls", default=None)
COMPLEX = re.compile(r"\b(compare|except|unless|why|interpret|versus|amendment|not|إلا|لم|ليس|قارن|تعديل)\b", re.I)


def select_model(primary, small, query, documents, history):
    references = article_references(query)
    if small is None or history or len(references) != 1 or len(query) > 160 or COMPLEX.search(query) or not documents:
        return primary
    first = documents[0]
    article = (first.metadata or {}).get("article")
    cited = article_references(first.text)
    if article is not None:
        cited.add(normalize_digits(str(article)))
    return small if references == cited else primary


@contextmanager
def collect_usage():
    calls = []
    token = _calls.set(calls)
    try:
        yield calls
    finally:
        _calls.reset(token)


def record_usage(operation, model, input_tokens=None, output_tokens=None):
    calls = _calls.get()
    if calls is not None:
        calls.append({"operation": operation, "model": model, "input_tokens": input_tokens, "output_tokens": output_tokens})


def summarize_usage(calls, prices):
    estimates = [
        (call["input_tokens"] * prices[call["model"]][0] + (call["output_tokens"] or 0) * prices[call["model"]][1]) / 1_000_000
        for call in calls if call["model"] in prices and call["input_tokens"] is not None
        and (call["operation"] == "embedding" or call["output_tokens"] is not None)
    ]
    return {"calls": calls, "estimated_llm_cost_usd": sum(estimates) if len(estimates) == len(calls) else None}
