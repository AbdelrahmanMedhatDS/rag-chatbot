import hashlib
import json
import math
import re
from collections import OrderedDict
from time import monotonic

from helpers.legal_text import normalize_digits

QUALIFIERS = re.compile(r"\d+(?:[.,]\d+)?|\b(?:not|no|never|before|after|without|unless|except|لم|لا|ليس|قبل|بعد|بدون|إلا)\b", re.I)


class SemanticCache:
    def __init__(self, capacity=256, ttl=600, similarity=0.98):
        self.capacity = capacity
        self.ttl = ttl
        self.similarity = similarity
        self.entries = OrderedDict()

    @staticmethod
    def scope(project, model, query, evidence, policy):
        digest = hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return project, model, policy, tuple(QUALIFIERS.findall(normalize_digits(query.casefold()))), digest

    @staticmethod
    def unit(vector):
        length = math.hypot(*vector)
        return tuple(x / length for x in vector) if length and math.isfinite(length) else ()

    def get(self, scope, vector):
        normalized = self.unit(vector)
        if not normalized:
            return None
        now = monotonic()
        best = None
        score = self.similarity
        for key, (expires, _) in self.entries.items():
            group, candidate = key
            if expires <= now or group != scope or len(candidate) != len(normalized):
                continue
            similarity = math.fsum(a * b for a, b in zip(normalized, candidate))
            if similarity >= score:
                best, score = key, similarity
        if best is not None:
            self.entries.move_to_end(best)
            return self.entries[best][1]
        return None

    def put(self, scope, vector, answer):
        normalized = self.unit(vector)
        if not normalized:
            return
        key = scope, normalized
        self.entries[key] = monotonic() + self.ttl, answer
        self.entries.move_to_end(key)
        if len(self.entries) > self.capacity:
            self.entries.popitem(last=False)
