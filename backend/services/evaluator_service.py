from core.config import get_settings
from sentence_transformers import CrossEncoder
from typing import List, Dict
import torch
import numpy as np
from nltk.tokenize import sent_tokenize
from core.config import get_settings

settings = get_settings()

class EvaluatorService:
    def __init__(self):
        self.model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", 
                                  device="cuda" if torch.cuda.is_available() else "cpu")

        self.upper_threshold = settings.upper_threshold
        self.lower_threshold = settings.lower_threshold
        self.strip_threshold = settings.strip_threshold

    def score_docs(self, query: str, docs: List[str]) -> List[float]:
        """Returns relevance scores for each doc, higher means more relevant."""
        if not docs:
            return []
        pairs = [[query, doc] for doc in docs]
        return self.model.predict(pairs).tolist()

    def evaluate(self, query: str, docs: List[str], metas: List[Dict] = None):
        if not docs:
            return "incorrect", [], [], float("-inf")

        pairs = [[query, doc] for doc in docs]

        raw_scores = self.model.predict(pairs)

        # Convert logits -> probabilities (0-1)
        scores = torch.sigmoid(torch.tensor(raw_scores)).numpy()

        doc_labels = []
        for score in scores:
            if score > self.upper_threshold:
                doc_labels.append("correct")
            elif score > self.lower_threshold:
                doc_labels.append("ambiguous")
            else:
                doc_labels.append("incorrect")

        best_score = float(max(scores))

        if "correct" in doc_labels:
            decision = "correct"
        elif all(label == "incorrect" for label in doc_labels):
            decision = "incorrect"
        else:
            decision = "ambiguous"

        if metas is None:
            metas = [{} for _ in docs]

        filtered_docs = []
        filtered_metas = []

        for doc, meta, label in zip(docs, metas, doc_labels):
            if label != "incorrect":
                filtered_docs.append(doc)
                filtered_metas.append(meta)

        return decision
    
    def knowledge_refinement(self, query: str, docs: List[str]) -> str:
        """
        Strip irrelevant sentences from docs — CRAG paper Section 3.2.
        Decompose → score each strip → recompose only relevant strips.
        """
        all_strips = []
        for doc in docs:
            strips = sent_tokenize(doc)
            all_strips.extend(strips)

        if not all_strips:
            return ""

        pairs  = [[query, strip] for strip in all_strips]
        scores = self.model.predict(pairs)

        relevant = [
            strip for strip, score in zip(all_strips, scores)
            # if score > self.strip_threshold
        ]

        if not relevant:
            top_idx = np.argsort(scores)[-3:][::-1]
            relevant = [all_strips[i] for i in top_idx]

        return " ".join(relevant)