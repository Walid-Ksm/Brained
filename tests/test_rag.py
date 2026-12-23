import importlib.util
from pathlib import Path

import pytest


path = Path(__file__).resolve().parents[1] / "ai" / "rag-service" / "pipeline.py"
spec = importlib.util.spec_from_file_location("brained_rag_pipeline", path)
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


def test_each_sentence_is_from_the_retrieved_corpus_and_has_a_citation():
    narrative, sources = pipeline.compose(["response"], {"response"})
    assert narrative == pipeline.CORPUS["response"]["translation"].rstrip(".") + " [1]."
    assert sources[0]["passage"] != sources[0]["translation"]
    assert sources[0]["section"] == "4.4. Manual corrections"


@pytest.mark.parametrize("citations", [["dice"], ["invented"], ["response", "response"], "response", []])
def test_rejects_invalid_or_unsupported_citations(citations):
    with pytest.raises(ValueError):
        pipeline.compose(citations, {"response"})


def test_unanswered_question_abstains_without_using_a_model_or_index():
    result = pipeline.Pipeline().draft("Quelle dose de chimiothérapie faut-il pour un gliome ?")
    assert result == (pipeline.ABSTENTION, [], [])


def test_french_typographic_apostrophes_preserve_word_boundaries():
    assert pipeline.supported("Qu’est-ce qu’un oligodendrogliome ?", pipeline.CORPUS["oligodendroglioma"])


def test_rejects_omitted_limitation_and_changed_excerpt():
    _, sources = pipeline.compose(["response"], {"response"})
    source = sources[0]
    assert pipeline.citation_support(source["translation"], source)
    assert not pipeline.citation_support("La réponse au traitement est évaluée automatiquement.", source)
    assert not pipeline.citation_support(source["translation"].replace("La correction humaine et les mesures de protection", "Les méthodes automatisées"), source)
    assert not pipeline.citation_support(source["translation"], {**source, "passage": "Treatment response is validated."})


def test_longitudinal_abstention_with_one_exam():
    question = "Quelles sont les limites des mesures de volume pour le suivi de la réponse radiologique ?"
    assert pipeline.Pipeline().draft(question, exam_count=1) == (pipeline.ABSTENTION, [], [])
    assert pipeline.supported(question, pipeline.CORPUS["response"], exam_count=2)
