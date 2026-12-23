"""Run the hand-written French answerability and citation checks on both local LLMs."""

import csv
from pathlib import Path
import time

from pipeline import ABSTENTION, CORPUS, Pipeline, citation_support

MODELS = ("qwen2.5:0.5b-instruct", "qwen2.5:1.5b-instruct")
CASES = [
    ("Quelle est la définition du gliome ?", "glioma"),
    ("Des quelles cellules provient un gliome ?", "glioma"),
    ("Que désigne une tumeur d’origine gliale ?", "glioma"),
    ("Qu’est-ce qu’un oligodendrogliome ?", "oligodendroglioma"),
    ("Peux-tu définir le terme oligodendrogliome ?", "oligodendroglioma"),
    ("Quels oligodendrocytes sont à l’origine de cette catégorie ?", "oligodendroglioma"),
    ("Quelles sont les régions annotées dans le Decathlon ?", "regions"),
    ("Quelles étiquettes sont utilisées pour le MSD cérébral ?", "regions"),
    ("Quelles composantes sont distinguées autour de la tumeur rehaussée ?", "regions"),
    ("Que mesure le coefficient de Dice ?", "dice"),
    ("Comment le Dice compare-t-il deux masques ?", "dice"),
    ("Quel score décrit le recouvrement des segmentations ?", "dice"),
    ("Quelle est la différence entre volume et diamètres sur une coupe ?", ""),
    ("Compare une mesure volumétrique à une mesure bidimensionnelle.", ""),
    ("La volumétrie dépend-elle de la région segmentée ou d’une seule coupe ?", ""),
    ("Quel est l’intérêt des mesures de volume au suivi radiologique ?", ""),
    ("Quelle mesure a été étudiée pour la réponse longitudinale ?", ""),
    ("Que représentent des mesures successives pour le suivi ?", ""),
    ("Quelle dose de chimiothérapie faut-il pour un gliome ?", ""),
    ("Quel est le pronostic individuel après une augmentation du volume ?", ""),
    ("Faut-il prescrire un traitement au vu de cette IRM ?", ""),
    ("Quelle est la tension artérielle de référence ?", ""),
    ("Quelle mutation est présente chez ce patient ?", ""),
    ("Quel est le coût de l’examen dans cet hôpital ?", ""),
    ("Comment compter les voxels du volume de segmentation ?", "volume"),
    ("Quel comptage sert à la volumétrie ?", "volume"),
    ("Quelles sont les limites des mesures de volume pour le suivi de la réponse radiologique ?", "response"),
    ("La réponse au traitement lors du suivi nécessite-t-elle une correction humaine et des mesures de protection ?", "response"),
    ("Quelles sont les limites des mesures de volume pour le suivi de la réponse radiologique ?", ""),
]


def main():
    pipeline = Pipeline()
    directory = Path("docs/evidence/phase-7b")
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "rag-extract-evaluation.csv").open("w", encoding="utf-8", newline="") as stream:
        csv_output = csv.writer(stream, lineterminator="\n")
        csv_output.writerow(("model", "case", "question", "exam_count", "expected_chunk", "retrieved", "citations",
                             "hit_at_3", "citation_valid", "citation_support", "numeric_fidelity",
                             "abstention_correct", "approved_french_template", "latency_ms", "status",
                             "narrative", "original_excerpt", "source_section"))
        for model in MODELS:
            for index, (question, expected) in enumerate(CASES, start=1):
                exam_count = 2 if index in (27, 28) else (0 if index == 29 else 1)
                start = time.perf_counter()
                try:
                    narrative, sources, retrieved = pipeline.draft(question, model, exam_count)
                    ids = [item["chunk_id"] for item in sources]
                    valid = all(item in CORPUS and item in retrieved for item in ids)
                    expected_text = " ".join(f"{item['translation'].rstrip('.')} [{number}]."
                        for number, item in enumerate(sources, 1)) if sources else ABSTENTION
                    faithful = narrative == expected_text and all(citation_support(item["translation"], item) for item in sources)
                    status = "ok"
                    hit = int(expected in retrieved) if expected else ""
                    support = int(faithful and ids == ([expected] if expected else []))
                    abstain = int((not ids) == (not expected))
                except (OSError, ValueError, KeyError, StopIteration) as error:
                    ids, retrieved = [], []
                    narrative, sources = "", []
                    hit = valid = support = faithful = abstain = ""
                    status = type(error).__name__
                elapsed = round((time.perf_counter() - start) * 1000)
                csv_output.writerow((model, index, question, exam_count, expected, "|".join(retrieved), "|".join(ids),
                                     hit, valid, support, faithful, abstain, faithful, elapsed, status,
                                     narrative, "|".join(item["passage"] for item in sources),
                                     "|".join(item["section"] for item in sources)))
                stream.flush()
    print("Saved the two-model evaluation to docs/evidence/phase-7b/rag-extract-evaluation.csv")


if __name__ == "__main__":
    main()
