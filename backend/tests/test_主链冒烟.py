from pathlib import Path
import os
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["数据目录"] = str(ROOT / "data-smoke")


from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_清场与灌帧(client):
    r = client.post("/api/清场归零")
    assert r.status_code == 200
    r = client.post("/api/灌一撮帧", json={"条数": 3})
    assert r.status_code == 200
    body = r.json()
    assert len(body["写入"]) == 3
    assert body["情览"]["在环帧"] == 3


def test_水位补传云落(client):
    client.post("/api/清场归零")
    client.post("/api/灌一撮帧", json={"条数": 4})
    r = client.post("/api/钉确认水位", json={})
    assert r.status_code == 200
    assert r.json()["已确认序"] >= 1
    client.post("/api/灌一撮帧", json={"条数": 2})
    r = client.post("/api/开补传窗", json={})
    assert r.status_code == 200
    r = client.post("/api/冲补一截", json={})
    assert r.status_code == 200
    assert r.json()["落数"] >= 1
    k = client.get("/api/缓核对").json()
    assert k["核对位"] == "通过"


def test_丢旧溢弃(client):
    client.post("/api/清场归零")
    client.post("/api/改溢策", json={"策略": "丢旧"})
    # 容量 8，灌 9 触发丢旧
    r = client.post("/api/灌一撮帧", json={"条数": 9})
    assert r.status_code == 200
    rows = client.get("/api/列表/溢弃账").json()
    assert len(rows) >= 1
