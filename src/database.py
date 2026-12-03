
import os
from pathlib import Path
from datetime import datetime, timezone

import aiosqlite


# Render will store the database on its persistent disk.
# For local development, it uses a local data folder.
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/jobs.db")


async def initialize_database():
    """Create the database and its tables if they don't exist."""

    db_path = Path(DATABASE_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                location TEXT,
                job_url TEXT NOT NULL UNIQUE,
                source TEXT,
                description TEXT,
                date_added TEXT NOT NULL
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS application_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER,
                cover_letter TEXT,
                resume_notes TEXT,
                application_answers TEXT,
                status TEXT DEFAULT 'draft',
                date_created TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES jobs(id)
            )
        """)

        await db.commit()


async def add_job(title, company, job_url, location="", source="", description=""):
    """Save a job listing."""

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            INSERT OR IGNORE INTO jobs
            (title, company, location, job_url, source, description, date_added)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            title,
            company,
            location,
            job_url,
            source,
            description,
            datetime.now(timezone.utc).isoformat()
        ))
        await db.commit()


async def list_jobs(limit=50):
    """Return saved jobs, newest first."""

    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM jobs ORDER BY id DESC LIMIT ?",
            (limit,)
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def save_draft(job_id, cover_letter="", resume_notes="", application_answers=""):
    """Save an application draft for review."""

    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute("""
            INSERT INTO application_drafts
            (job_id, cover_letter, resume_notes, application_answers, status, date_created)
            VALUES (?, ?, ?, ?, 'draft', ?)
        """, (
            job_id,
            cover_letter,
            resume_notes,
            application_answers,
            datetime.now(timezone.utc).isoformat()
        ))
        await db.commit()
        return cursor.lastrowid


async def list_drafts(limit=50):
    """Return application drafts awaiting review."""

    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT application_drafts.*, jobs.title, jobs.company, jobs.job_url
            FROM application_drafts
            LEFT JOIN jobs ON application_drafts.job_id = jobs.id
            ORDER BY application_drafts.id DESC
            LIMIT ?
        """, (limit,))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
