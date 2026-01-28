import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, Text
from sqlalchemy.orm import declarative_base, sessionmaker
import os

# Timeouts (seconds)
GITHUB_TIMEOUT = httpx.Timeout(10.0, connect=5.0)
MAX_BODY_CHARS = 500

OLLAMA_MODEL = "mistral"          # faster than llama3
OLLAMA_TIMEOUT_SECONDS = 180      # hard upper bound
# -------------------------

# Database Setup
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = f"sqlite:///{os.path.join(BASE_DIR, 'issues.db')}"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

class Issue(Base):
    __tablename__ = "issues"

    id = Column(Integer, primary_key=True)
    repo = Column(Text, index=True)
    title = Column(Text)
    body = Column(Text)
    html_url = Column(Text)
    created_at = Column(Text)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="GitHub Issue Analyzer")

class ScanRequest(BaseModel):
    repo: str
    force: bool = False   # if true, re-scan even if cached

class AnalyzeRequest(BaseModel):
    repo: str
    prompt: str

# -------------------------
# Ollama Helper
# -------------------------
def call_ollama(prompt: str) -> str:
    try:
        response = httpx.post(
            "http://localhost:11434/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "num_predict": 300,     # cap output length
                    "temperature": 0.3
                }
            },
            timeout=OLLAMA_TIMEOUT_SECONDS
        )
    except httpx.TimeoutException:
        raise Exception("LLM request timed out")

    if response.status_code != 200:
        raise Exception(f"Ollama error: {response.text}")

    return response.json().get("response", "")

# -------------------------
# /scan Endpoint
# -------------------------
@app.post("/scan")
async def scan_repo(req: ScanRequest):
    if "/" not in req.repo:
        raise HTTPException(status_code=400, detail="Invalid repo format")

    session = SessionLocal()

    # -------------------------------------------------
    # Fast path: already cached & no force refresh
    # -------------------------------------------------
    existing_count = (
        session.query(Issue)
        .filter(Issue.repo == req.repo)
        .count()
    )

    if existing_count > 0 and not req.force:
        session.close()
        return {
            "repo": req.repo,
            "issues_fetched": 0,
            "cached_successfully": True,
            "status": "already_cached",
            "message": "Using existing cached issues"
        }

    # -------------------------------------------------
    # Scan GitHub
    # -------------------------------------------------
    page = 1
    issues_fetched = 0
    MAX_PAGES = 5   # safety cap (max 500 issues)

    async with httpx.AsyncClient(timeout=GITHUB_TIMEOUT) as client:
        while page <= MAX_PAGES:
            url = f"https://api.github.com/repos/{req.repo}/issues"
            params = {
                "state": "open",
                "per_page": 100,
                "page": page
            }

            resp = await client.get(url, params=params)

            # -----------------------------------------
            # Rate-limit handling
            # -----------------------------------------
            remaining = resp.headers.get("X-RateLimit-Remaining")
            reset_time = resp.headers.get("X-RateLimit-Reset")

            if resp.status_code == 403 or remaining == "0":
                session.close()

                if existing_count > 0:
                    return {
                        "repo": req.repo,
                        "issues_fetched": 0,
                        "cached_successfully": True,
                        "status": "partial",
                        "warning": "GitHub rate limit exceeded. Using cached data.",
                        "retry_after": reset_time
                    }

                raise HTTPException(
                    status_code=429,
                    detail={
                        "message": "GitHub rate limit exceeded. No cached data available.",
                        "retry_after": reset_time
                    }
                )

            if resp.status_code != 200:
                session.close()
                raise HTTPException(
                    status_code=resp.status_code,
                    detail=resp.text
                )

            data = resp.json()
            if not data:
                break

            for item in data:
                # Skip pull requests
                if "pull_request" in item:
                    continue

                issue = Issue(
                    id=item["id"],
                    repo=req.repo,
                    title=item["title"],
                    body=item.get("body", ""),
                    html_url=item["html_url"],
                    created_at=item["created_at"]
                )

                session.merge(issue)
                issues_fetched += 1

            page += 1

    session.commit()
    session.close()

    return {
        "repo": req.repo,
        "issues_fetched": issues_fetched,
        "cached_successfully": True,
        "pages_scanned": page - 1,
        "status": "scanned"
    }

# -------------------------
# /analyze Endpoint
# -------------------------
# @app.post("/analyze")
# def analyze_issues(req: AnalyzeRequest):
#     session = SessionLocal()
#     issues = session.query(Issue).filter(Issue.repo == req.repo).all()
#     session.close()

#     if not issues:
#         raise HTTPException(404, "Repo not scanned or no issues cached")

#     issue_text = ""
#     for i, issue in enumerate(issues[:40]):
#         issue_text += f"""
#             Issue {i+1}
#             Title: {issue.title}
#             Body: {issue.body}
#             Body = (issue.body or "")[:MAX_BODY_CHARS]
#             URL: {issue.html_url}
#             """

#         final_prompt = f"""
#             You are a senior open-source maintainer.

#             Task:
#             {req.prompt}

#             GitHub Issues:
#             {issue_text}

#             Give a concise, actionable analysis.
#             """

#     try:
#         analysis = call_ollama(final_prompt)
#     except Exception as e:
#         raise HTTPException(
#             status_code=504,
#             detail=f"Analysis failed: {str(e)}"
#         )

#     return {"analysis": analysis}

@app.post("/analyze")
def analyze_issues(req: AnalyzeRequest):
    session = SessionLocal()

    issues = (
        session.query(Issue)
        .filter(Issue.repo == req.repo)
        .order_by(Issue.created_at.desc())
        .all()
    )

    session.close()

    if not issues:
        raise HTTPException(
            status_code=404,
            detail="Repo not scanned or no issues cached"
        )

    # -------------------------
    # Context limits (CRITICAL)
    # -------------------------
    MAX_ISSUES = 10          # do NOT increase
    MAX_BODY_CHARS = 400    # truncate long issue bodies

    issue_blocks = []
    for i, issue in enumerate(issues[:MAX_ISSUES]):
        body = (issue.body or "")[:MAX_BODY_CHARS]

        issue_blocks.append(
            f"""
            Issue {i + 1}
            Title: {issue.title}
            Body: {body}
            URL: {issue.html_url}
            """
        )

    issues_text = "\n".join(issue_blocks)

    final_prompt = f"""
        You are an experienced open-source maintainer.

        Task:
        {req.prompt}

        GitHub Issues:
        {issues_text}

        Instructions:
        - Identify common themes
        - Highlight recurring problems
        - Recommend clear priorities
        - Be concise and actionable
    """

    try:
        analysis = call_ollama(final_prompt)
    except Exception as e:
        raise HTTPException(
            status_code=504,
            detail=f"Analysis failed: {str(e)}"
        )

    return {
        "repo": req.repo,
        "issues_analyzed": min(len(issues), MAX_ISSUES),
        "analysis": analysis.strip()
    }
