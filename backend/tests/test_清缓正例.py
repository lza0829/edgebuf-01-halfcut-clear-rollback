# -*- coding: utf-8 -*-
"""清缓正例：正常清缓同票齐 + 料袋十六进制字节对拍 + HTTP/页面契约。

与 test_半截禁假清空.py 配对：那份先红、专管半截禁假清空；
本文件管正例全绿与料袋不漂。

运行：/tmp/eb-venv/bin/python -m pytest tests/test_清缓正例.py -q
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]      # backend/
REPO = ROOT.parent                               # /workspace
FIX = REPO / "fixtures"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules import 边缓栈  # noqa: E402
from app.modules.半截清缓回滚 import (  # noqa: E402
    初始化 as 清缓初始化,
    确定性预置,
    造半截清残,
    正常清缓,
    核对清缓,
    回滚半截票,
    样张文本,
)

环甲 = "环-节甲"
环乙 = "环-节乙"


def 内存库() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    return c


def 读料单(袋目录: Path) -> dict:
    return json.loads((袋目录 / "料单.json").read_text(encoding="utf-8"))


def 重放正例(料单: dict) -> sqlite3.Connection:
    c = 内存库()
    确定性预置(
        c, 料单["环号"], 料单["节点号"],
        帧数=料单["帧数"], 前水位=料单["前水位"],
    )
    正常清缓(
        c, 料单["环号"], 票键=料单["票键"], 退到序=料单.get("退到序", 0),
    )
    return c


def 执行场景(料单: dict, 场景: dict) -> sqlite3.Connection:
    c = 内存库()
    确定性预置(
        c, 料单["环号"], 料单["节点号"],
        帧数=料单["帧数"], 前水位=料单["前水位"],
    )
    if 场景["动作"] == "半截":
        造半截清残(c, 料单["环号"], 型=场景["型"], 票键=场景["票键"])
    else:
        for 步 in 场景["序列"]:
            if 步["动作"] == "半截":
                造半截清残(c, 料单["环号"], 型=步["型"], 票键=步["票键"])
            else:
                正常清缓(
                    c, 料单["环号"], 票键=步["票键"], 退到序=步.get("退到序", 0)
                )
    return c


# ---------- 1. clear_ok 料袋：按环号回翻，十六进制字节级对拍 ----------

def test_clear_ok料袋_按环分袋且字节对拍不漂():
    袋根 = FIX / "clear_ok"
    环袋 = sorted(p for p in 袋根.iterdir() if p.is_dir())
    assert {p.name for p in 环袋} == {环甲, 环乙}
    for 袋目录 in 环袋:
        料单 = 读料单(袋目录)
        assert 料单["环号"] == 袋目录.name  # 按环号分袋、按环号回翻
        c = 重放正例(料单)
        try:
            实测hex = 样张文本(c, 料单["环号"]).encode("utf-8").hex()
            袋hex = (袋目录 / 料单["样张"]).read_text(encoding="utf-8").strip()
            assert 实测hex == 袋hex, f"{袋目录} 样张漂移"
            k = 核对清缓(c, 料单["环号"])
            for 键, 期望 in 料单["期望"].items():
                assert k[键] == 期望, (袋目录.name, 键, k[键], 期望)
        finally:
            c.close()


def test_clear_ok两环样张互不串():
    甲 = 读料单(FIX / "clear_ok" / 环甲)
    乙 = 读料单(FIX / "clear_ok" / 环乙)
    c甲 = 重放正例(甲)
    c乙 = 重放正例(乙)
    try:
        文甲 = 样张文本(c甲, 环甲)
        文乙 = 样张文本(c乙, 环乙)
        assert 环乙 not in 文甲 and 环甲 not in 文乙
        assert 文甲 != 文乙
        # 乙环的固定帧号不出现在甲样张
        assert "帧-环-节乙" not in 文甲
        assert "帧-环-节甲" not in 文乙
    finally:
        c甲.close(); c乙.close()


# ---------- 2. clear_torn 料袋：三型 + 交错，逐样张字节对拍 ----------

def test_clear_torn料袋_三型与交错全部字节对拍且判错():
    袋根 = FIX / "clear_torn"
    环袋 = sorted(p for p in 袋根.iterdir() if p.is_dir())
    assert {p.name for p in 环袋} == {环甲, 环乙}
    场景名们 = set()
    for 袋目录 in 环袋:
        料单 = 读料单(袋目录)
        assert 料单["环号"] == 袋目录.name
        assert len(料单["场景"]) == 4
        for 场景 in 料单["场景"]:
            场景名们.add(场景["名"])
            样文件 = 袋目录 / 场景["样张"]
            assert 样文件.exists(), 样文件
            c = 执行场景(料单, 场景)
            try:
                实测hex = 样张文本(c, 料单["环号"]).encode("utf-8").hex()
                袋hex = 样文件.read_text(encoding="utf-8").strip()
                assert 实测hex == 袋hex, f"{袋目录.name}/{场景['名']} 样张漂移"
                k = 核对清缓(c, 料单["环号"])
                for 键, 期望 in 场景["期望"].items():
                    assert k[键] == 期望, (袋目录.name, 场景["名"], 键, k[键], 期望)
            finally:
                c.close()
    # 任务书点名的四类料都在
    assert {"帧清水位不回", "水位回帧仍在", "清残水位假降", "半截与正常清缓交错"} <= 场景名们


# ---------- 3. 正例功能：三店同票齐 ----------

def test_正常清缓_三店同票齐且收据自洽(tmp_path):
    库 = tmp_path / "正例.db"
    c = sqlite3.connect(str(库)); c.row_factory = sqlite3.Row
    边缓栈.初始化(c); 清缓初始化(c)
    料 = 确定性预置(c, 环甲, "节甲", 帧数=5, 前水位=2)
    c.commit()

    r = 正常清缓(c, 环甲, 票键="清缓键-功能正例")
    assert r["态"] == "成" and r["重放"] is False
    assert r["前水位"] == 2 and r["后水位"] == 0 and r["清残帧数"] == 5

    # 入帧簿：在环帧全部改清残，帧一条不删（清残留证）
    态们 = {r["态"]: r["n"] for r in c.execute(
        "SELECT 态, COUNT(*) n FROM 入帧簿 WHERE 环号=? GROUP BY 态", (环甲,))}
    assert 态们 == {"清残": 5}
    # 缓环仓：已用归零（头/尾序保留，序不重号）
    仓 = c.execute("SELECT * FROM 缓环仓 WHERE 环号=?", (环甲,)).fetchone()
    assert 仓["已用"] == 0 and 仓["尾序"] == 5
    # 水位钉：回退到清缓基线
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环甲,)).fetchone()
    assert 水["已确认序"] == 0
    # 票证同票落表
    票 = c.execute("SELECT * FROM 清缓票 WHERE 票键=?", ("清缓键-功能正例",)).fetchone()
    assert 票["态"] == "成" and 票["票类"] == "正常" and 票["前水位"] == 2
    # 核对通过，且在环徽与核证同一计数
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "通过" and k["错码"] == ""
    assert k["在环帧数"] == 0 and k["清残帧数"] == 5
    # 样张两次读取一致（确定性）
    assert 样张文本(c, 环甲) == 样张文本(c, 环甲)
    c.close()

    # 拉起后新连接：清缓结果持久，不假清空也不回漂
    c2 = sqlite3.connect(str(库)); c2.row_factory = sqlite3.Row
    try:
        k2 = 核对清缓(c2, 环甲)
        assert k2["核对位"] == "通过" and k2["已确认序"] == 0 and k2["清残帧数"] == 5
    finally:
        c2.close()


def test_交错后回滚与正常清缓各自收口(tmp_path):
    """半截 → 回滚（恢复清缓前）；另起一料做 半截 → 正常清缓（接替收口）。"""
    库 = tmp_path / "交错.db"
    c = sqlite3.connect(str(库)); c.row_factory = sqlite3.Row
    边缓栈.初始化(c); 清缓初始化(c)
    确定性预置(c, 环甲, "节甲", 帧数=4, 前水位=2)
    c.commit()

    造半截清残(c, 环甲, 型="帧清水位未退", 票键="半截键-交错-回滚")
    assert 核对清缓(c, 环甲)["错码"] == "半截清缓"
    rb = 回滚半截票(c, 环甲, 票键="半截键-交错-回滚")
    assert rb["恢复在环"] == 4 and rb["恢复水位"] == 2
    assert 核对清缓(c, 环甲)["核对位"] == "通过"

    # 同一环再做一次半截 + 正常清缓接替
    造半截清残(c, 环甲, 型="帧清水位未退", 票键="半截键-交错-正接")
    r = 正常清缓(c, 环甲, 票键="清缓键-交错-正接")
    assert r["重放"] is False
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "通过" and k["错码"] == ""
    # 后半截证仍未回滚，但已被更晚的正常成票接替收口（不判当前脏）
    assert k["遗留半截票数"] == 1
    assert k["未结半截票"]["票键"] == "半截键-交错-正接"
    # 半截证仍在表里且保持半截残留（键拆开，不被正常票改写）
    半 = c.execute("SELECT 态 FROM 清缓票 WHERE 票键=?", ("半截键-交错-正接",)).fetchone()
    assert 半["态"] == "半截残留"
    正 = c.execute("SELECT 态 FROM 清缓票 WHERE 票键=?", ("清缓键-交错-正接",)).fetchone()
    assert 正["态"] == "成"
    c.close()


# ---------- 4. HTTP 契约（TestClient + 临时库） ----------

@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app.db as dbmod
    数据目录 = tmp_path / "http数据"
    数据目录.mkdir()
    monkeypatch.setattr(dbmod, "数据目录", 数据目录)
    monkeypatch.setattr(dbmod, "库路径", 数据目录 / "边缓.db")
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_http_清缓正例_核对四字段与情览同源(client):
    r = client.post("/api/灌一撮帧", json={"条数": 3})
    assert r.status_code == 200, r.text
    r = client.post("/api/钉确认水位", json={})
    assert r.status_code == 200 and r.json()["已确认序"] == 3

    r = client.post("/api/清缓", json={"票键": "http-正例-1"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["态"] == "成" and b["重放"] is False

    k = client.get("/api/缓核对?环号=环-节甲").json()
    assert k["环号"] == "环-节甲"
    assert k["核对位"] == "通过" and k["错码"] == ""
    assert (k["在环帧数"], k["清残帧数"], k["已确认序"], k["仓已用"]) == (0, 3, 0, 0)

    情 = client.get("/api/情览?环号=环-节甲").json()
    assert 情["环号"] == "环-节甲"
    assert 情["在环帧数"] == k["在环帧数"]          # 缓情屏在环徽 == 核证计数源
    assert 情["已确认序"] == k["已确认序"]          # 水位列同源于钉表
    assert 情["清空徽"]["文"] == "已清"
    assert 情["清空徽"]["错码"] == ""


def test_http_半截判错后回滚_页面数据不假清空(client):
    client.post("/api/灌一撮帧", json={"条数": 3})
    client.post("/api/钉确认水位", json={})
    r = client.post("/api/半截清缓", json={"型": "帧清水位未退", "票键": "http-半-A"})
    assert r.status_code == 200, r.text

    k = client.get("/api/缓核对").json()
    assert k["核对位"] == "未过"
    assert k["错码"] == "半截清缓"
    assert k["错型"] == "帧清水位不回"
    assert (k["在环帧数"], k["已确认序"]) == (0, 3)

    情 = client.get("/api/情览").json()
    assert 情["清空徽"]["态"] == "脏"              # 屏上清空徽直接来自核证
    assert "半截清缓" in 情["清空徽"]["文"]

    r = client.post("/api/回滚半截票", json={"票键": "http-半-A"})
    assert r.status_code == 200, r.text
    k2 = client.get("/api/缓核对").json()
    assert k2["核对位"] == "通过" and k2["在环帧数"] == 3 and k2["已确认序"] == 3


def test_http_连点同票键幂等_不产生第二票(client):
    client.post("/api/灌一撮帧", json={"条数": 2})
    a = client.post("/api/清缓", json={"票键": "http-连点同键"})
    b = client.post("/api/清缓", json={"票键": "http-连点同键"})
    assert a.json()["重放"] is False
    assert b.json()["重放"] is True
    rows = client.get("/api/列表/清缓票").json()
    assert len([r for r in rows if r["票键"] == "http-连点同键"]) == 1


def test_http_邻环核对按环号切开(client):
    from app.db import 连接
    c = 连接()
    try:
        确定性预置(c, 环乙, "节乙", 帧数=3, 前水位=1)
    finally:
        c.close()
    # 节甲是空环（启动清场预置），节乙有料
    k甲 = client.get("/api/缓核对?环号=环-节甲").json()
    assert k甲["环号"] == 环甲 and k甲["核对位"] == "通过" and k甲["在环帧数"] == 0

    r = client.post("/api/半截清缓", json={"环号": 环乙, "票键": "http-乙半"})
    assert r.status_code == 200, r.text
    k乙 = client.get("/api/缓核对?环号=环-节乙").json()
    assert k乙["环号"] == 环乙 and k乙["核对位"] == "未过"
    assert k乙["错码"] == "半截清缓" and k乙["已确认序"] == 1
    # 节甲核对不受节乙半截票影响
    assert client.get("/api/缓核对?环号=环-节甲").json()["错码"] == ""


# ---------- 5. 前端契约：清空徽与水位列分列，禁本地加减 ----------

def test_缓情屏页面_字段直取后端不本地加减():
    页 = (REPO / "frontend" / "src" / "pages" / "缓情屏.jsx").read_text(encoding="utf-8")
    assert "/api/情览" in 页
    assert "在环帧数" in 页 and "已确认序" in 页 and "清空徽" in 页
    # 不允许在前端对计数做加减/聚合来“算清空”
    for 违禁 in ("在环帧 -", "在环帧数 -", ".reduce(", "已用 -", "已确认序 -"):
        assert 违禁 not in 页, f"缓情屏出现本地计数运算：{违禁}"
    # 清空徽与水位列必须是两个独立渲染位
    assert "水位" in 页


def test_缓核对页面_展示环号在环帧已确认序错码与回滚():
    页 = (REPO / "frontend" / "src" / "pages" / "缓核对.jsx").read_text(encoding="utf-8")
    for 字段 in ("环号", "在环帧数", "已确认序", "错码", "回滚半截票"):
        assert 字段 in 页, f"缓核对页缺少 {字段}"
