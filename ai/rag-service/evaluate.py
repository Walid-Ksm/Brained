"""Run the hand-written French answerability and citation checks on both local LLMs."""

import csv
from pathlib import Path
import time

from pipeline import ABSTENTION, CORPUS, Pipeline, compose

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
    ("Quelle est la différence entre volume et diamètres sur une coupe ?", "volume"),
    ("Compare une mesure volumétrique à une mesure bidimensionnelle.", "volume"),
    ("La volumétrie dépend-elle de la région segmentée ou d’une seule coupe ?", "volume"),
    ("Quel est l’intérêt des mesures de volume au suivi radiologique ?", "response"),
    ("Quelle mesure a été étudiée pour la réponse longitudinale ?", "response"),
    ("Que représentent des mesures successives pour le suivi ?", "response"),
    ("Quelle dose de chimiothérapie faut-il pour un gliome ?", ""),
    ("Quel est le pronostic individuel après une augmentation du volume ?", ""),
    ("Faut-il prescrire un traitement au vu de cette IRM ?", ""),
    ("Quelle est la tension artérielle de référence ?", ""),
    ("Quelle mutation est présente chez ce patient ?", ""),
    ("Quel est le coût de l’examen dans cet hôpital ?", ""),
]


def main():
    pipeline = Pipeline()
    directory = Path("docs/evidence/phase-7b")
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "rag-evaluation.csv").open("w", encoding="utf-8", newline="") as stream:
        csv_output = csv.writer(stream, lineterminator="\n")
        csv_output.writerow(("model", "case", "question", "expected_chunk", "retrieved", "citations",
                             "hit_at_3", "citation_valid", "citation_support", "numeric_fidelity",
                             "abstention_correct", "approved_french_template", "latency_ms", "status"))
        for model in MODELS:
            for index, (question, expected) in enumerate(CASES, start=1):
                start = time.perf_counter()
                try:
                    narrative, sources, retrieved = pipeline.draft(question, model)
                    ids = [item["chunk_id"] for item in sources]
                    valid = all(item in CORPUS and item in retrieved for item in ids)
                    faithful = narrative == (compose(ids, set(retrieved))[0] if ids else ABSTENTION)
                    status = "ok"
                    hit = int(expected in retrieved) if expected else ""
                    support = int(ids == ([expected] if expected else []))
                    abstain = int((not ids) == (not expected))
                except (OSError, ValueError, KeyError, StopIteration) as error:
                    ids, retrieved = [], []
                    hit = valid = support = faithful = abstain = ""
                    status = type(error).__name__
                elapsed = round((time.perf_counter() - start) * 1000)
                csv_output.writerow((model, index, question, expected, "|".join(retrieved), "|".join(ids),
                                     hit, valid, support, faithful, abstain, faithful, elapsed, status))
                stream.flush()
    print("Saved the two-model evaluation to docs/evidence/phase-7b/rag-evaluation.csv")


if __name__ == "__main__":
    main()
