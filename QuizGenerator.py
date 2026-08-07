import re
import spacy
import random
import sys as _sys
import os as _os

def _load_spacy_model(model_name="en_core_web_sm"):
    """Load spaCy model by path when frozen by PyInstaller, or by name in dev."""
    try:
        if getattr(_sys, "frozen", False):
            _base = _sys._MEIPASS
            _model_dir = _os.path.join(_base, model_name)
            if _os.path.isdir(_model_dir):
                _sub = [d for d in _os.listdir(_model_dir)
                        if _os.path.isdir(_os.path.join(_model_dir, d))]
                if _sub:
                    _model_dir = _os.path.join(_model_dir, _sub[0])
            return spacy.load(_model_dir)
        return spacy.load(model_name)
    except Exception as e:
        print(f"[QuizGenerator] Note: spaCy model load failed ({e}). Falling back to blank English pipeline.")
        try:
            return spacy.blank("en")
        except Exception:
            return None

# Load the English NLP model
nlp = _load_spacy_model("en_core_web_sm")

# --- Filler / stop words — never use as an answer ---
_SKIP_WORDS = {
    "thing", "part", "type", "kind", "form", "way", "case", "time",
    "example", "fact", "result", "number", "term", "group", "area",
    "level", "point", "process", "system", "value", "state", "place",
    "people", "person", "man", "woman", "year", "day", "week", "month",
    "use", "used", "include", "including", "make", "made", "know",
    "information", "data", "note", "answer", "question", "quiz",
    "certainly", "loading", "wait", "please", "model", "here", "sure",
    "hello", "goodbye", "yes", "okay", "actually", "basically",
}

# --- UI / AI artifact patterns — sentences matching these are skipped entirely ---
_JUNK_PATTERNS = [
    r"^\[.*\]",
    r"loading.*please wait",
    r"^certainly!?$",
    r"^(yes|no|okay|sure|hello|hi|hey|thanks|thank you)\.?$",
    r"apex\.?$",
    r"generating.*please wait",
    r"extracting text",
    r"summarizing",
    r"^\s*$",
    r"\bai model\b",
    r"please wait",
    r"^error",
    r"welcome to",
]
_JUNK_RE = re.compile("|".join(_JUNK_PATTERNS), re.IGNORECASE)


def _is_quality_sentence(sent):
    text = sent.text.strip()
    if len(text) < 30 or len(list(sent)) < 6:
        return False
    if _JUNK_RE.search(text):
        return False
    if text.endswith("?"):
        return False
    has_content = any(
        tok.pos_ in ("NOUN", "PROPN") and len(tok.text) > 3
        and tok.text.lower() not in _SKIP_WORDS
        for tok in sent
    )
    if not has_content:
        return False
    has_verb = any(tok.pos_ in ("VERB", "AUX") for tok in sent)
    if not has_verb:
        return False
    words = text.split()
    if len(words) <= 3:
        return False
    caps_words = sum(1 for w in words if w.isupper() and len(w) > 1)
    if caps_words > len(words) * 0.5:
        return False
    return True


def _score_keyword(token_or_span, sent_text):
    text = token_or_span.text
    score = 0
    if hasattr(token_or_span, "label_"):
        label = token_or_span.label_
        if label in ("PERSON", "ORG", "GPE", "PRODUCT", "EVENT", "LAW", "WORK_OF_ART"):
            score += 30
        elif label in ("DATE", "TIME", "PERCENT", "MONEY", "QUANTITY"):
            score += 15
        else:
            score += 20
    else:
        if token_or_span.pos_ == "PROPN":
            score += 20
        elif token_or_span.pos_ == "NOUN":
            score += 10
    score += min(len(text), 20)
    if text.lower() in _SKIP_WORDS:
        score -= 50
    return score


def _collect_all_keywords(doc):
    seen = set()
    keywords = []
    for ent in doc.ents:
        key = ent.text.strip().lower()
        if (len(ent.text) > 3
                and key not in _SKIP_WORDS
                and not _JUNK_RE.search(key)
                and key not in seen):
            seen.add(key)
            keywords.append(ent.text.strip())
    for token in doc:
        key = token.text.lower()
        if (token.pos_ in ("NOUN", "PROPN")
                and len(token.text) > 3
                and key not in _SKIP_WORDS
                and not _JUNK_RE.search(key)
                and key not in seen):
            seen.add(key)
            keywords.append(token.text)
    return keywords


def _clean_source_text(text):
    lines = text.splitlines()
    clean = []
    for line in lines:
        stripped = line.strip()
        if stripped and not _JUNK_RE.search(stripped):
            clean.append(line)
    return "\n".join(clean)


def generate_quiz(text, max_questions=10):
    """
    Generate Multiple Choice Questions (MCQs) from academic text.

    Strategy:
      1. Clean the input to remove AI artifacts and loading messages.
      2. Filter sentences using quality checks (length, has verb, has noun, not junk).
      3. Prefer Named Entities as the correct answer.
      4. Score and rank keyword candidates to pick the most informative one.
      5. Pull plausible distractors from other keywords in the text.
      6. De-duplicate: the same answer word never appears twice.
    """
    text = _clean_source_text(text)
    if not text.strip():
        return []

    doc = nlp(text)
    all_keywords = _collect_all_keywords(doc)
    quiz_data = []
    used_answers = set()

    for sent in doc.sents:
        if len(quiz_data) >= max_questions:
            break

        if not _is_quality_sentence(sent):
            continue

        keyword = None
        best_score = -1

        # Strategy 1: best-scoring Named Entity
        for ent in sent.ents:
            if (len(ent.text) > 3
                    and ent.text.lower().strip() not in _SKIP_WORDS
                    and ent.text.lower().strip() not in used_answers
                    and not _JUNK_RE.search(ent.text)):
                score = _score_keyword(ent, sent.text)
                if score > best_score:
                    best_score = score
                    keyword = ent.text.strip()

        # Strategy 2: best-scoring noun token
        if not keyword:
            candidates = []
            for token in sent:
                if (token.pos_ in ("NOUN", "PROPN")
                        and len(token.text) > 3
                        and token.text.lower() not in _SKIP_WORDS
                        and token.text.lower() not in used_answers
                        and not _JUNK_RE.search(token.text)):
                    s = _score_keyword(token, sent.text)
                    candidates.append((s, token.text))
            if candidates:
                candidates.sort(reverse=True)
                keyword = candidates[0][1]

        if not keyword:
            continue

        used_answers.add(keyword.lower().strip())

        # Build 3 plausible distractors
        distractors_pool = [
            k for k in all_keywords
            if k.lower().strip() != keyword.lower().strip()
            and k.lower().strip() not in _SKIP_WORDS
        ]
        random.shuffle(distractors_pool)
        distractors = distractors_pool[:3]

        placeholders = ["None of the above", "All of the above", "Cannot be determined"]
        while len(distractors) < 3:
            distractors.append(placeholders[len(distractors)])

        options = [keyword] + distractors
        random.shuffle(options)

        question = re.sub(
            rf'\b{re.escape(keyword)}\b',
            "__________",
            sent.text.strip(),
            count=1
        )
        if question == sent.text.strip():
            question = sent.text.strip().replace(keyword, "__________", 1)

        quiz_data.append({
            "question": question,
            "answer":   keyword,
            "options":  options
        })

    return quiz_data


# --- Test Block ---
if __name__ == "__main__":
    test_summary = (
        "Boolean algebra is the branch of algebra in which the values of the variables are truth values. "
        "The main operations of Boolean algebra are the conjunction (AND), "
        "the disjunction (OR), and the negation (NOT). "
        "De Morgan's laws are a pair of transformation rules that are both valid rules of inference. "
        "Alan Turing proposed the concept of a theoretical computing machine in 1936. "
        "The Central Processing Unit (CPU) is the primary component of a computer that executes instructions."
    )

    print("--- Generated MCQ Quiz ---")
    questions = generate_quiz(test_summary)

    for i, q in enumerate(questions, 1):
        letters = ["A", "B", "C", "D"]
        print(f"Q{i}: {q['question']}")
        for j, opt in enumerate(q['options']):
            marker = " v" if opt == q['answer'] else ""
            print(f"   {letters[j]}) {opt}{marker}")
        print(f"   Answer: {q['answer']}\n")
