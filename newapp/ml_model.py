from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
import numpy as np
import pickle
import os

MODEL_PATH = os.path.join(os.path.dirname(__file__), "simple_interaction_model.pkl")

def _build_synthetic_training_data():
    """
    Small synthetic dataset:
    - features: a tiny 'text' combining med pair + flags (pregnant, alcohol, allergy)
    - label: 1 if known serious interaction, else 0
    """
    X = [
        "aspirin warfarin pregnant noalcohol noallergy",  # serious bleeding risk
        "aspirin ibuprofen no noallergy",                # moderate
        "paracetamol alcohol yesalcohol",                # moderate (liver)
        "metformin cimetidine no",                       # moderate
        "vitaminc ibuprofen no",                         # no interaction
        "aspirin paracetamol no"                         # low
    ]
    y = [1, 1, 1, 1, 0, 0]
    return X, y

def train_and_save():
    X, y = _build_synthetic_training_data()
    vect = CountVectorizer(ngram_range=(1,2))
    Xv = vect.fit_transform(X)
    clf = LogisticRegression()
    clf.fit(Xv, y)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump({"vect": vect, "clf": clf}, f)

def load_model():
    if not os.path.exists(MODEL_PATH):
        train_and_save()
    with open(MODEL_PATH, "rb") as f:
        data = pickle.load(f)
    return data["vect"], data["clf"]

def predict_interaction_probability(meds: list, pregnant: bool, drinks: bool, allergies_text: str) -> float:
    vect, clf = load_model()
    med_text = " ".join([m.lower().replace(" ", "") for m in meds])
    flags = []
    flags.append("pregnant" if pregnant else "notpreg")
    flags.append("alcohol" if drinks else "noalcohol")
    flags.append("allergy" if (allergies_text and allergies_text.strip()) else "noallergy")
    txt = " ".join([med_text] + flags)
    Xv = vect.transform([txt])
    prob = float(clf.predict_proba(Xv)[0][1])  # probability of class 1 (interaction)
    return prob
