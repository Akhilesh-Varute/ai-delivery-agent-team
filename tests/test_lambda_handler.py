import json

from agent_team import lambda_handler


def call(path, body):
    return lambda_handler.handler({"rawPath": path, "body": json.dumps(body)}, None)


def test_run_returns_generated_data_and_emits_metrics(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PROVIDER", "mock")
    monkeypatch.setenv("BASE_BACKOFF_S", "0")
    monkeypatch.setenv("PLAYBOOK_PATH", str(tmp_path / "pb.json"))
    records = [{"resource_id": "i-1", "service": "EC2", "region": "x", "monthly_cost": 100.0, "cpu_avg": 2.0}]
    resp = call("/run", {"records": records})
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["run_id"] and body["recommendations"][0]["resource_id"] == "i-1"
    emf = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith('{"_aws"')]
    assert emf and "QualityScore" in emf[-1]


def test_input_validation():
    assert call("/run", {"records": []})["statusCode"] == 400
    assert call("/run", {"records": [{"no_id": 1}]})["statusCode"] == 400
    assert call("/nope", {})["statusCode"] == 404


def test_feedback():
    assert call("/feedback", {"run_id": "abc", "rating": 4})["statusCode"] == 202
    assert call("/feedback", {"run_id": "abc", "rating": 9})["statusCode"] == 400
