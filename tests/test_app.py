from pathlib import Path

import pandas as pd
import pytest

from dream11 import app_data
from dream11.__main__ import main
from tests.fixtures import write_random_matches

ROOT = Path(__file__).resolve().parents[1]


def test_app_data_export(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    write_random_matches(data)
    out = tmp_path / "out"
    main(["--data-dir", str(data), "--out", str(out), "--skip-plots"])
    written = {p.name for p in app_data.export(out, tmp_path / "app")}
    assert written == {"player_match_points.csv.gz", "player_career.csv", "team_records.csv",
                       "model_metrics.csv", "model_vs_baseline.csv", "test_predictions.csv"}
    assert len(pd.read_csv(tmp_path / "app" / "model_metrics.csv")) == 3


def test_dashboard_runs():
    testing = pytest.importorskip("streamlit.testing.v1")
    at = testing.AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value == "How predictable are IPL fantasy points?"
    at.selectbox[1].set_value("wickets").run()
    assert not at.exception
