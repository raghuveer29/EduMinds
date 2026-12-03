import os
import logging
import sqlite3
import hashlib
from werkzeug.security import generate_password_hash
import config

def get_connection():
    conn = sqlite3.connect(config.DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def legacy_hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def hash_password(password):
    return generate_password_hash(password)

def init_db():
    conn = get_connection()
    c = conn.cursor()

    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'Student',
            full_name TEXT DEFAULT '',
            email TEXT DEFAULT '',
            is_anonymous INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            approval_status TEXT DEFAULT 'approved',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    try:
        c.execute("ALTER TABLE users ADD COLUMN approval_status TEXT DEFAULT 'approved'")
    except Exception:
        pass

    # Password resets table
    c.execute("""
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            token_hash TEXT NOT NULL,
            expires_at DATETIME NOT NULL,
            used INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_pw_resets_token ON password_resets(token_hash)")

    # Password reset OTPs table (Stage 2)
    c.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            email TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            reset_session_token TEXT NOT NULL,
            expires_at DATETIME NOT NULL,
            attempts INTEGER DEFAULT 0,
            used INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_otp_hash ON password_reset_otps(otp_hash)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_otp_session ON password_reset_otps(reset_session_token)")

    # Login attempts table (Stage 3)
    c.execute("""
        CREATE TABLE IF NOT EXISTS login_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            ip_address TEXT DEFAULT '',
            attempted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            success INTEGER DEFAULT 0
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_login_attempts_user_time ON login_attempts(username, attempted_at)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_login_attempts_ip_time ON login_attempts(ip_address, attempted_at)")

    # Profiles
    c.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            username TEXT PRIMARY KEY,
            name TEXT DEFAULT '',
            skill TEXT DEFAULT 'Not Set',
            mood INTEGER DEFAULT 5,
            bio TEXT DEFAULT '',
            department TEXT DEFAULT '',
            year_of_study TEXT DEFAULT '',
            FOREIGN KEY (username) REFERENCES users(username)
        )""")

    # Mood logs
    c.execute("""
        CREATE TABLE IF NOT EXISTS mood_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            mood INTEGER NOT NULL,
            note TEXT DEFAULT '',
            emotion_tag TEXT DEFAULT '',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")

    # AI Chat history
    c.execute("""
        CREATE TABLE IF NOT EXISTS ai_chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL,
            chat_type TEXT DEFAULT 'counselor',
            save_history INTEGER DEFAULT 1,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    try:
        c.execute("ALTER TABLE ai_chats ADD COLUMN session_id TEXT")
        c.execute("UPDATE ai_chats SET session_id = 'legacy-' || substr(timestamp, 1, 10) WHERE session_id IS NULL AND chat_type = 'tutor'")
    except Exception:
        pass

    # Mentor Persistent Sessions
    c.execute("""
        CREATE TABLE IF NOT EXISTS mentor_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT UNIQUE NOT NULL,
            username TEXT NOT NULL,
            title TEXT DEFAULT 'New Study Session',
            messages TEXT DEFAULT '[]',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            pending_context TEXT DEFAULT '{}'
        )""")
    try:
        c.execute("ALTER TABLE mentor_sessions ADD COLUMN pending_context TEXT DEFAULT '{}'")
    except Exception:
        pass


    # Counselor requests
    c.execute("""
        CREATE TABLE IF NOT EXISTS counselor_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username TEXT NOT NULL,
            counselor_username TEXT,
            status TEXT DEFAULT 'pending',
            is_anonymous INTEGER DEFAULT 0,
            reason TEXT DEFAULT '',
            ai_summary TEXT DEFAULT '',
            ai_support_level TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")

    # Mentor requests
    c.execute("""
        CREATE TABLE IF NOT EXISTS mentor_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username TEXT NOT NULL,
            mentor_username TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            reason TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_username) REFERENCES users(username) ON DELETE CASCADE,
            FOREIGN KEY (mentor_username) REFERENCES users(username) ON DELETE CASCADE
        )""")

    # Human chat messages
    c.execute("""
        CREATE TABLE IF NOT EXISTS human_chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER NOT NULL,
            sender TEXT NOT NULL,
            message TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (request_id) REFERENCES counselor_requests(id)
        )""")

    # Study resources
    c.execute("""
        CREATE TABLE IF NOT EXISTS resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            link TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            description TEXT DEFAULT '',
            added_by TEXT DEFAULT 'admin',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")

    # Mentors
    c.execute("""
        CREATE TABLE IF NOT EXISTS mentors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            expertise TEXT NOT NULL,
            rating REAL DEFAULT 4.5,
            sessions_done INTEGER DEFAULT 0,
            bio TEXT DEFAULT '',
            contact TEXT DEFAULT ''
        )""")



    # AI Learning Module Tables
    c.execute("""
        CREATE TABLE IF NOT EXISTS study_materials (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            username    TEXT DEFAULT '',
            filename    TEXT NOT NULL,
            raw_text    TEXT NOT NULL,
            char_count  INTEGER DEFAULT 0,
            chunk_count INTEGER DEFAULT 0,
            uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS document_chunks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            material_id INTEGER NOT NULL REFERENCES study_materials(id) ON DELETE CASCADE,
            session_id  TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            content     TEXT NOT NULL,
            char_start  INTEGER DEFAULT 0,
            char_end    INTEGER DEFAULT 0
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_dchunks_session ON document_chunks(session_id)")
    c.execute("""
        CREATE TABLE IF NOT EXISTS generated_quizzes (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            material_id INTEGER,
            subject     TEXT DEFAULT 'General',
            questions   TEXT NOT NULL,
            created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    
    # AI Mentor (Sprint 4.0) Tables
    c.execute("""
        CREATE TABLE IF NOT EXISTS academic_memory (
            username TEXT PRIMARY KEY,
            learning_style TEXT DEFAULT 'Not Set',
            strong_subjects TEXT DEFAULT '{}',
            weak_subjects TEXT DEFAULT '{}',
            preferred_study_times TEXT DEFAULT 'Not Set',
            FOREIGN KEY (username) REFERENCES users(username)
        )""")
        
    c.execute("""
        CREATE TABLE IF NOT EXISTS learning_profile (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT UNIQUE NOT NULL,
            learning_style TEXT DEFAULT 'visual',
            preferred_response_length TEXT DEFAULT 'medium',
            preferred_explanation_style TEXT DEFAULT 'story-based',
            likes_examples INTEGER DEFAULT 1,
            likes_code INTEGER DEFAULT 1,
            likes_exam_answers INTEGER DEFAULT 1,
            likes_diagrams INTEGER DEFAULT 1,
            confidence_score REAL DEFAULT 5.0,
            mastered_topics TEXT DEFAULT '[]',
            weak_topics TEXT DEFAULT '[]',
            strong_topics TEXT DEFAULT '[]',
            completed_lessons TEXT DEFAULT '[]',
            revision_topics TEXT DEFAULT '[]',
            last_topic TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            preference_metadata TEXT DEFAULT '{}',
            FOREIGN KEY (student_id) REFERENCES users(username) ON DELETE CASCADE
        )""")
    # Sprint 5.2.3 — Migration: add preference_metadata to existing databases.
    try:
        c.execute(
            "ALTER TABLE learning_profile ADD COLUMN preference_metadata TEXT DEFAULT '{}'"
        )
    except Exception:
        pass  # Column already exists – safe to ignore

        
    # ---------------------------------------------------------
    # Sprint 5.2.1: Learning Signal Extraction Foundation
    # Temporary observations extracted after every Mentor turn.
    # These are NOT the Learning Profile – they feed into it later.
    # ---------------------------------------------------------
    c.execute("""
        CREATE TABLE IF NOT EXISTS learning_signals (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username    TEXT NOT NULL,
            session_id          TEXT NOT NULL,
            created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
            topic               TEXT DEFAULT '',
            intent              TEXT DEFAULT '',
            difficulty          TEXT DEFAULT '',
            response_preference TEXT DEFAULT '',
            requested_example   INTEGER DEFAULT 0,
            requested_code      INTEGER DEFAULT 0,
            requested_quiz      INTEGER DEFAULT 0,
            requested_exam_mode INTEGER DEFAULT 0,
            follow_up           INTEGER DEFAULT 0,
            confidence          TEXT DEFAULT '',
            metadata_json       TEXT DEFAULT '{}',
            signal_version      INTEGER DEFAULT 1,
            extractor_model     TEXT DEFAULT '',
            source              TEXT DEFAULT 'mentor_chat'
        )""")
    c.execute(
        "CREATE INDEX IF NOT EXISTS idx_learning_signals_student "
        "ON learning_signals(student_username)"
    )
    # Sprint 5.2.1.1 — Migration: add metadata columns to existing databases.
    # SQLite does not support IF NOT EXISTS on ALTER TABLE; we catch the
    # OperationalError that is raised when the column already exists.
    for _col_def in (
        "ALTER TABLE learning_signals ADD COLUMN signal_version  INTEGER DEFAULT 1",
        "ALTER TABLE learning_signals ADD COLUMN extractor_model TEXT    DEFAULT ''",
        "ALTER TABLE learning_signals ADD COLUMN source          TEXT    DEFAULT 'mentor_chat'",
    ):
        try:
            c.execute(_col_def)
        except Exception:
            pass  # Column already exists – safe to ignore

    # Daily AI Quiz Phase 1: Structured daily learning topic tracking (AI Tutor)
    c.execute("""
        CREATE TABLE IF NOT EXISTS daily_learning_topics (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            username          TEXT NOT NULL,
            learning_date     TEXT NOT NULL,
            source            TEXT NOT NULL,
            subject           TEXT DEFAULT '',
            normalized_topic  TEXT NOT NULL,
            display_topic     TEXT NOT NULL,
            session_id        TEXT DEFAULT '',
            interaction_count INTEGER DEFAULT 1,
            created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(username, learning_date, source, normalized_topic),
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")
    c.execute(
        "CREATE INDEX IF NOT EXISTS idx_daily_topics_user_date "
        "ON daily_learning_topics(username, learning_date)"
    )
    c.execute(
        "CREATE INDEX IF NOT EXISTS idx_daily_topics_source "
        "ON daily_learning_topics(username, learning_date, source)"
    )

    # Daily AI Quiz Phase 2 (Stage 1): One daily quiz per student per local date
    c.execute("""
        CREATE TABLE IF NOT EXISTS daily_quizzes (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            username               TEXT NOT NULL,
            quiz_date              TEXT NOT NULL,
            topics_json            TEXT NOT NULL,
            questions_json         TEXT NOT NULL,
            draft_answers_json     TEXT DEFAULT '{}',
            submitted_answers_json TEXT DEFAULT '{}',
            evaluation_json        TEXT DEFAULT '{}',
            score                  REAL DEFAULT 0.0,
            total                  INTEGER DEFAULT 16,
            status                 TEXT DEFAULT 'in_progress',
            created_at             DATETIME DEFAULT CURRENT_TIMESTAMP,
            completed_at           DATETIME,
            UNIQUE(username, quiz_date),
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")
    c.execute(
        "CREATE INDEX IF NOT EXISTS idx_daily_quizzes_user_date "
        "ON daily_quizzes(username, quiz_date)"
    )


    c.execute("""
        CREATE TABLE IF NOT EXISTS student_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            target_date TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES users(username)
        )""")
        
    c.execute("""
        CREATE TABLE IF NOT EXISTS study_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            generated_plan TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES users(username)
        )""")

    c.execute("""
        CREATE TABLE IF NOT EXISTS quiz_attempts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id   TEXT NOT NULL,
            username     TEXT DEFAULT '',
            quiz_id      INTEGER NOT NULL REFERENCES generated_quizzes(id),
            subject      TEXT DEFAULT 'General',
            answers      TEXT NOT NULL,
            score        INTEGER DEFAULT 0,
            total        INTEGER DEFAULT 0,
            percentage   REAL DEFAULT 0.0,
            attempted_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS academic_performance (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id   TEXT NOT NULL,
            username     TEXT DEFAULT '',
            subject      TEXT NOT NULL,
            avg_score    REAL DEFAULT 0.0,
            attempts     INTEGER DEFAULT 0,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")

    c.execute("""
        CREATE TABLE IF NOT EXISTS practice_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            topic TEXT NOT NULL,
            flow_type TEXT NOT NULL,
            practice_type TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            result TEXT NOT NULL,
            evaluation_confidence REAL DEFAULT 0.0,
            feedback_summary TEXT DEFAULT '',
            classifier_version INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES users(username) ON DELETE CASCADE
        )""")
    try:
        c.execute("ALTER TABLE practice_attempts ADD COLUMN feedback_summary TEXT DEFAULT ''")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE practice_attempts ADD COLUMN classifier_version INTEGER DEFAULT 1")
    except Exception:
        pass

    c.execute("""
        CREATE TABLE IF NOT EXISTS topic_mastery (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            topic TEXT NOT NULL,
            mastery_score REAL DEFAULT 0.0,
            mastery_level TEXT DEFAULT 'Needs Revision',
            attempt_count INTEGER DEFAULT 0,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
            score_version INTEGER DEFAULT 1,
            FOREIGN KEY (student_id) REFERENCES users(username) ON DELETE CASCADE,
            UNIQUE(student_id, topic)
        )""")





    # Mentoring and Counseling System (Sprint 1)
    c.execute("""
        CREATE TABLE IF NOT EXISTS mentor_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            expertise_areas TEXT DEFAULT '',
            bio TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")

    c.execute("""
        CREATE TABLE IF NOT EXISTS counselor_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            qualifications TEXT DEFAULT '',
            bio TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")

    c.execute("""
        CREATE TABLE IF NOT EXISTS provider_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            provider_username TEXT NOT NULL,
            day_of_week INTEGER NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (provider_username) REFERENCES users(username) ON DELETE CASCADE
        )""")

    c.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username TEXT NOT NULL,
            provider_username TEXT NOT NULL,
            provider_type TEXT NOT NULL,
            appointment_date DATE NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            meeting_link TEXT DEFAULT '',
            internal_notes TEXT DEFAULT '',
            save_preference TEXT DEFAULT 'saved',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_username) REFERENCES users(username) ON DELETE CASCADE,
            FOREIGN KEY (provider_username) REFERENCES users(username) ON DELETE CASCADE
        )""")

    c.execute("""
        CREATE TABLE IF NOT EXISTS appointment_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL,
            rating INTEGER NOT NULL,
            comments TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
        )""")

    # Sprint 1.1: Database Optimization (Indexes)
    c.execute("CREATE INDEX IF NOT EXISTS idx_appointments_student ON appointments(student_username)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_appointments_provider ON appointments(provider_username)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_appointments_date ON appointments(appointment_date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_appointments_status ON appointments(status)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_provider_availability_provider ON provider_availability(provider_username)")

    # ---------------------------------------------------------
    # Sprint 2: Real-Time Communication System
    # ---------------------------------------------------------
    c.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username TEXT NOT NULL,
            provider_username TEXT NOT NULL,
            provider_type TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_message_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_username) REFERENCES users(username) ON DELETE CASCADE,
            FOREIGN KEY (provider_username) REFERENCES users(username) ON DELETE CASCADE
        )""")
        
    # Sprint 5.6.6 / Phase 2: Conversation Session isolation
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN appointment_id INTEGER REFERENCES appointments(id)")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN is_anonymous INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN save_preference TEXT DEFAULT 'saved'")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN anonymous_id TEXT")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN session_ended INTEGER DEFAULT 0")
    except Exception:
        pass

    # Sprint 5.6.6 / Phase 2: Emergency Responder Assignment
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN emergency_responder_username TEXT")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE counselor_profiles ADD COLUMN is_emergency_responder INTEGER DEFAULT 0")
    except Exception:
        pass

    # Sprint 5.6.6 / Phase 2: Stable anonymous counselor identity
    try:
        c.execute("ALTER TABLE users ADD COLUMN anonymous_counselor_id TEXT")
    except Exception:
        pass

    # Phase 2A: Durable save_preference on appointments
    try:
        c.execute("ALTER TABLE appointments ADD COLUMN save_preference TEXT DEFAULT 'saved'")
    except Exception:
        pass

    try:
        c.execute("ALTER TABLE appointments ADD COLUMN is_anonymous INTEGER DEFAULT 0")
    except Exception:
        pass

    # Stage 6: Extended Session End Time for Human Counselor / Provider Sessions
    c.execute("PRAGMA table_info(appointments)")
    appt_cols = [row[1] for row in c.fetchall()]
    if "extended_end_time" not in appt_cols:
        c.execute("ALTER TABLE appointments ADD COLUMN extended_end_time TEXT DEFAULT NULL")

    # Phase 2A: Double-booking partial unique index
    try:
        c.execute("""
            SELECT provider_username, appointment_date, start_time, COUNT(*) as cnt
            FROM appointments
            WHERE status NOT IN ('cancelled', 'rejected')
            GROUP BY provider_username, appointment_date, start_time
            HAVING COUNT(*) > 1
        """)
        dups = c.fetchall()
        if dups:
            logger.error(f"Duplicate active appointments detected: {dups}")
        else:
            c.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_provider_active_slot
                ON appointments(provider_username, appointment_date, start_time)
                WHERE status NOT IN ('cancelled', 'rejected')
            """)
    except Exception as e:
        logger.warning(f"Could not create partial unique index idx_unique_provider_active_slot: {e}")

    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            sender_username TEXT NOT NULL,
            content TEXT NOT NULL,
            message_type TEXT DEFAULT 'text',
            status TEXT DEFAULT 'sent',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
            FOREIGN KEY (sender_username) REFERENCES users(username) ON DELETE CASCADE
        )""")
        
    c.execute("""
        CREATE TABLE IF NOT EXISTS message_attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER NOT NULL,
            file_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            mime_type TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE
        )""")
        
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_presence (
            username TEXT PRIMARY KEY,
            status TEXT DEFAULT 'offline',
            last_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
            socket_id TEXT,
            FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
        )""")
        
    c.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_username TEXT NOT NULL,
            sender_username TEXT,
            title TEXT,
            message TEXT,
            notification_type TEXT,
            reference_id INTEGER,
            action_url TEXT,
            is_read INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (recipient_username) REFERENCES users(username) ON DELETE CASCADE
        )""")

    # Indexes for Sprint 2
    c.execute("CREATE INDEX IF NOT EXISTS idx_conv_student ON conversations(student_username)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_conv_provider ON conversations(provider_username)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_notif_recipient ON notifications(recipient_username)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_notif_unread ON notifications(is_read)")

    # Sprint 5.6.6: Study Plan Progress Tracking
    c.execute("""
        CREATE TABLE IF NOT EXISTS study_plan_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            topic TEXT NOT NULL,
            activity TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Completed',
            completed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, topic, activity)
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_study_plan_prog_student ON study_plan_progress(student_id)")

    # Live Mentor Sessions tables (Sprint 7: Live Mentor Sessions)
    c.execute("""
        CREATE TABLE IF NOT EXISTS live_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id TEXT UNIQUE NOT NULL,
            mentor_username TEXT NOT NULL,
            title TEXT NOT NULL,
            topic TEXT NOT NULL,
            description TEXT DEFAULT '',
            academic_category TEXT DEFAULT 'General',
            session_date DATE NOT NULL,
            start_time TEXT NOT NULL,
            end_time_or_duration TEXT DEFAULT '',
            participant_limit INTEGER DEFAULT 5,
            status TEXT DEFAULT 'scheduled', -- 'scheduled', 'active', 'completed'
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (mentor_username) REFERENCES users(username) ON DELETE CASCADE
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_live_sessions_meeting ON live_sessions(meeting_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_live_sessions_status ON live_sessions(status)")

    c.execute("""
        CREATE TABLE IF NOT EXISTS live_session_participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            student_username TEXT NOT NULL,
            invitation_status TEXT DEFAULT 'invited', -- 'invited', 'joined', 'left'
            joined_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES live_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY (student_username) REFERENCES users(username) ON DELETE CASCADE,
            UNIQUE(session_id, student_username)
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_live_session_part_session ON live_session_participants(session_id)")

    c.execute("""
        CREATE TABLE IF NOT EXISTS live_session_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            sender_username TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES live_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY (sender_username) REFERENCES users(username) ON DELETE CASCADE
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_live_session_msg_session ON live_session_messages(session_id)")

    # Seed Default Users
    # Detect production reliably across both main.py and web/app.py
    env_name = (
        os.environ.get("APP_ENV")
        or os.environ.get("FLASK_ENV")
        or os.environ.get("ENV")
        or ""
    ).strip().lower()
    is_production = env_name in ("production", "prod") or any(
        os.environ.get(k) for k in ("RENDER", "RAILWAY_ENVIRONMENT", "FLY_APP_NAME", "HEROKU_APP_NAME")
    )

    # 1. Always preserve SYSTEM_EMERGENCY sentinel account in all environments
    hashed_sys = hash_password("N/A_NO_LOGIN")
    c.execute(
        "INSERT OR IGNORE INTO users (username,password,role,full_name,is_active,approval_status) VALUES (?,?,?,?,?,?)",
        ("SYSTEM_EMERGENCY", hashed_sys, "system/emergency", "Emergency System", 0, "approved"),
    )
    c.execute(
        "INSERT OR IGNORE INTO profiles (username,name,skill,bio) VALUES (?,?,?,?)",
        ("SYSTEM_EMERGENCY", "Emergency System", "Emergency Support", "System user for emergency chat logic"),
    )

    # 2. Initial Admin account (login-only; never overwrite an existing Admin)
    admin_username = (os.environ.get("ADMIN_INITIAL_USERNAME") or "Admin").strip() or "Admin"
    admin_password = (os.environ.get("ADMIN_INITIAL_PASSWORD") or "").strip()

    c.execute(
        "SELECT 1 FROM users WHERE LOWER(role) = 'admin' OR username = ?",
        (admin_username,),
    )
    admin_exists = c.fetchone() is not None

    if not admin_exists:
        if is_production and not admin_password:
            logging.getLogger(__name__).warning(
                "Skipping initial Admin seeding in production: ADMIN_INITIAL_PASSWORD is not set."
            )
        else:
            effective_admin_pwd = admin_password or "Admineduminds"
            hashed_admin = hash_password(effective_admin_pwd)
            c.execute(
                """
                INSERT INTO users
                (username, password, role, full_name)
                VALUES (?, ?, ?, ?)
                """,
                (
                    admin_username,
                    hashed_admin,
                    "Admin",
                    "System Administrator",
                ),
            )
            c.execute(
                """
                INSERT OR IGNORE INTO profiles
                (username, name, skill, bio)
                VALUES (?, ?, ?, ?)
                """,
                (
                    admin_username,
                    "System Administrator",
                    "All",
                    "System Admin",
                ),
            )

    # 3. Demo accounts: seed only in local/development (or when SEED_DEMO_USERS=true)
    seed_demo = (not is_production) or (
        (os.environ.get("SEED_DEMO_USERS") or "").strip().lower() == "true"
    )
    if seed_demo:
        defaults = [
            ("counselor1", "counsel123", "Counselor", "Dr. Priya Menon", "Counseling, Mental Health & Wellness", "Licensed Student Counselor"),
            ("mentor1", "mentor123", "Mentor", "Prof. Rahul Sharma", "Computer Science, Python, AI/ML", "Academic Mentor & CS Faculty"),
            ("student1", "student123", "Student", "Test Student", "Python", "Student"),
            ("Counselor_emergency", "emergency2000", "EmergencyCounselor", "Emergency Counselor", "Emergency Crisis Support", "Dedicated Emergency Support Account"),
        ]
        for uname, pwd, role, name, skill, bio in defaults:
            hashed = hash_password(pwd)
            c.execute(
                "INSERT OR IGNORE INTO users (username,password,role,full_name,is_active,approval_status) VALUES (?,?,?,?,?,?)",
                (uname, hashed, role, name, 1, "approved"),
            )
            c.execute(
                "INSERT OR IGNORE INTO profiles (username,name,skill,bio) VALUES (?,?,?,?)",
                (uname, name, skill, bio),
            )

    # Ensure all Counselors have a counselor_profile
    c.execute("""
        INSERT INTO counselor_profiles (username, qualifications, bio)
        SELECT username, 'Licensed Counselor', 'Professional student counselor'
        FROM users WHERE role = 'Counselor'
        AND username NOT IN (SELECT username FROM counselor_profiles)
    """)
    # Ensure all Mentors have a mentor_profile
    c.execute("""
        INSERT INTO mentor_profiles (username, expertise_areas, bio)
        SELECT username, 'Computer Science, Python, AI & Machine Learning', 'Academic mentor with extensive engineering and computer science teaching experience'
        FROM users WHERE role = 'Mentor'
        AND username NOT IN (SELECT username FROM mentor_profiles)
    """)

    conn.commit()
    conn.close()

    # Seed mentors and resources
    from .mentor_repository import seed_mentors
    from .resource_repository import seed_resources
    seed_mentors()
    seed_resources()
