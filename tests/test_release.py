from pathlib import Path
from subprocess import run
import sys


def test_persistent_rules(tmp_path):
    path = tmp_path / "rules.db"
    code = """import memory, sys
from pathlib import Path
memory.DB = Path(sys.argv[1])
memory.KEY = None
"""
    run([sys.executable, "-c", code + "memory.store('Jobs','Sheet',[('Status','a','b')])", str(path)], check=True)
    run([sys.executable, "-c", code + "assert memory.lookup('Jobs','Sheet')[('Status','a')][0]=='b'",
         str(path)], check=True)


def test_docker_context():
    context = Path(".dockerignore").read_text().splitlines()
    assert context[0] == "*"
    assert set(context[1:]) == {"!Dockerfile", "!requirements.txt", "!app.py", "!memory.py", "!static/", "!static/**"}
    assert "USER 1000:1000" in Path("Dockerfile").read_text()
