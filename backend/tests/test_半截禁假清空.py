# -*- coding: utf-8 -*-
"""半截清缓回滚：禁假清空红例。

覆盖任务书硬条款：
- 三种半截态（帧清水位不回 / 水位回帧仍在 / 清残水位假降）一律直接判错；
- 半截失败整票回退到清缓前水位，新连接（拉起）后不许假清空；
- 同环真双线程抢清缓只能失败闭，败方空手；
- 连点两次同票键走幂等重放，不得冒充双线程对撞；
- 半截键与正常清缓键分命名空间；邻环半截票不串本环；
- 抽掉半截证后再读在环帧与已确认序，要能切开验。

运行：/tmp/eb-venv/bin/python -m pytest tests/test_半截禁假清空.py -q
"""
from __future__ import annotations

import sqlite3
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules import 边缓栈  # noqa: E402
from app.modules.清缓忙点拒 import 清缓忙点  # noqa: E402
from app.modules.半截清缓回滚 import (  # noqa: E402
    初始化 as 清缓初始化,
    确定性预置,
    造半截清残,
    核对清缓,
    正常清缓,
    回滚半截票,
    样张文本,
    错码_半截,
    错型_帧清水位不回,
    错型_水位回帧仍在,
    错型_清残水位假降,
    型_帧清水位未退,
    型_水位回帧仍在,
    型_清残水位假降,
)

环甲 = "环-节甲"
环乙 = "环-节乙"


def 开库(路径: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(路径))
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


@pytest.fixture()
def 料库(tmp_path):
    """每个用例一个全新 sqlite 文件，预置节甲 5 帧、前水位 2。"""
    库路径 = tmp_path / "清缓红例.db"
    c = 开库(库路径)
    边缓栈.初始化(c)
    清缓初始化(c)
    料 = 确定性预置(c, 环甲, "节甲", 帧数=5, 前水位=2)
    c.commit()
    yield c, 库路径, 料
    c.close()


def 新连接读(库路径: Path, 环号: str):
    """模拟进程拉起：另开连接只读三店切片。"""
    c = 开库(库路径)
    try:
        帧 = c.execute(
            "SELECT 态, COUNT(*) n FROM 入帧簿 WHERE 环号=? GROUP BY 态", (环号,)
        ).fetchall()
        仓 = c.execute("SELECT 已用 FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
        水 = c.execute("SELECT 已确认序 FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
        票 = c.execute(
            "SELECT 票键, 票类, 态 FROM 清缓票 WHERE 环号=? ORDER BY id", (环号,)
        ).fetchall()
        return {
            "帧态": {r["态"]: r["n"] for r in 帧},
            "仓已用": 仓["已用"] if 仓 else None,
            "已确认序": 水["已确认序"] if 水 else None,
            "票": [dict(r) for r in 票],
        }
    finally:
        c.close()


# ---------- 1. 三种半截态直接判错 ----------

def test_半截A_帧清水位不回_核对判错且字段齐(料库):
    c, 库路径, 料 = 料库
    r = 造半截清残(c, 环甲, 型=型_帧清水位未退, 票键="半截键-甲-A")
    assert r["错码"] == 错码_半截

    k = 核对清缓(c, 环甲)
    assert k["环号"] == 环甲
    assert k["核对位"] == "未过"
    assert k["错码"] == 错码_半截
    assert k["错型"] == 错型_帧清水位不回
    # 缓核对必须回：环号、在环帧数、已确认序、错码
    assert k["在环帧数"] == 0
    assert k["清残帧数"] == 5
    assert k["已确认序"] == 2          # 水位钉停在清缓前
    assert k["仓已用"] == 0           # 缓环仓已归零
    assert k["半截脏"] is True

    # 拉起后另开连接：仍然是脏态，不许假清空
    读 = 新连接读(库路径, 环甲)
    assert 读["帧态"].get("清残") == 5
    assert 读["帧态"].get("在环", 0) == 0
    assert 读["仓已用"] == 0
    assert 读["已确认序"] == 2
    c2 = 开库(库路径)
    try:
        k2 = 核对清缓(c2, 环甲)
        assert k2["核对位"] == "未过"
        assert k2["错码"] == 错码_半截
    finally:
        c2.close()


def test_半截B_水位回帧仍在_直接判错(料库):
    c, _, _ = 料库
    造半截清残(c, 环甲, 型=型_水位回帧仍在, 票键="半截键-甲-B")
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "未过"
    assert k["错码"] == 错码_半截
    assert k["错型"] == 错型_水位回帧仍在
    assert k["在环帧数"] == 5         # 帧还在
    assert k["仓已用"] == 5
    assert k["已确认序"] == 0         # 水位却已回退（假退）


def test_正常新环水位为零不算半截(料库):
    """未做过清缓的新环：水位 0 + 在环帧是正常态，不得误报。"""
    c, _, _ = 料库
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "通过"
    assert k["错码"] == ""
    assert k["在环帧数"] == 5
    assert k["已确认序"] == 2  # 预置前水位 2


def test_半截C_清残帧还在水位假降_直接判错(料库):
    c, _, _ = 料库
    造半截清残(c, 环甲, 型=型_清残水位假降, 票键="半截键-甲-C")
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "未过"
    assert k["错码"] == 错码_半截
    assert k["错型"] == 错型_清残水位假降
    assert k["清残帧数"] == 5         # 清残帧还在
    assert k["已确认序"] == 0         # 水位假降
    assert k["仓已用"] == 5           # 环计数没跟着归零


# ---------- 2. 回滚收口：整票退回清缓前，抽证后可切开验 ----------

@pytest.mark.parametrize("型,期望错型", [
    (型_帧清水位未退, 错型_帧清水位不回),
    (型_水位回帧仍在, 错型_水位回帧仍在),
    (型_清残水位假降, 错型_清残水位假降),
])
def test_回滚半截票_三型都退回清缓前(料库, 型, 期望错型):
    c, 库路径, 料 = 料库
    键 = f"半截键-回滚-{型}"
    造半截清残(c, 环甲, 型=型, 票键=键)
    assert 核对清缓(c, 环甲)["错型"] == 期望错型

    r = 回滚半截票(c, 环甲, 票键=键)
    assert r["回滚"] is True
    assert r["恢复水位"] == 2         # 清缓前水位
    assert r["恢复在环"] == 5

    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "通过"
    assert k["错码"] == ""
    assert k["在环帧数"] == 5
    assert k["清残帧数"] == 0
    assert k["仓已用"] == 5
    assert k["已确认序"] == 2

    # 抽掉半截证（删票）后，另开连接再读：在环帧与已确认序能切开验
    c.execute("DELETE FROM 清缓票 WHERE 环号=?", (环甲,))
    c.commit()
    读 = 新连接读(库路径, 环甲)
    assert 读["帧态"].get("在环") == 5
    assert 读["帧态"].get("清残", 0) == 0
    assert 读["仓已用"] == 5
    assert 读["已确认序"] == 2
    c2 = 开库(库路径)
    try:
        assert 核对清缓(c2, 环甲)["核对位"] == "通过"
    finally:
        c2.close()


def test_无半截票可回滚_明确报错(料库):
    c, _, _ = 料库
    with pytest.raises(Exception):
        回滚半截票(c, 环甲)


# ---------- 3. 正常清缓半路故障：同成败，整票回退，拉起不假清空 ----------

@pytest.mark.parametrize("故障点", ["帧改写后", "计数后", "水位后"])
def test_正常清缓半路故障_整票回退且重启不假清空(料库, 故障点):
    c, 库路径, _ = 料库
    键 = f"清缓键-故障-{故障点}"
    with pytest.raises(边缓栈.边缓异常):
        正常清缓(c, 环甲, 票键=键, 故障=故障点)

    # 同一连接：事务已回滚，三店仍是清缓前
    读 = 新连接读(库路径, 环甲)  # 新连接读已提交内容；故障回滚未提交
    assert 读["帧态"].get("在环") == 5
    assert 读["帧态"].get("清残", 0) == 0
    assert 读["仓已用"] == 5
    assert 读["已确认序"] == 2
    assert not [t for t in 读["票"] if t["票键"] == 键]

    # 再用原连接核对（回滚后仍可继续用）
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "通过"
    assert k["在环帧数"] == 5

    # 拉起后（全新连接）依旧是清缓前，绝不能假清空
    c2 = 开库(库路径)
    try:
        k2 = 核对清缓(c2, 环甲)
        assert k2["核对位"] == "通过"
        assert k2["在环帧数"] == 5
        assert k2["已确认序"] == 2
    finally:
        c2.close()


# ---------- 4. 同环真双线程对撞：一胜一败，败方空手 ----------

def test_同环真双线程抢清缓_失败闭败方空手(tmp_path):
    库路径 = tmp_path / "对撞.db"
    c0 = 开库(库路径)
    边缓栈.初始化(c0)
    清缓初始化(c0)
    确定性预置(c0, 环甲, "节甲", 帧数=5, 前水位=2)
    c0.commit()
    c0.close()

    闸 = threading.Barrier(2)
    盒 = []
    盒护 = threading.Lock()

    def  worker(名: str, 键: str):
        cc = 开库(库路径)
        try:
            闸.wait(timeout=5)  # 真双线程同时放行
            t0 = time.perf_counter()
            try:
                r = 正常清缓(cc, 环甲, 票键=键, 驻留秒=0.3)
                with 盒护:
                    盒.append({"名": 名, "果": "胜", "键": 键, "票号": r["票号"],
                               "线程": threading.get_ident(), "耗时": time.perf_counter() - t0})
            except 清缓忙点 as e:
                with 盒护:
                    盒.append({"名": 名, "果": "败", "键": 键, "错码": getattr(e, "错码", ""),
                               "信息": str(e), "线程": threading.get_ident(),
                               "耗时": time.perf_counter() - t0})
            except Exception as e:  # noqa: BLE001
                with 盒护:
                    盒.append({"名": 名, "果": "异", "键": 键, "信息": repr(e),
                               "线程": threading.get_ident()})
        finally:
            cc.close()

    t1 = threading.Thread(target=worker, args=("甲线", "清缓键-对撞-甲"), name="对撞甲")
    t2 = threading.Thread(target=worker, args=("乙线", "清缓键-对撞-乙"), name="对撞乙")
    t1.start(); t2.start()
    t1.join(timeout=15); t2.join(timeout=15)
    assert not t1.is_alive() and not t2.is_alive(), "对撞线程超时未结束"

    assert len(盒) == 2, 盒
    胜 = [x for x in 盒 if x["果"] == "胜"]
    败 = [x for x in 盒 if x["果"] == "败"]
    异 = [x for x in 盒 if x["果"] == "异"]
    assert 异 == [], 异
    assert len(胜) == 1 and len(败) == 1, 盒
    # 必须是真双线程
    assert 胜[0]["线程"] != 败[0]["线程"]
    assert "对撞" in 败[0]["错码"] or "忙点" in 败[0]["错码"] or "对撞" in 败[0]["信息"]

    # 败方空手：它的票键在票表里一行都没有
    c = 开库(库路径)
    try:
        败键 = 败[0]["键"]
        败票 = c.execute("SELECT * FROM 清缓票 WHERE 票键=?", (败键,)).fetchall()
        assert 败票 == []
        胜票 = c.execute("SELECT * FROM 清缓票 WHERE 票键=?", (胜[0]["键"],)).fetchall()
        assert len(胜票) == 1 and 胜票[0]["态"] == "成"
        读 = 新连接读(库路径, 环甲)
        assert 读["帧态"].get("清残") == 5
        assert 读["帧态"].get("在环", 0) == 0
        assert 读["仓已用"] == 0
        assert 读["已确认序"] == 0
    finally:
        c.close()


# ---------- 5. 连点两次同票键：幂等重放，不是对撞 ----------

def test_连点两次同票键_只成一票且重放(料库):
    c, _, _ = 料库
    键 = "清缓键-连点同键"
    r1 = 正常清缓(c, 环甲, 票键=键)
    r2 = 正常清缓(c, 环甲, 票键=键)
    assert r1["重放"] is False
    assert r2["重放"] is True
    assert r1["票号"] == r2["票号"]
    n = c.execute("SELECT COUNT(*) FROM 清缓票 WHERE 票键=?", (键,)).fetchone()[0]
    assert n == 1
    k = 核对清缓(c, 环甲)
    assert k["核对位"] == "通过" and k["在环帧数"] == 0


def test_同键并发连点_仍只一票(料库):
    """同一票键的两个并发调用 = 同一次清缓意图的重复提交，幂等收口。"""
    c, 库路径, _ = 料库
    键 = "清缓键-同键并发"
    闸 = threading.Barrier(2)
    结果 = []

    def 打():
        cc = 开库(库路径)
        try:
            闸.wait(timeout=5)
            r = 正常清缓(cc, 环甲, 票键=键)
            结果.append(r["重放"])
        finally:
            cc.close()

    ts = [threading.Thread(target=打) for _ in range(2)]
    for t in ts: t.start()
    for t in ts: t.join(timeout=10)
    assert sorted(结果) == [False, True]
    cc = 开库(库路径)
    try:
        assert cc.execute("SELECT COUNT(*) FROM 清缓票 WHERE 票键=?", (键,)).fetchone()[0] == 1
    finally:
        cc.close()


# ---------- 6. 键空间拆开 + 邻环隔离 ----------

def test_半截键与正常清缓键拆开且不得互串(料库):
    c, _, _ = 料库
    半键 = "半截键-甲-拆键"
    正键 = "清缓键-甲-拆键"
    造半截清残(c, 环甲, 型=型_帧清水位未退, 票键=半键)
    # 半截键不能走正常清缓通道
    with pytest.raises(边缓栈.边缓异常):
        正常清缓(c, 环甲, 票键=半键)
    # 正常键独立成票，不被半截票吞掉
    r = 正常清缓(c, 环甲, 票键=正键)
    assert r["态"] == "成" and r["重放"] is False
    rows = c.execute("SELECT 票键, 票类, 态 FROM 清缓票 ORDER BY id").fetchall()
    类 = {r["票键"]: (r["票类"], r["态"]) for r in rows}
    assert 类[半键] == ("半截", "半截残留")
    assert 类[正键] == ("正常", "成")
    assert 半键 != 正键


def test_邻环半截票不串进本环(tmp_path):
    库路径 = tmp_path / "邻环.db"
    c = 开库(库路径)
    边缓栈.初始化(c)
    清缓初始化(c)
    确定性预置(c, 环甲, "节甲", 帧数=5, 前水位=2)
    确定性预置(c, 环乙, "节乙", 帧数=3, 前水位=1)
    c.commit()

    造半截清残(c, 环乙, 型=型_帧清水位未退, 票键="半截键-乙-邻")
    正常清缓(c, 环甲, 票键="清缓键-甲-邻")

    k甲 = 核对清缓(c, 环甲)
    k乙 = 核对清缓(c, 环乙)
    assert k甲["环号"] == 环甲 and k甲["核对位"] == "通过" and k甲["错码"] == ""
    assert k甲["在环帧数"] == 0 and k甲["清残帧数"] == 5
    assert k乙["环号"] == 环乙 and k乙["核对位"] == "未过" and k乙["错码"] == 错码_半截
    assert k乙["在环帧数"] == 0 and k乙["清残帧数"] == 3 and k乙["已确认序"] == 1

    # 样张按环切片：甲的字节样张里不得出现乙环任何键/号
    文甲 = 样张文本(c, 环甲)
    文乙 = 样张文本(c, 环乙)
    assert 环乙 not in 文甲 and "半截键-乙-邻" not in 文甲
    assert 环甲 not in 文乙 and "清缓键-甲-邻" not in 文乙
    assert 文甲 != 文乙
    c.close()
