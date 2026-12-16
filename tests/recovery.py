import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4


def post(path, body, headers):
    request = urllib.request.Request("http://127.0.0.1:5000" + path, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def submit(state):
    project = "recovery-" + uuid4().hex
    boundary = uuid4().hex
    multipart = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="recovery.txt"\r\n'
        f'Content-Type: text/plain\r\n\r\nArticle 17 persists after a restart.\r\n--{boundary}--\r\n'
    ).encode()
    upload = post(f"/api/v1/data/upload/{project}", multipart, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    job = post(f"/api/v1/data/process/{project}/jobs", json.dumps({"file_id": upload["file_id"]}).encode(),
               {"Content-Type": "application/json", "Idempotency-Key": "restart-test"})
    state.write_text(job["status_url"], encoding="utf-8")


def observe(state):
    url = state.read_text(encoding="utf-8")
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                job = json.load(response)
        except (TimeoutError, urllib.error.URLError):
            time.sleep(1)
            continue
        if job["status"] == "completed":
            assert job["processed_items"] == 1, job
            return
        assert job["status"] == "running", job
        time.sleep(1)
    raise TimeoutError(f"Processing job did not recover: {url}")


if __name__ == "__main__":
    phase, filename = sys.argv[1:]
    {"submit": submit, "observe": observe}[phase](Path(filename))
