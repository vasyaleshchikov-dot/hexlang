import json
import re
import subprocess
import sys

out = subprocess.run(
    [sys.executable, "-m", "hexlang", "patterns"],
    capture_output=True,
    text=True,
    encoding="utf-8",
).stdout

row_re = re.compile(
    r"^(?P<name>.+?)\s{2,}(?P<sig>[a-z_]+:[a-z]+)\s+arity=(?P<arity>\d+)\s+(?P<doc>.*)$"
)

rows = []
for line in out.splitlines():
    match = row_re.match(line.rstrip())
    if not match:
        continue
    rows.append(
        {
            "name": match.group("name").strip(),
            "sig": match.group("sig").strip(),
            "arity": int(match.group("arity")),
            "doc": match.group("doc").strip(),
        }
    )

payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
print("actions:", len(rows), "bytes:", len(payload))

with open("hexlang/studio_actions.json", "w", encoding="utf-8") as handle:
    handle.write(payload)
