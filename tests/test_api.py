from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_invalid_repo():
    response = client.post("/scan", json={"repo": "invalid"})
    assert response.status_code == 400

def test_analyze_without_scan():
    response = client.post(
        "/analyze",
        json={
            "repo": "unknown/repo",
            "prompt": "Analyze issues"
        }
    )
    assert response.status_code == 404

def test_scan_and_analyze():
    scan = client.post(
        "/scan",
        json={"repo": "fastapi/fastapi"}
    )
    assert scan.status_code == 200
    assert scan.json()["cached_successfully"] is True

    analyze = client.post(
        "/analyze",
        json={
            "repo": "fastapi/fastapi",
            "prompt": "Summarize main issue themes"
        }
    )
    assert analyze.status_code == 200
    assert "analysis" in analyze.json()
