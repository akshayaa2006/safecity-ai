"""Crime-category suggestion + duplicate similarity. Suggestions only: humans verify."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
SEED = [  # tiny demo set; replace with a real labelled dataset for your capstone evaluation
 ("phone snatched stolen wallet bike robbery pickpocket","Theft"),("attacked beaten hit fight injured knife","Assault"),
 ("upi otp phishing hacked account online scam","Cybercrime"),("stalking harassing abusive messages threats","Harassment"),
 ("husband beats dowry domestic abuse home","Domestic Violence"),("cheated fake loan money fraud","Fraud"),
 ("broke glass damaged property graffiti","Vandalism"),("child missing disappeared kidnapped","Missing Person")]
URGENT = {"weapon","knife","gun","bleeding","kidnap","fire","dying","unconscious","attack"}
_v = TfidfVectorizer(ngram_range=(1, 2)); _X = _v.fit_transform([t for t, _ in SEED])
_m = LogisticRegression(max_iter=500).fit(_X, [c for _, c in SEED])
def classify(text):
    p = _m.predict_proba(_v.transform([text]))[0]; i = p.argmax()
    urgent = any(w in text.lower() for w in URGENT)
    return {"category": _m.classes_[i], "confidence": round(float(p[i]), 2), "urgent": urgent}
def similar(text, others, threshold=0.45):
    if not others: return []
    v = TfidfVectorizer().fit([text] + [o[1] for o in others])
    s = cosine_similarity(v.transform([text]), v.transform([o[1] for o in others]))[0]
    return [(others[i][0], round(float(x), 2)) for i, x in enumerate(s) if x >= threshold]
