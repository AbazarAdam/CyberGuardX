from app import db


def test_static_app_and_security_headers(client):
    res = client.get("/")
    assert res.status_code == 200 and "CyberGuardX" in res.text
    assert "script-src 'self'" in res.headers["content-security-policy"]
    assert res.headers["x-frame-options"] == "DENY"


def test_foreign_host_is_rejected(client):
    assert client.get("/api/health", headers={"host": "attacker.test"}).status_code == 400


def test_cross_site_requests_are_rejected(client):
    res = client.post("/api/url", json={"url": "example.com"}, headers={"origin": "https://attacker.test"})
    assert res.status_code == 403
    assert client.delete("/api/history", headers={"origin": "https://attacker.test"}).status_code == 403
    assert client.post("/api/url", content='{"url":"example.com"}',
                       headers={"content-type": "text/plain"}).status_code == 415


def test_scan_needs_permission_and_public_target(client):
    assert client.post("/api/scans", json={"url": "example.com"}).status_code == 403
    assert client.post("/api/scans", json={"url": "http://127.0.0.1", "permission": True}).status_code in (202, 400)


def test_private_target_job_fails(client):
    import time
    res = client.post("/api/scans", json={"url": "http://127.0.0.1/", "permission": True})
    job = res.json()["job_id"]
    for _ in range(50):
        status = client.get(f"/api/jobs/{job}").json()
        if status["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert status["status"] == "error" and "Private" in status["error"]


def test_scan_rate_limit(client, monkeypatch):
    from app.scanner import jobs
    monkeypatch.setattr(jobs, "start", lambda url: "x")
    monkeypatch.setenv("CGX_SCAN_LIMIT", "2")
    codes = [client.post("/api/scans", json={"url": "example.com", "permission": True}).status_code
             for _ in range(3)]
    assert codes == [202, 202, 429]


def test_link_history_and_delete(client):
    client.post("/api/url", json={"url": "http://paypa1.com/login?session=secret"})
    items = client.get("/api/history").json()
    assert len(items) == 1 and "secret" not in items[0]["target"]
    assert client.get("/api/history", params={"q": "%' OR 1=1"}).json() == []
    assert client.delete(f"/api/history/{items[0]['id']}").status_code == 200
    assert client.get("/api/stats").json()["total"] == 0


def test_email_needs_consent(client):
    assert client.post("/api/email", json={"email": "a@example.com"}).status_code == 403


def test_validation_errors_do_not_echo_input(client):
    res = client.post("/api/password", json={"password": "s3cret" * 40})
    assert res.status_code == 422 and "s3cret" not in res.text


def _sample():
    finding = {"severity": "high", "title": "<img src=x onerror=alert(1)>", "category": "Cookies",
               "owasp": "", "cwe": "", "evidence": "=HYPERLINK(1)", "remediation": "r", "description": "d",
               "fixes": {}, "key": "k"}
    return db.save("website", "https://example.com/", 80, "B", {
        "host": "example.com", "final_url": "https://example.com/", "grade": "B", "score": 80,
        "categories": {"Cookies": 85}, "counts": {"high": 1}, "findings": [finding]})


def test_reports_escape_hostile_content(client):
    scan_id = _sample()
    html = client.get(f"/api/scans/{scan_id}/report").text
    assert "<img" not in html and "&lt;img" in html
    csv = client.get(f"/api/scans/{scan_id}/report?format=csv").text
    assert "'=HYPERLINK" in csv
    assert client.get(f"/api/scans/{scan_id}/report?format=json").json()["id"] == scan_id
    assert client.get("/api/scans/999").status_code == 404
