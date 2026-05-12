import sqlite3
import json
from Summarizer import summarize_text
from QuizGenerator import generate_quiz

# 1. Database Setup
def setup_database():
    """Create the Notes and Quizzes tables if they don't already exist."""
    with sqlite3.connect('Progress.db') as conn:
        cursor = conn.cursor()
        
        # Create table for Notes
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS Notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_text TEXT,
                summary_text TEXT
            )
        ''')
        
        # Create table for Quizzes linked to the Notes
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS Quizzes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id INTEGER,
                question TEXT,
                answer TEXT,
                options TEXT,
                FOREIGN KEY (note_id) REFERENCES Notes(id)
            )
        ''')

        # Migration: add 'options' column only if upgrading from old schema
        cursor.execute("PRAGMA table_info(Quizzes)")
        columns = [row[1] for row in cursor.fetchall()]
        if "options" not in columns:
            cursor.execute("ALTER TABLE Quizzes ADD COLUMN options TEXT")
        
        conn.commit()

# 2a. Summarize Only
def summarize_only(raw_text, target_length=150):
    """Summarize raw_text and save the Note record to the database.
    Returns (note_id, summary).
    """
    print("[Summarizer] Running...")
    summary = summarize_text(raw_text, target_length)

    print("[Summarizer] Saving Note to database...")
    with sqlite3.connect('Progress.db') as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Notes (original_text, summary_text) VALUES (?, ?)",
            (raw_text, summary)
        )
        note_id = cursor.lastrowid
        conn.commit()

    print(f"✅ [Summarizer] Saved Note #{note_id}")
    return note_id, summary


# 2b. Generate MCQ Only
def generate_quiz_only(text, note_id=None):
    """Generate MCQ questions from text and optionally save them to the database.
    - text     : the text to quiz from (raw notes OR an existing summary)
    - note_id  : if provided, quizzes are linked to that Note in the DB
    Returns list of quiz dicts.
    """
    print("[QuizGenerator] Running...")
    quizzes = generate_quiz(text)

    if quizzes and note_id is not None:
        print("[QuizGenerator] Saving quizzes to database...")
        with sqlite3.connect('Progress.db') as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO Quizzes (note_id, question, answer, options) VALUES (?, ?, ?, ?)",
                [(note_id, q['question'], q['answer'], json.dumps(q['options'])) for q in quizzes]
            )
            conn.commit()

    print(f"✅ [QuizGenerator] Generated {len(quizzes)} questions")
    return quizzes

# --- Test the Full Pipeline ---
if __name__ == "__main__":
    setup_database()
    sample_text = """Boolean algebra is the branch of algebra in which the values of the variables are the truth values true and false, usually denoted 1 and 0, respectively. Instead of elementary algebra, where the values of the variables are numbers and the prime operations are addition and multiplication, the main operations of Boolean algebra are the conjunction (AND), the disjunction (OR), and the negation (NOT). It is thus a formalism for describing logical operations, in the same way that elementary algebra describes numerical operations. De Morgan's laws are a pair of transformation rules that are both valid rules of inference. They state that the complement of the union of two sets is the same as the intersection of their complements."""

    note_id, summary = summarize_only(sample_text)
    print(f"Summary: {summary}\n")
    quizzes = generate_quiz_only(summary, note_id=note_id)
    for i, q in enumerate(quizzes, 1):
        print(f"Q{i}: {q['question']} | Answer: {q['answer']}")