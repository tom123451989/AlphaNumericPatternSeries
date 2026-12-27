"""
Unit and subprocess tests for v6.0.0 Headless CLI & Automation Pipeline Runner.
"""

import json
import os
import subprocess
import sys

from cli.runner import run_cli, should_run_cli
from database.database_manager import DatabaseManager


def test_cli_detection_and_headless_non_qt_isolation(tmp_path):
    """
    Verify Review Focus #3: invoking main.py --cli works without importing PySide6/QtWidgets.
    """
    assert should_run_cli(["generate", "--start", "A1A", "--count", "5"]) is True
    assert should_run_cli(["--cli", "--version"]) is True
    assert should_run_cli([]) is False

    # Spawn isolated Python subprocess blocking PySide6 to prove headless Linux/CI compatibility
    cmd = [
        sys.executable,
        "-c",
        (
            "import sys; sys.modules['PySide6']=None; "
            "from cli.runner import run_cli; "
            "raise SystemExit(run_cli(['generate', '--start', 'NODE-{A:1}-{N:2}', '--count', '4', '--mode', 'masked_template', '--json']))"
        ),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["last_sequence"] == "NODE-A-04"


def test_cli_generate_save_lookup_export_audit_and_pipeline(tmp_path, capsys):
    db_path = str(tmp_path / "cli_test.sqlite3")

    # 1. generate + save
    rc = run_cli(
        [
            "generate",
            "--start",
            "CLI1A",
            "--count",
            "10",
            "--db",
            db_path,
            "--save",
            "--json",
        ]
    )
    assert rc == 0
    gen_out = json.loads(capsys.readouterr().out)
    assert gen_out["batch_id"] == 1
    assert gen_out["last_sequence"] == "CLI1K"

    # 2. lookup
    rc = run_cli(["lookup", "--start", "CLI1A", "--target", "CLI1K", "--json"])
    assert rc == 0
    lkp_out = json.loads(capsys.readouterr().out)
    assert lkp_out["entry_index"] == 10
    assert lkp_out["exact_on_stride"] is True

    # 3. export SQL & HTML with SHA-256
    sql_path = str(tmp_path / "out.sql")
    html_path = str(tmp_path / "out.html")
    assert run_cli(["export", "--db", db_path, "--batch-id", "1", "--format", "sql", "--out", sql_path, "--sha256", "--json"]) == 0
    capsys.readouterr()
    assert os.path.isfile(sql_path) and os.path.isfile(sql_path + ".sha256")
    with open(sql_path, "r", encoding="utf-8") as fh:
        sql_txt = fh.read()
    assert "CREATE TABLE IF NOT EXISTS exported_series" in sql_txt
    assert "INSERT INTO exported_series" in sql_txt

    assert run_cli(["export", "--db", db_path, "--batch-id", "1", "--range", "1..5", "--format", "html", "--out", html_path, "--json"]) == 0
    capsys.readouterr()
    with open(html_path, "r", encoding="utf-8") as fh:
        html_txt = fh.read()
    assert "<table>" in html_txt and "CLI1F" in html_txt

    # 4. audit --integrity
    assert run_cli(["audit", "--db", db_path, "--integrity", "--json"]) == 0
    aud_out = json.loads(capsys.readouterr().out)
    assert aud_out["integrity_check"] == "ok"

    # 5. pipeline JSON execution
    pipe_cfg = str(tmp_path / "job.apspipeline.json")
    pipe_csv = str(tmp_path / "pipe_out.csv")
    with open(pipe_cfg, "w", encoding="utf-8") as pf:
        json.dump(
            {
                "db_path": db_path,
                "jobs": [
                    {
                        "start": "CLI1K",
                        "count": "5",
                        "mode": "alpha_bijective",
                        "stride": 1,
                        "save": True,
                        "export_path": pipe_csv,
                        "export_format": "csv",
                        "gzip": True,
                    }
                ],
            },
            pf,
        )
    assert run_cli(["pipeline", pipe_cfg, "--json"]) == 0
    pipe_out = json.loads(capsys.readouterr().out)
    assert pipe_out["jobs"][0]["saved_batch_id"] == 2
    assert os.path.isfile(pipe_csv + ".gz")
    db = DatabaseManager(db_path=db_path)
    assert db.get_batches_count() == 2
