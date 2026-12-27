"""Shared confidence rule for validation and the FSM."""

import numpy as np
from scipy.sparse import issparse
from sklearn.svm import LinearSVC


class M3LinearSVC(LinearSVC):
    """An unopposed negative one-vs-rest score cannot authorize an action."""

    @staticmethod
    def confidence(top, runner_up):
        return np.maximum(0.0, top - np.maximum(0.0, runner_up))


def classify(classifier, features):
    """Return the top label and its confidence in model-specific units."""
    if hasattr(classifier, "decision_function"):
        scores = classifier.decision_function(features)
    else:
        scores = classifier.predict_proba(features)
    if not np.isfinite(scores).all():
        raise ValueError("Non-finite intent scores")
    order = np.argsort(-scores, axis=1, kind="stable")
    top, second = order[:, 0], order[:, 1]
    rows = np.arange(len(scores))
    winner, runner_up = scores[rows, top], scores[rows, second]
    if isinstance(classifier, M3LinearSVC):
        margins = classifier.confidence(winner, runner_up)
    else:
        margins = winner - runner_up
    if issparse(features):
        # An intercept alone must never authorize an action.
        margins[np.asarray(features.getnnz(axis=1)).ravel() == 0] = 0.0
    return classifier.classes_[top], margins
