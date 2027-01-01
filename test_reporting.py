import csv
import json
import xml.etree.ElementTree as ET
from scripts.render_report import render, START, END

def example(mode, run_id, candidates=0):
    return dict(kind=mode,run_id=run_id,created_at="2027-01-01T00:00:00+00:00",
                workflow_outcome="success",target_assets=100,eligible_assets=100,
                sample_count=13104000,tested_hypotheses=69300,significant_hypotheses=3531,
                training_selected_count=1995,candidate_count=candidates,spectral_rows=633600,
                split_days=[54,18,19],months=["2026-09","2026-10","2026-11"],
                secret_private_signal="DO_NOT_PUBLISH",discovery={"leader":"PRIVATE_ASSET"})

def test_report_separation_redaction_and_idempotence(tmp_path):
    (tmp_path/"README.md").write_text("# FFTF\n\nKeep me.\n\n## Scope\nUnchanged.\n")
    render(tmp_path,"historical",example("historical","101"),"success","101","1")
    render(tmp_path,"synthetic",example("synthetic","102",1),"success","102","1")
    render(tmp_path,"synthetic",example("synthetic","102",1),"success","102","1")
    p=tmp_path/"public-research"
    with (p/"history.csv").open() as f:
        assert len(list(csv.DictReader(f)))==2
    assert json.loads((p/"latest.json").read_text())["candidate_count"]==0
    assert json.loads((p/"synthetic.json").read_text())["candidate_count"]==1
    assert len(list((p/"charts").glob("*.svg")))==8
    for file in p.rglob("*"):
        if file.is_file():
            s=file.read_text()
            assert "DO_NOT_PUBLISH" not in s and "PRIVATE_ASSET" not in s
            if file.suffix==".svg":
                ET.fromstring(s)
    readme=(tmp_path/"README.md").read_text()
    assert readme.count(START)==readme.count(END)==1
    assert "Keep me." in readme and "## Scope\nUnchanged." in readme
    assert "historical-summary.svg" in readme and "synthetic-summary.svg" in readme

def test_failed_run_is_not_zero_and_keeps_history(tmp_path):
    (tmp_path/"README.md").write_text("# FFTF\n")
    render(tmp_path,"historical",example("historical","101"),"success","101","1")
    render(tmp_path,"historical",None,"failure","103","1")
    p=tmp_path/"public-research"
    assert json.loads((p/"latest.json").read_text())["candidate_count"] is None
    assert "Unavailable" in (p/"latest.md").read_text()
    with (p/"history.csv").open() as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==2 and rows[-1]["workflow_outcome"]=="failure"

def test_retries_have_distinct_history_entries(tmp_path):
    (tmp_path/"README.md").write_text("# FFTF\n")
    render(tmp_path,"historical",example("historical","1"),"failure","1","1")
    render(tmp_path,"historical",example("historical","1"),"success","1","2")
    with (tmp_path/"public-research/history.csv").open() as f:
        assert len(list(csv.DictReader(f)))==2
