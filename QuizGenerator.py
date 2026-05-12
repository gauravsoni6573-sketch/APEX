import spacy
import random

# Load the English NLP model
nlp = spacy.load("en_core_web_sm")

# Common filler words we don't want as quiz answers
_SKIP_WORDS = {
    "thing", "part", "type", "kind", "form", "way", "case", "time",
    "example", "fact", "result", "number", "term", "group", "area",
    "level", "point", "process", "system", "value", "state"
}


def _collect_all_keywords(doc):
    """
    Harvest every meaningful keyword from the full document.
    Named entities come first (higher quality), then nouns.
    Used to build the distractor pool for MCQ options.
    """
    seen = set()
    keywords = []

    # Named entities are the best distractors
    for ent in doc.ents:
        key = ent.text.lower()
        if len(ent.text) > 3 and key not in _SKIP_WORDS and key not in seen:
            seen.add(key)
            keywords.append(ent.text)

    # Supplement with nouns
    for token in doc:
        key = token.text.lower()
        if (token.pos_ in ("NOUN", "PROPN")
                and len(token.text) > 3
                and key not in _SKIP_WORDS
                and key not in seen):
            seen.add(key)
            keywords.append(token.text)

    return keywords


def generate_quiz(text):
    """
    Generate Multiple Choice Questions (MCQs) from text.

    Each returned dict has:
        question : str   — sentence with the answer replaced by __________
        answer   : str   — the correct answer word/phrase
        options  : list  — 4 shuffled choices (correct + 3 distractors)

    Strategy:
      1. Prefer Named Entities as the correct answer (most informative).
      2. Fall back to the longest non-generic noun in the sentence.
      3. Pull 3 distractors from OTHER keywords across the full text.
      4. Shuffle all 4 options so correct answer isn't always first.
      5. De-duplicate: the same answer word never appears twice.
    """
    doc = nlp(text)
    all_keywords = _collect_all_keywords(doc)
    quiz_data = []
    used_answers = set()

    for sent in doc.sents:
        keyword = None

        # --- Strategy 1: Named Entity (best for academic text) ---
        for ent in sent.ents:
            if (len(ent.text) > 3
                    and ent.text.lower() not in _SKIP_WORDS
                    and ent.text.lower() not in used_answers):
                keyword = ent.text
                break

        # --- Strategy 2: Longest meaningful noun ---
        if not keyword:
            candidates = [
                token.text for token in sent
                if token.pos_ in ("NOUN", "PROPN")
                and len(token.text) > 3
                and token.text.lower() not in _SKIP_WORDS
                and token.text.lower() not in used_answers
            ]
            if candidates:
                keyword = max(candidates, key=len)

        if not keyword:
            continue

        used_answers.add(keyword.lower())

        # --- Build 3 distractors from the rest of the keyword pool ---
        # Only exclude the current answer — NOT all used_answers.
        # Previous correct answers are still valid distractors for other questions.
        distractors = [
            k for k in all_keywords
            if k.lower() != keyword.lower()
        ]
        random.shuffle(distractors)
        distractors = distractors[:3]

        # Pad with generic placeholders if the text is very short
        placeholders = ["None of the above", "All of the above", "Cannot be determined"]
        while len(distractors) < 3:
            distractors.append(placeholders[len(distractors)])

        # Combine correct + distractors and shuffle
        options = [keyword] + distractors
        random.shuffle(options)

        question = sent.text.replace(keyword, "__________", 1)
        quiz_data.append({
            "question": question,
            "answer":   keyword,
            "options":  options          # Always exactly 4 choices
        })

    return quiz_data


# --- Test Block ---
if __name__ == "__main__":
    test_summary = (
        "The main operations of Boolean algebra are the conjunction (AND), "
        "the disjunction (OR), and the negation (NOT). "
        "De Morgan's laws are a pair of transformation rules that are both valid rules of inference."
    )

    print("--- Generated MCQ Quiz ---")
    questions = generate_quiz(test_summary)

    for i, q in enumerate(questions, 1):
        letters = ["A", "B", "C", "D"]
        print(f"Q{i}: {q['question']}")
        for j, opt in enumerate(q['options']):
            marker = " ✓" if opt == q['answer'] else ""
            print(f"   {letters[j]}) {opt}{marker}")
        print(f"   Answer: {q['answer']}\n")