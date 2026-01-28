from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from main import Issue, Base

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = f"sqlite:///{os.path.join(BASE_DIR, 'issues.db')}"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine)

Base.metadata.create_all(bind=engine)

session = SessionLocal()

fake_repo = "demo/repo"

fake_issues = [
    Issue(
        id=1,
        repo=fake_repo,
        title="API crashes on startup",
        body="Application fails when environment variable is missing",
        html_url="https://github.com/demo/repo/issues/1",
        created_at="2024-01-01T10:00:00Z",
    ),
    Issue(
        id=2,
        repo=fake_repo,
        title="Documentation unclear",
        body="Setup instructions are missing steps for Windows users",
        html_url="https://github.com/demo/repo/issues/2",
        created_at="2024-01-05T12:00:00Z",
    ),
    Issue(
        id=3,
        repo=fake_repo,
        title="Performance degradation",
        body="Response time increases significantly with large payloads",
        html_url="https://github.com/demo/repo/issues/3",
        created_at="2024-01-10T09:30:00Z",
    ),
]

for issue in fake_issues:
    session.merge(issue)

session.commit()
session.close()

print("✅ Fake issues inserted successfully.")
