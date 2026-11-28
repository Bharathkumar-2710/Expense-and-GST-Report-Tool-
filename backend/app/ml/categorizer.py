"""ML Expense Auto-Categorizer using TF-IDF + LogisticRegression with online business retraining."""

from pathlib import Path
import re
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline

from ..config import get_settings
from .training_data import SEED_TRAINING_SAMPLES


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class ExpenseCategorizer:
    def __init__(self):
        self.settings = get_settings()
        self.global_path = self.settings.ML_ARTIFACT_DIR / "categorizer_global.joblib"
        self._cache: dict[str, dict] = {}

    def _biz_path(self, business_id: int) -> Path:
        return self.settings.ML_ARTIFACT_DIR / f"categorizer_biz_{business_id}.joblib"

    def _build_pipeline(self) -> Pipeline:
        return Pipeline(
            [
                (
                    "tfidf",
                    TfidfVectorizer(
                        ngram_range=(1, 2),
                        min_df=1,
                        max_features=4000,
                        sublinear_tf=True,
                        stop_words="english",
                    ),
                ),
                (
                    "clf",
                    LogisticRegression(
                        C=4.0,
                        max_iter=1000,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]
        )

    def train(self, extra_samples: list[tuple[str, str]] | None = None, business_id: int | None = None) -> dict:
        samples = list(SEED_TRAINING_SAMPLES)
        if extra_samples:
            # Give business-labeled examples slightly stronger weight by repeating once if valid
            for txt, cat in extra_samples:
                if txt and cat:
                    samples.append((txt, cat))
                    samples.append((txt, cat))

        texts = [_normalize_text(t) for t, _ in samples]
        labels = [c for _, c in samples]

        pipeline = self._build_pipeline()

        # Stratified 5-fold cross validation to compute honest offline accuracy metrics
        cv_accuracy = 0.0
        cv_f1 = 0.0
        unique_counts = min(labels.count(c) for c in set(labels))
        n_splits = min(5, unique_counts)
        if n_splits >= 2:
            cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
            acc_scores = cross_val_score(pipeline, texts, labels, cv=cv, scoring="accuracy")
            f1_scores = cross_val_score(pipeline, texts, labels, cv=cv, scoring="f1_macro")
            cv_accuracy = round(float(np.mean(acc_scores)), 4)
            cv_f1 = round(float(np.mean(f1_scores)), 4)

        pipeline.fit(texts, labels)

        artifact = {
            "pipeline": pipeline,
            "metrics": {
                "cv_accuracy": cv_accuracy,
                "cv_f1_macro": cv_f1,
                "training_samples": len(samples),
                "categories": sorted(list(set(labels))),
                "business_personalized": business_id is not None and bool(extra_samples),
            },
        }
        target_path = self._biz_path(business_id) if business_id else self.global_path
        joblib.dump(artifact, target_path)
        self._cache[str(target_path)] = artifact
        return artifact["metrics"]

    def _load_artifact(self, business_id: int | None = None) -> tuple[dict, str]:
        if business_id is not None:
            bp = self._biz_path(business_id)
            if bp.exists():
                key = str(bp)
                if key not in self._cache:
                    self._cache[key] = joblib.load(bp)
                return self._cache[key], f"personalized-biz-{business_id}"
        if not self.global_path.exists():
            self.train()
        gkey = str(self.global_path)
        if gkey not in self._cache:
            self._cache[gkey] = joblib.load(self.global_path)
        return self._cache[gkey], "global-sme-model"

    def predict(
        self,
        description: str,
        supplier_name: str = "",
        gst_rate: float | None = None,
        business_id: int | None = None,
    ) -> dict:
        artifact, source = self._load_artifact(business_id)
        pipeline: Pipeline = artifact["pipeline"]

        combined = f"{supplier_name} {description}".strip()
        if gst_rate is not None:
            combined = f"{combined} gst{int(gst_rate)}"
        norm_text = _normalize_text(combined)
        if not norm_text:
            norm_text = "general expense"

        probs = pipeline.predict_proba([norm_text])[0]
        classes = list(pipeline.classes_)
        ranked_idx = np.argsort(probs)[::-1]

        top_predictions = [
            {"category": str(classes[idx]), "confidence": round(float(probs[idx]), 4)}
            for idx in ranked_idx[:3]
        ]

        best_idx = int(ranked_idx[0])
        best_category = str(classes[best_idx])
        best_conf = round(float(probs[best_idx]), 4)

        # Extract explainable trigger keywords from TF-IDF * LogisticRegression weights
        tfidf = pipeline.named_steps["tfidf"]
        clf = pipeline.named_steps["clf"]
        vec = tfidf.transform([norm_text])
        feature_names = tfidf.get_feature_names_out()
        class_coefs = clf.coef_[best_idx]

        nonzero_cols = vec.nonzero()[1]
        contributions = []
        for col in nonzero_cols:
            score = float(vec[0, col] * class_coefs[col])
            if score > 0:
                contributions.append((str(feature_names[col]), score))
        contributions.sort(key=lambda x: x[1], reverse=True)
        trigger_keywords = [kw for kw, _ in contributions[:4]]

        return {
            "predicted_category": best_category,
            "confidence": best_conf,
            "top_predictions": top_predictions,
            "trigger_keywords": trigger_keywords,
            "model_source": source,
        }

    def get_metrics(self, business_id: int | None = None) -> dict:
        artifact, source = self._load_artifact(business_id)
        return {**artifact["metrics"], "model_source": source}


categorizer_service = ExpenseCategorizer()
