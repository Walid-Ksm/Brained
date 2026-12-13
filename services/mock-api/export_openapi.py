import json
from pathlib import Path

from mock_api.main import app

output = Path(__file__).resolve().parents[2] / "docs" / "api" / "mock-api.openapi.json"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
