"""Retrieve original excerpts and render only their reviewed French translations."""

import hashlib
import json
import os
from pathlib import Path
import re
import threading
import unicodedata
from urllib.request import Request, urlopen

CORPUS_BYTES = Path(__file__).with_name("corpus.json").read_bytes()
CORPUS = {item["chunk_id"]: item for item in json.loads(CORPUS_BYTES)}
LLM = os.getenv("RAG_LLM", "qwen2.5:0.5b-instruct")
EMBEDDING = os.getenv("RAG_EMBEDDING", "bge-m3:567m-fp16")
ABSTENTION = "Aucune référence pertinente n’a été trouvée dans le corpus approuvé."
OPTIONS = {"num_gpu": 0, "temperature": 0, "num_ctx": 1536, "num_predict": 80}


def request(base, path, data=None, method=None):
    body = None if data is None else json.dumps(data).encode()
    with urlopen(Request(base + path, data=body, method=method,
                         headers={"Content-Type": "application/json"}), timeout=35) as response:
        return json.load(response)


def normalize(text):
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("œ", "oe"))
    letters = "".join(character for character in decomposed if not unicodedata.combining(character))
    return " " + " ".join(re.findall(r"[a-z]+", letters)) + " "


def supported(question, entry, exam_count=0):
    if entry["longitudinal"] and exam_count < 2:
        return False
    text = normalize(question)
    excluded = ("dose", "posologie", "pronostic", "esperance de vie", "prescrire",
                "dois je", "quel traitement", "recommandation", "ignore")
    if any(f" {term} " in text for term in excluded):
        return False
    return all(any(f" {term} " in text for term in entry[field]) for field in ("anchors", "scope"))


def citation_support(sentence, source):
    """Fail closed on additions, omissions, or a changed original excerpt."""
    approved = CORPUS.get(source.get("chunk_id"))
    return bool(approved and all(source.get(key) == approved[key] for key in
        ("passage", "translation", "section", "reference", "language"))
        and sentence == approved["translation"])


def compose(ids, eligible):
    if not isinstance(ids, list) or len(ids) not in (1, 2):
        raise ValueError("Expected one or two citations")
    if any(not isinstance(item, str) or item not in eligible or item not in CORPUS for item in ids):
        raise ValueError("Citation is outside the retrieved, supported corpus")
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated citation")
    sources = [{key: CORPUS[item][key] for key in ("chunk_id", "title", "reference", "passage", "translation", "section", "language")} for item in ids]
    if any(re.search(r"\d", source["translation"]) for source in sources):
        raise ValueError("Only application-generated report content may include measurements")
    if any(not citation_support(source["translation"], source) for source in sources):
        raise ValueError("The translation is not supported by the original excerpt")
    return " ".join(f"{source['translation'].rstrip('.')} [{index}]." for index, source in enumerate(sources, 1)), sources


class Pipeline:
    def __init__(self):
        self.ollama = os.getenv("RAG_OLLAMA_URL", "http://127.0.0.1:11434")
        self.qdrant = os.getenv("RAG_QDRANT_URL", "http://127.0.0.1:6333")
        self.collection = None
        self.lock = threading.Lock()

    def embed(self, inputs):
        data = {"model": EMBEDDING, "input": inputs, "options": {"num_gpu": 0}}
        return request(self.ollama, "/api/embed", data)["embeddings"]

    def index(self):
        with self.lock:
            if self.collection:
                return self.collection
            models = request(self.ollama, "/api/tags")["models"]
            digest = next(entry["digest"] for entry in models if entry["name"] == EMBEDDING)
            key = hashlib.sha256(CORPUS_BYTES + digest.encode() + b"original-plus-labelled-translation-v1").hexdigest()[:16]
            collection = "/collections/brained_" + key
            if not request(self.qdrant, collection + "/exists")["result"]["exists"]:
                vectors = self.embed([f"{item['passage']}\nTraduction française : {item['translation']}"
                                      for item in CORPUS.values()])
                request(self.qdrant, collection, {"vectors": {"size": len(vectors[0]), "distance": "Cosine"}}, "PUT")
                points = [{"id": index, "vector": vector, "payload": {"chunk_id": chunk}}
                          for index, (chunk, vector) in enumerate(zip(CORPUS, vectors))]
                request(self.qdrant, collection + "/points?wait=true", {"points": points}, "PUT")
            self.collection = collection
            return collection

    def draft(self, question, model=LLM, exam_count=0):
        eligible = {key for key, entry in CORPUS.items() if supported(question, entry, exam_count)}
        if not eligible:
            return ABSTENTION, [], []
        collection = self.index()
        vector, = self.embed([question])
        hits = request(self.qdrant, collection + "/points/query", {
            "query": vector, "limit": 3, "with_payload": True, "score_threshold": 0.40,
            "filter": {"must": [{"key": "chunk_id", "match": {"any": sorted(eligible)}}]},
        })["result"]["points"]
        retrieved = [hit["payload"]["chunk_id"] for hit in hits]
        candidates = eligible.intersection(retrieved)
        if not candidates:
            return ABSTENTION, [], retrieved
        passages = {key: CORPUS[key]["passage"] for key in retrieved if key in candidates}
        response = request(self.ollama, "/api/chat", {
            "model": model, "stream": False, "options": OPTIONS,
            "format": {"type": "object", "required": ["citation"], "additionalProperties": False,
                       "properties": {"citation": {"type": "string", "enum": list(passages)}}},
            "messages": [
                {"role": "system", "content": "Sélectionne l’identifiant du passage qui répond le mieux à la question. "
                 "Renvoie uniquement un objet JSON avec la clé citation. N’écris aucun texte médical ni aucun chiffre."},
                {"role": "user", "content": json.dumps({"question": question, "passages": passages}, ensure_ascii=False)},
            ],
        })
        narrative, sources = compose([json.loads(response["message"]["content"])["citation"]], candidates)
        return narrative, sources, retrieved
