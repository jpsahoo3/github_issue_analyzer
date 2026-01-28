# GitHub Issue Analyzer with Local LLM

## Overview
This project is a backend service that:
- Fetches open GitHub issues for a repository
- Caches them locally
- Analyzes the cached issues using a natural-language prompt and a local LLM

The service is designed to be resilient to GitHub rate limits and external API failures by decoupling issue ingestion from analysis.

---

## Tech Stack
- Python
- FastAPI
- SQLite (local persistence)
- Ollama (local LLM runtime)
- Mistral model
- httpx
- SQLAlchemy
- pytest

---

## Why SQLite for Local Storage
SQLite was chosen because it provides the best balance of simplicity and durability for this assignment:

- No external infrastructure or setup required
- Persistent storage across server restarts
- Structured querying (unlike JSON files)
- Easy to inspect during demos
- More reliable than in-memory storage

Other options like Redis or PostgreSQL were intentionally avoided to keep the system lightweight and self-contained.

---

## Setup Instructions

### Prerequisites
- Python 3.10+
- Ollama installed locally

---

### 1. Create and activate virtual environment
```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Install and run Ollama
Download from: https://ollama.com

Pull and start the model:
```bash
ollama pull mistral
ollama serve
```

### 4. Run the server
```bash
uvicorn main:app --reload
```
API will be available at:

http://localhost:8000

Swagger UI: http://localhost:8000/docs

## API Endpoints

### POST /scan
Fetches and caches open GitHub issues for a repository.

**Request**
```json
{
  "repo": "owner/repo",
  "force": false
}
```
**Notes**

- If issues are already cached, the endpoint returns immediately

- Use force: true to refresh cached data

- GitHub API rate limits are detected and handled gracefully

### POST /analyze

Analyzes cached issues using a natural-language prompt and a local LLM.

**Request**
```json
{
  "repo": "owner/repo",
  "prompt": "Find themes across recent issues and recommend what the maintainers should fix first"
}

```
**Notes**

- Operates entirely on cached data

- Independent of GitHub availability

- LLM input size and output length are bounded for predictable latency

## Running Tests
```bash
pytest
```

## AI Prompts Used During Development

### Prompts used for design and implementation

- “Design a backend service to fetch GitHub issues, cache them locally, and analyze them using an LLM.”
- “What is the best local storage option for caching GitHub issues without external dependencies?”
- “How should GitHub API rate limits be detected and handled gracefully?”
- “How can I reduce LLM context size while preserving analysis quality?”
- “Why is SQLite preferable over JSON or in-memory storage for this use case?”

### Prompts used for LLM analysis

- “Find common themes across recent issues and recommend what maintainers should fix first”
- “Summarize the main problem areas and suggest actionable priorities”
- “Identify recurring issues and group them into high-level categories”

### Prompts used inside the analyze endpoint

The /analyze endpoint constructs the following prompt structure:

```bash
You are an experienced open-source maintainer.

Task:
{user_prompt}

GitHub Issues:
{list_of_recent_issues}

Instructions:
- Identify common themes
- Highlight recurring problems
- Recommend clear priorities
- Be concise and actionable
```

**Notes**

- The project intentionally avoids GitHub authentication to keep setup simple

- LLM input size and output length are bounded for predictable latency