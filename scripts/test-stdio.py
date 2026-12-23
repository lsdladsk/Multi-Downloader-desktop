import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = subprocess.Popen(
    [os.path.join(ROOT, ".venv", "Scripts", "python.exe"), "-m", "backend.server_stdio"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    text=True, encoding="utf-8", cwd=ROOT,
)
print("ready:", p.stdout.readline().strip())
reqs = [
    {"id": 1, "method": "get_backend_status", "args": []},
    {"id": 2, "method": "get_app_settings", "args": []},
    {"id": 3, "method": "get_quote", "args": []},
    {"id": 4, "method": "poll_events", "args": []},
    {"id": 5, "method": "no_such_method", "args": []},
]
for r in reqs:
    p.stdin.write(json.dumps(r) + "\n")
    p.stdin.flush()
for _ in range(len(reqs)):
    line = p.stdout.readline().strip()
    data = json.loads(line)
    res = data.get("result", data)
    print(data.get("id"), str(res)[:160])
p.stdin.close()
p.wait(timeout=5)
print("exit:", p.returncode)
