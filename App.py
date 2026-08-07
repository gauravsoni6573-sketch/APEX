import sqlite3
import json
from Summarizer import summarize_text
from QuizGenerator import generate_quiz
from paths import DB_PATH

# Helper for safe connection handling across threads
def get_db_connection():
    return sqlite3.connect(DB_PATH, timeout=15.0)

# 1. Database Setup
def setup_database():
    """Create the Notes and Quizzes tables if they don't already exist."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL;")
        except Exception:
            pass
        
        # Create table for Notes
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS Notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_text TEXT,
                summary_text TEXT
            )
        ''')
        
        # Migration: add 'title' column if upgrading from old schema
        cursor.execute("PRAGMA table_info(Notes)")
        note_cols = [row[1] for row in cursor.fetchall()]
        if "title" not in note_cols:
            cursor.execute("ALTER TABLE Notes ADD COLUMN title TEXT DEFAULT ''")
        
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

        # Create table for Chats
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS Chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT,
                message TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Migration: add session_date column if upgrading from old schema
        cursor.execute("PRAGMA table_info(Chats)")
        chat_cols = [row[1] for row in cursor.fetchall()]
        if "session_date" not in chat_cols:
            cursor.execute("ALTER TABLE Chats ADD COLUMN session_date TEXT DEFAULT ''")

        # Create tables for Progress Tracking
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS QuizAttempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id INTEGER,
                score INTEGER,
                total INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (note_id) REFERENCES Notes(id)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS QuestionAttempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attempt_id INTEGER,
                question TEXT,
                correct_answer TEXT,
                user_answer TEXT,
                is_correct INTEGER,
                FOREIGN KEY (attempt_id) REFERENCES QuizAttempts(id)
            )
        ''')
        
        conn.commit()


# 1b. Save a single chat message to history
def save_chat_message(sender, message):
    """Persist one chat turn (user or AI) to the Chats table."""
    from datetime import datetime
    now = datetime.now()
    session_date = now.strftime("%Y-%m-%d")
    timestamp    = now.strftime("%H:%M:%S")
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Chats (role, message, timestamp, session_date) VALUES (?, ?, ?, ?)",
            (sender, message, timestamp, session_date)
        )
        conn.commit()


# 1c. Retrieve full chat history grouped-ready
def get_chat_history():
    """Return all chat messages as list of (session_date, timestamp, role, message)."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT session_date, timestamp, role, message FROM Chats ORDER BY id ASC"
        )
        return cursor.fetchall()


# 2a. Summarize Only
def summarize_only(raw_text, target_length=150, title="Untitled Note"):
    """Summarize raw_text and save the Note record to the database.
    Returns (note_id, summary).
    """
    print("[Summarizer] Running...")
    summary = summarize_text(raw_text, target_length)

    print("[Summarizer] Saving Note to database...")
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Notes (original_text, summary_text, title) VALUES (?, ?, ?)",
            (raw_text, summary, title)
        )
        note_id = cursor.lastrowid
        conn.commit()

    print(f"[OK] [Summarizer] Saved Note #{note_id}")
    return note_id, summary


# 2b. Generate MCQ Only
def generate_quiz_only(text, note_id=None, max_questions=10):
    """Generate MCQ questions from text and optionally save them to the database.
    - text          : the text to quiz from (raw notes OR an existing summary)
    - note_id       : if provided, quizzes are linked to that Note in the DB
    - max_questions : cap on number of questions (Brief=5, Normal=10, Detailed=20)
    Returns list of quiz dicts.
    """
    print(f"[QuizGenerator] Running... (max_questions={max_questions})")
    quizzes = generate_quiz(text, max_questions=max_questions)

    if quizzes and note_id is not None:
        print("[QuizGenerator] Saving quizzes to database...")
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO Quizzes (note_id, question, answer, options) VALUES (?, ?, ?, ?)",
                [(note_id, q['question'], q['answer'], json.dumps(q['options'])) for q in quizzes]
            )
            conn.commit()

    print(f"[OK] [QuizGenerator] Generated {len(quizzes)} questions")
    return quizzes

# --- Progress Tracking Backend Functions ---

def save_quiz_attempt(note_id, score, total, questions_data, title="Interactive Quiz"):
    """
    Save a quiz attempt along with each question's performance.
    If note_id is None or 0, auto-link or create a Note entry in the database so that
    every quiz attempt appears in Progress Topic Mastery and Weak Areas.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if not note_id:
            # Check if a Note with this exact title exists
            cursor.execute("SELECT id FROM Notes WHERE title = ? ORDER BY id DESC LIMIT 1", (title,))
            row = cursor.fetchone()
            if row:
                note_id = row[0]
            else:
                cursor.execute(
                    "INSERT INTO Notes (original_text, summary_text, title) VALUES (?, ?, ?)",
                    (f"Practice quiz topic: {title}", f"Quiz study notes and progress tracking for {title}.", title)
                )
                note_id = cursor.lastrowid

        cursor.execute(
            "INSERT INTO QuizAttempts (note_id, score, total) VALUES (?, ?, ?)",
            (note_id, score, total)
        )
        attempt_id = cursor.lastrowid
        
        cursor.executemany(
            "INSERT INTO QuestionAttempts (attempt_id, question, correct_answer, user_answer, is_correct) VALUES (?, ?, ?, ?, ?)",
            [(attempt_id, q['question'], q['correct_answer'], q['user_answer'], 1 if q['is_correct'] else 0) for q in questions_data]
        )
        conn.commit()
    return note_id

def get_progress_statistics():
    """Return total quizzes taken and overall average score percentage."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT SUM(score), SUM(total), COUNT(id) FROM QuizAttempts")
        total_score, total_questions, total_quizzes = cursor.fetchone()
        
        avg_score = 0
        if total_questions and total_questions > 0:
            avg_score = int((total_score / total_questions) * 100)
            
        return {
            "total_quizzes": total_quizzes or 0,
            "avg_score_pct": avg_score
        }

def get_topic_performance():
    """Return the latest score for each note/topic.
    Returns: [{'note_id': int, 'title': str, 'score': int, 'total': int, 'score_pct': int}]
    """
    with get_db_connection() as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT qa.note_id, n.title, n.summary_text, qa.score, qa.total
            FROM QuizAttempts qa
            JOIN Notes n ON qa.note_id = n.id
            WHERE qa.id IN (
                SELECT MAX(id) FROM QuizAttempts GROUP BY note_id
            )
            ORDER BY qa.id DESC
        ''')
        rows = cursor.fetchall()
        
        results = []
        for r in rows:
            pct = int((r['score'] / r['total']) * 100) if r['total'] > 0 else 0
            results.append({
                "note_id": r['note_id'],
                "title": r['title'] if r['title'] else "Untitled Topic",
                "summary": r['summary_text'],
                "score": r['score'],
                "total": r['total'],
                "score_pct": pct
            })
        return results

def get_weak_areas():
    """Return a list of recent questions the user answered incorrectly.
    Returns: [{'question': str, 'correct_answer': str, 'user_answer': str, 'title': str, 'summary': str}]
    """
    with get_db_connection() as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT q.question, q.correct_answer, q.user_answer, n.title, n.summary_text, n.id as note_id
            FROM QuestionAttempts q
            JOIN QuizAttempts qa ON q.attempt_id = qa.id
            JOIN Notes n ON qa.note_id = n.id
            WHERE q.is_correct = 0
            ORDER BY q.id DESC
            LIMIT 15
        ''')
        rows = cursor.fetchall()
        
        results = []
        # Deduplicate by question text
        seen_qs = set()
        for r in rows:
            if r['question'] not in seen_qs:
                seen_qs.add(r['question'])
                results.append({
                    "note_id": r['note_id'],
                    "question": r['question'],
                    "correct_answer": r['correct_answer'],
                    "user_answer": r['user_answer'],
                    "title": r['title'] if r['title'] else "Untitled Topic",
                    "summary": r['summary_text']
                })
        return results

def get_topic_history(note_id):
    """
    Retrieve all historical attempts and missed questions for a specific topic (note_id).
    Returns: {
      'attempts': [{'score': int, 'total': int, 'pct': int, 'created_at': str}],
      'missed_questions': [{'question': str, 'correct_answer': str, 'user_answer': str}]
    }
    """
    with get_db_connection() as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT score, total, timestamp, id FROM QuizAttempts WHERE note_id = ? ORDER BY id DESC", (note_id,))
        rows = cursor.fetchall()
        attempts = []
        attempt_ids = []
        for r in rows:
            pct = int((r['score'] / r['total']) * 100) if r['total'] > 0 else 0
            attempts.append({
                "score": r['score'],
                "total": r['total'],
                "pct": pct,
                "created_at": r['timestamp'],   # column is 'timestamp' in schema
                "id": r['id']
            })
            attempt_ids.append(r['id'])

        missed = []
        if attempt_ids:
            placeholders = ",".join("?" * len(attempt_ids))
            cursor.execute(f"""
                SELECT question, correct_answer, user_answer 
                FROM QuestionAttempts 
                WHERE attempt_id IN ({placeholders}) AND is_correct = 0 
                ORDER BY id DESC LIMIT 20
            """, attempt_ids)
            seen = set()
            for r in cursor.fetchall():
                if r['question'] not in seen:
                    seen.add(r['question'])
                    missed.append({
                        "question": r['question'],
                        "correct_answer": r['correct_answer'],
                        "user_answer": r['user_answer']
                    })
        return {"attempts": attempts, "missed_questions": missed}

# --- Test the Full Pipeline ---
if __name__ == "__main__":
    setup_database()
    sample_text = """Boolean algebra is the branch of algebra in which the values of the variables are the truth values true and false, usually denoted 1 and 0, respectively. Instead of elementary algebra, where the values of the variables are numbers and the prime operations are addition and multiplication, the main operations of Boolean algebra are the conjunction (AND), the disjunction (OR), and the negation (NOT). It is thus a formalism for describing logical operations, in the same way that elementary algebra describes numerical operations. De Morgan's laws are a pair of transformation rules that are both valid rules of inference. They state that the complement of the union of two sets is the same as the intersection of their complements."""

    note_id, summary = summarize_only(sample_text)
    print(f"Summary: {summary}\n")
    quizzes = generate_quiz_only(summary, note_id=note_id)
    for i, q in enumerate(quizzes, 1):
        print(f"Q{i}: {q['question']} | Answer: {q['answer']}")