# Role in the governance design: this module trains a small, fixed set of
# candidates and picks between them by a written rule, using the validation
# split only. Keeping the candidates few and the rule explicit means the model
# choice can be explained and repeated, and the test split stays untouched.

import joblib
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline

from src.data import TARGET_NAME
from src.features import build_preprocessor

BASELINE_NAME = "majority_baseline"
SIMPLE_MODEL_NAME = "logistic_regression"
TREE_MODEL_NAME = "random_forest"


def make_estimators(config):
    """Return the three candidate classifiers with their fixed settings.

    Class imbalance is handled with class weights (and later by the choice of
    threshold). The data itself is never resampled.
    """
    seed = config["seed"]
    settings = config["model_selection"]
    return {
        BASELINE_NAME: DummyClassifier(strategy="most_frequent"),
        SIMPLE_MODEL_NAME: LogisticRegression(
            alpha=settings["logistic_regression"]["alpha"],
            max_iter=settings["logistic_regression"]["max_iter"],
            class_weight="balanced",
            random_state=seed,
        ),
        TREE_MODEL_NAME: RandomForestClassifier(
            n_estimators=settings["random_forest"]["n_estimators"],
            min_samples_leaf=settings["random_forest"]["min_samples_leaf"],
            class_weight="balanced",
            random_state=seed,
            n_jobs=1,
        ),
    }


def fit_pipeline(estimator, columns, train, config):
    """Fit preprocessing + classifier on the training split and return it."""
    pipeline = Pipeline(
        steps=[
            ("preprocess", build_preprocessor(columns, config)),
            ("classifier", clone(estimator)),
        ]
    )
    pipeline.fit(train[columns], train[TARGET_NAME])
    return pipeline


def dropout_scores(model, frame, columns):
    """Return each row's score for the dropout class (between 0 and 1)."""
    return model.predict_proba(frame[columns])[:, 1]


def train_candidates(columns, train, validation, config):
    """Fit every candidate and measure it on the validation split.

    Returns {name: {"pipeline": ..., "validation": {metric: value}}}.
    """
    results = {}
    for name, estimator in make_estimators(config).items():
        pipeline = fit_pipeline(estimator, columns, train, config)
        scores = dropout_scores(pipeline, validation, columns)
        truth = validation[TARGET_NAME]
        results[name] = {
            "pipeline": pipeline,
            "validation": {
                "roc_auc": float(roc_auc_score(truth, scores)),
                "pr_auc": float(average_precision_score(truth, scores)),
                "accuracy_at_0.5": float(accuracy_score(truth, scores >= 0.5)),
            },
        }
    return results


def choose_algorithm(candidates, config):
    """Pick the algorithm by a written rule and return (name, reason).

    Rule: keep the logistic regression unless the random forest's validation
    ROC-AUC is higher by more than the margin in config.yaml. A simpler model
    is easier to explain to an advisor and to defend, so the more complex one
    has to earn its place.
    """
    margin = config["model_selection"]["min_auc_gain_for_tree_ensemble"]
    simple_auc = candidates[SIMPLE_MODEL_NAME]["validation"]["roc_auc"]
    tree_auc = candidates[TREE_MODEL_NAME]["validation"]["roc_auc"]
    gain = tree_auc - simple_auc

    if gain > margin:
        reason = (
            f"Random forest chosen: its validation ROC-AUC is {gain:.4f} higher than "
            f"the logistic regression's, which is more than the {margin} margin."
        )
        return TREE_MODEL_NAME, reason
    reason = (
        f"Logistic regression kept: the random forest's validation ROC-AUC gain "
        f"({gain:+.4f}) does not exceed the {margin} margin, so the simpler model wins."
    )
    return SIMPLE_MODEL_NAME, reason


def check_candidates_beat_baseline(candidates):
    """Sanity check from the brief: a trained model must beat the baseline.

    This is a bug detector, not a target. If it fails, something is wrong with
    the data or the feature lists and the pipeline should stop.
    """
    baseline = candidates[BASELINE_NAME]["validation"]
    for name in (SIMPLE_MODEL_NAME, TREE_MODEL_NAME):
        trained = candidates[name]["validation"]
        if trained["roc_auc"] <= baseline["roc_auc"]:
            raise RuntimeError(f"{name} does not beat the majority baseline on ROC-AUC.")
        if trained["accuracy_at_0.5"] <= baseline["accuracy_at_0.5"]:
            raise RuntimeError(f"{name} does not beat the majority baseline on accuracy.")


def save_bundle(bundle, path):
    """Save a trained model bundle (a plain dictionary) to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)


def load_bundle(path):
    """Load a model bundle saved by `save_bundle`."""
    return joblib.load(path)
