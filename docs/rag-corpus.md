# RAG citation audit

The former chunk `response` in `ai/rag-service/corpus.json` was a hand-written French paraphrase, as were all six former chunks. It had no page, section or verbatim source attribution. It referred to Suter et al., Frontiers in Radiology (2023), DOI 10.3389/fradi.2023.1211859. The relevant original is section 4.4, "Manual corrections" (PDF p. 11), which states that manual correction and safeguards remain essential with the available methods. The previous wording omitted that limitation.

The corpus now contains short, contiguous original-language excerpts and separately labelled French translations. The retrieval index embeds the original plus its labelled translation. Each entry is tied to its publisher URL and section; translations are project-authored and manually checked against those excerpts. See the exact text in [corpus.json](../ai/rag-service/corpus.json).

| IDs | Original source and location | Reuse rights |
| --- | --- | --- |
| glioma, oligodendroglioma | [NCI glioma definition](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/glioma), [NCI oligodendroglioma definition](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/oligodendroglioma), definition entries | Public-domain text, [NCI reuse policy](https://www.cancer.gov/policies/copyright-reuse) |
| regions, dice | [Antonelli et al., The Medical Segmentation Decathlon](https://doi.org/10.1038/s41467-022-30695-9), Results (Individual performances and rankings) and Discussion (Challenge assessment) | CC BY 4.0 |
| volume, response | [Suter et al., Frontiers in Radiology 2023](https://www.frontiersin.org/journals/radiology/articles/10.3389/fradi.2023.1211859/full), sections 2.2.3 and 4.4 | CC BY (publisher copyright statement) |

The model selects a retrieved identifier from an allowlist; it does not write unconstrained prose. The renderer checks the original excerpt, section, reference and reviewed translation against that identifier and rejects every changed translation, including additional claims or omission of the stated limitation. Exact matching is deliberately conservative; it is not general semantic entailment. The evaluation checks expected source, exact support and abstention separately. The analysis service obtains the exam count from Imaging using the doctor's authorized request; retrieval excludes longitudinal-response chunks for fewer than two exams. Historical published summaries are preserved and explicitly flagged; unpublished legacy summary drafts are excluded from publication.

The cosine cutoff was adjusted from 0.45 to 0.40 using the existing development cases after inspecting the missed scores. This is development-set tuning, not an independent test. The lexical scope and exam-count gates still apply before vector retrieval.

Evidence: [29-case evaluation, two models](evidence/phase-7b/rag-extract-evaluation.csv), [live one-exam abstention and two-exam publication](evidence/phase-7b/rag-live-gating.json), [unit tests](../tests/test_rag.py).

Final development results: both models cited the expected source for 15/16 answerable questions and correctly abstained for 13/13 no-answer questions. One regions retrieval missed the cutoff. The live gateway hid the legacy summary on a single-exam case and published a numbered, excerpt-backed report on a separate two-exam test account.
