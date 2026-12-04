"""半截清缓回滚：同票齐清缓、半截判定与整票回滚。

权威约定（同票只留一条权威）：
    以入帧簿帧态 + 缓环仓占用计数（占用侧）为唯一事实源；
    ``缓环仓.已用`` 永远由本环 ``态='在环'`` 帧数同票重算，不允许侧写；
    水位钉回退值由清缓票承载并与帧改写、计数归零在同一事务提交。

三条硬条款：
1. 正常清缓 = 帧态改写（在环→清残留证）+ 环已用归零 + 水位钉回退，同票同成败；
2. 三种半截态（帧清水位不回 / 水位回帧仍在 / 清残水位假降）核对直接判错；
3. 同环不同票键的真并发抢清缓由 ``清缓忙点拒`` 非阻塞失败闭，败方空手；
   同票键重复提交走幂等重放，不冒充对撞。

样张：``样张文本`` 只取三店稳定列（剔除时刻/随机票号以外的易变项，
票号由票键确定性派生），其 UTF-8 字节的十六进制即料袋对拍样张。
"""
from __future__ import annotations

import json
import time

from app.modules.边缓栈 import (
    边缓异常,
    现在,
    新号,
    摘要,
    初始化 as 边缓栈初始化,
)
from app.modules.清缓忙点拒 import (
    抢清缓闸,
    忙环票键,
    清缓忙点,
)

# ---- 错码 / 型 词汇（与任务书、测试、料袋共用） ----
错码_半截 = "半截清缓"
错码_对撞 = "同环清缓对撞"
错码_忙点拒 = "清缓忙点拒"

型_帧清水位未退 = "帧清水位未退"      # A：帧已改清残、仓已零，水位停在清缓前
型_水位回帧仍在 = "水位回帧仍在"      # B：水位已回退，帧态/计数没动
型_清残水位假降 = "清残水位假降"      # C：清残帧还在、水位假降、计数未齐

错型_帧清水位不回 = "帧清水位不回"
错型_水位回帧仍在 = "水位回帧仍在"
错型_清残水位假降 = "清残水位假降"

_合法型 = {型_帧清水位未退, 型_水位回帧仍在, 型_清残水位假降}


# ---------- 表结构 ----------

def 初始化(c) -> None:
    """确保底座三店与清缓票表存在（幂等）。"""
    边缓栈初始化(c)
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 清缓票 (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  票号 TEXT NOT NULL UNIQUE,
  票键 TEXT NOT NULL UNIQUE,
  环号 TEXT NOT NULL,
  票类 TEXT NOT NULL,
  态 TEXT NOT NULL,
  型 TEXT NOT NULL DEFAULT '',
  前在环 INTEGER NOT NULL DEFAULT 0,
  前已用 INTEGER NOT NULL DEFAULT 0,
  前水位 INTEGER NOT NULL DEFAULT 0,
  后水位 INTEGER NOT NULL DEFAULT 0,
  清残帧数 INTEGER NOT NULL DEFAULT 0,
  涉帧 TEXT NOT NULL DEFAULT '[]',
  错码 TEXT NOT NULL DEFAULT '',
  指纹 TEXT NOT NULL DEFAULT '',
  建时 TEXT NOT NULL,
  结时 TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_清缓票_环序 ON 清缓票(环号, id);
"""
    )


# ---------- 计数：同一计数源 ----------

def 在环帧计数(c, 环号: str) -> int:
    return c.execute(
        "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 态='在环'", (环号,)
    ).fetchone()[0]


def 清残帧计数(c, 环号: str) -> int:
    return c.execute(
        "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 态='清残'", (环号,)
    ).fetchone()[0]


def _最新票(c, 环号: str, 票类: str, 态: str | None = None):
    sql = "SELECT * FROM 清缓票 WHERE 环号=? AND 票类=?"
    args: list = [环号, 票类]
    if 态 is not None:
        sql += " AND 态=?"
        args.append(态)
    sql += " ORDER BY id DESC LIMIT 1"
    return c.execute(sql, args).fetchone()


# ---------- 确定性料谱（料袋与测试共用） ----------

def 确定性预置(c, 环号: str, 节点号: str, 帧数: int = 5, 前水位: int = 2) -> dict:
    """按固定帧号/载荷/时刻预置一个可清环，供字节级对拍。

    不使用 uuid 与当前时间写入业务列，保证同料重放字节不漂。
    """
    初始化(c)
    ts = "2026-12-04T00:00:00Z"
    c.execute(
        "INSERT OR IGNORE INTO 边节点(节点号,名,态,入册时) VALUES(?,?,?,?)",
        (节点号, f"边缘柜{节点号}", "在线", ts),
    )
    c.execute(
        "INSERT OR IGNORE INTO 缓环仓(环号,节点号,容量,已用,头序,尾序,建时) "
        "VALUES(?,?,?,?,?,?,?)",
        (环号, 节点号, 8, 帧数, 0, 帧数, ts),
    )
    c.execute(
        "INSERT OR IGNORE INTO 水位钉(环号,已确认序,悬空序,钉时) VALUES(?,?,?,?)",
        (环号, 前水位, 帧数, ts),
    )
    c.execute(
        "INSERT OR IGNORE INTO 溢弃策(环号,策略,改时) VALUES(?,?,?)",
        (环号, "拒新", ts),
    )
    帧号们 = []
    for i in range(1, 帧数 + 1):
        序 = i
        帧号 = f"帧-{环号}-{序:03d}"
        载荷 = f"{节点号}:{环号}:{序}:清缓料"
        c.execute(
            "INSERT OR REPLACE INTO 入帧簿(帧号,节点号,环号,序,载荷摘要,态,入时) "
            "VALUES(?,?,?,?,?,?,?)",
            (帧号, 节点号, 环号, 序, 摘要(载荷), "在环", ts),
        )
        帧号们.append(帧号)
    c.commit()
    return {
        "环号": 环号,
        "节点号": 节点号,
        "帧数": 帧数,
        "前水位": 前水位,
        "尾序": 帧数,
        "帧号": 帧号们,
    }


# ---------- 十六进制样张（按环切片） ----------

def 样张文本(c, 环号: str) -> str:
    """三店 + 清缓票按环号切片的规范化文本（稳定列、稳定序）。"""
    L = ["EDGEBUF-QINGHUAN-YANGZHANG-v1", f"环号={环号}"]
    L.append("[入帧簿]")
    L.append("帧号|节点号|环号|序|载荷摘要|态")
    for r in c.execute(
        "SELECT 帧号,节点号,环号,序,载荷摘要,态 FROM 入帧簿 "
        "WHERE 环号=? ORDER BY 序 ASC, 帧号 ASC",
        (环号,),
    ):
        L.append("|".join(str(r[k]) for k in ("帧号", "节点号", "环号", "序", "载荷摘要", "态")))
    L.append("[缓环仓]")
    L.append("环号|节点号|容量|已用|头序|尾序")
    for r in c.execute(
        "SELECT 环号,节点号,容量,已用,头序,尾序 FROM 缓环仓 WHERE 环号=?", (环号,)
    ):
        L.append("|".join(str(r[k]) for k in ("环号", "节点号", "容量", "已用", "头序", "尾序")))
    L.append("[水位钉]")
    L.append("环号|已确认序|悬空序")
    for r in c.execute(
        "SELECT 环号,已确认序,悬空序 FROM 水位钉 WHERE 环号=?", (环号,)
    ):
        L.append("|".join(str(r[k]) for k in ("环号", "已确认序", "悬空序")))
    L.append("[清缓票]")
    L.append(
        "票号|票键|环号|票类|态|型|前在环|前已用|前水位|后水位|清残帧数|涉帧"
    )
    for r in c.execute(
        "SELECT 票号,票键,环号,票类,态,型,前在环,前已用,前水位,后水位,"
        "清残帧数,涉帧 FROM 清缓票 WHERE 环号=? ORDER BY id ASC",
        (环号,),
    ):
        L.append(
            "|".join(
                str(r[k])
                for k in (
                    "票号", "票键", "环号", "票类", "态", "型", "前在环", "前已用",
                    "前水位", "后水位", "清残帧数", "涉帧",
                )
            )
        )
    return "\n".join(L) + "\n"


def 样张十六进制(c, 环号: str) -> str:
    return 样张文本(c, 环号).encode("utf-8").hex()


# ---------- 核对：回环号 / 在环帧数 / 已确认序 / 错码 ----------

def 核对清缓(c, 环号: str = "环-节甲") -> dict:
    """按环切片核对三店。权威判定只看帧册/仓计数与票证状态。"""
    初始化(c)
    环 = c.execute("SELECT * FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
    if not 环:
        raise 边缓异常("缓环不存在")
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()

    在环 = 在环帧计数(c, 环号)
    清残 = 清残帧计数(c, 环号)
    仓已用 = 环["已用"]
    水序 = 水["已确认序"] if 水 else 0
    尾序 = 环["尾序"]

    占用对齐 = 仓已用 == 在环
    水位未越尾 = 水 is not None and 水序 <= 尾序

    半票 = _最新票(c, 环号, "半截", "半截残留")
    成票 = _最新票(c, 环号, "正常", "成")
    遗留半票数 = c.execute(
        "SELECT COUNT(*) FROM 清缓票 WHERE 环号=? AND 票类='半截' AND 态='半截残留'",
        (环号,),
    ).fetchone()[0]

    错码 = ""
    错型 = ""
    半截脏 = False

    # 最近一张正常成票是否已接替未结半截票（交错收口场景）
    半已接替 = bool(
        半票 and 成票 and 成票["id"] > 半票["id"]
        and 在环 == 0 and 仓已用 == 0 and 水序 == 成票["后水位"]
    )
    # 票级合法清缓后像：清残留证、在环与仓归零、水位等于该票回退锚
    合法成票像 = bool(
        成票 and 在环 == 0 and 仓已用 == 0 and 水序 == 成票["后水位"]
        and (清残 > 0 or 成票["清残帧数"] == 0)
    )

    # A 类门店签名：帧已清残、仓已零，水位却还停在清缓前（>0）。
    # 这是底座旧桩/崩溃残留的直接判错签名；唯有与最近成票锚点一致才豁免。
    签名A = 在环 == 0 and 仓已用 == 0 and 清残 > 0 and 水序 > 0
    if 签名A and not (合法成票像 and 成票["后水位"] == 水序):
        错码 = 错码_半截
        错型 = 错型_帧清水位不回
        半截脏 = True
    elif 半票 is not None and not 半已接替:
        # 有未抽/未回滚的半截证，按当前切片判 B/C/A
        if 半票["型"] == 型_水位回帧仍在 or (
            在环 > 0 and 占用对齐 and 水序 < 半票["前水位"]
        ):
            错码 = 错码_半截
            错型 = 错型_水位回帧仍在
            半截脏 = True
        elif 清残 > 0 and 水序 < 半票["前水位"] and (仓已用 != 0 or not 占用对齐):
            错码 = 错码_半截
            错型 = 错型_清残水位假降
            半截脏 = True
        elif 在环 == 0 and 仓已用 == 0 and 清残 > 0:
            错码 = 错码_半截
            错型 = 错型_帧清水位不回
            半截脏 = True
        elif not 占用对齐:
            错码 = "环计数不齐"
        elif not 水位未越尾:
            错码 = "水位越尾"
    elif not 占用对齐:
        错码 = "环计数不齐"
    elif not 水位未越尾:
        错码 = "水位越尾"

    云落 = c.execute(
        "SELECT COUNT(*) FROM 云落册 WHERE 环号=?", (环号,)
    ).fetchone()[0]

    return {
        "环号": 环号,
        "核对位": "通过" if 错码 == "" else "未过",
        "错码": 错码,
        "错型": 错型,
        "半截脏": 半截脏,
        "在环帧数": 在环,
        "清残帧数": 清残,
        "仓已用": 仓已用,
        "已确认序": 水序,
        "尾序": 尾序,
        "环占用对齐": 占用对齐,
        "水位未越尾": 水位未越尾,
        "云落行": 云落,
        "未结半截票": dict(半票) if 半票 is not None else None,
        "最近正常票": dict(成票) if 成票 is not None else None,
        "遗留半截票数": 遗留半票数,
    }


def 情览(c, 环号: str = "环-节甲") -> dict:
    """缓情屏用按环情览：徽标与水位列全部取后端同一计数源，前端不加减。"""
    初始化(c)
    环 = c.execute("SELECT * FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
    k = 核对清缓(c, 环号)
    在环 = k["在环帧数"]
    清残 = k["清残帧数"]
    仓已用 = k["仓已用"]

    if k["错码"] == 错码_半截:
        清空徽文 = "半截清缓·禁假清空"
        清空徽态 = "脏"
    elif 在环 == 0 and 仓已用 == 0 and 清残 > 0:
        清空徽文 = "已清"
        清空徽态 = "清"
    elif 在环 == 0 and 清残 == 0:
        清空徽文 = "空环"
        清空徽态 = "空"
    else:
        清空徽文 = "在环有帧"
        清空徽态 = "缓"

    return {
        # —— 旧键兼容（默认环即节甲） ——
        "节点数": c.execute("SELECT COUNT(*) FROM 边节点").fetchone()[0],
        "在线数": c.execute("SELECT COUNT(*) FROM 边节点 WHERE 态='在线'").fetchone()[0],
        "环已用": 仓已用,
        "环容量": 环["容量"] if 环 else 0,
        "已确认序": k["已确认序"],
        "悬空序": 水["悬空序"] if 水 else 0,
        "在环帧": 在环,
        "溢弃行": c.execute("SELECT COUNT(*) FROM 溢弃账").fetchone()[0],
        "补传窗": c.execute("SELECT COUNT(*) FROM 补传轨 WHERE 态='开'").fetchone()[0],
        "云落行": c.execute("SELECT COUNT(*) FROM 云落册").fetchone()[0],
        # —— 新分列：清空徽 / 水位列 / 同一计数源 ——
        "环号": 环号,
        "在环帧数": 在环,
        "清残帧数": 清残,
        "清空徽": {"文": 清空徽文, "态": 清空徽态, "错码": k["错码"], "错型": k["错型"]},
        "错码": k["错码"],
        "核对位": k["核对位"],
    }


# ---------- 半截清残：注入可观测的半截态（单独可绿） ----------

def _票号(票键: str) -> str:
    return f"票-{摘要(票键)}"


def 造半截清残(
    c,
    环号: str = "环-节甲",
    型: str = 型_帧清水位未退,
    票键: str = "",
) -> dict:
    """造出一种半截清缓现场并落一张 ``票类='半截'`` 的半截证。

    这是“半截清残函数”：只制造/记录半截态，不做收口；
    三种型对应料袋 clear_torn 的三份十六进制样张。
    """
    初始化(c)
    _环 = 边缓栈环(c, 环号)
    if 型 not in _合法型:
        raise 边缓异常(f"未知半截型：{型}")
    if not 票键:
        票键 = 新号("半截键")
    if 票键.startswith("清缓键"):
        raise 边缓异常("票键类别不符：清缓键不能用于半截票")
    已 = c.execute("SELECT 1 FROM 清缓票 WHERE 票键=?", (票键,)).fetchone()
    if 已:
        raise 边缓异常(f"票键已存在：{票键}")

    水前 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
    前水位 = 水前["已确认序"] if 水前 else 0
    前已用 = _环["已用"]
    在环帧 = c.execute(
        "SELECT 帧号 FROM 入帧簿 WHERE 环号=? AND 态='在环' ORDER BY 序 ASC, 帧号 ASC",
        (环号,),
    ).fetchall()
    涉帧 = [r["帧号"] for r in 在环帧]
    前在环 = len(涉帧)
    ts = 现在()

    if 型 == 型_帧清水位未退:
        # 帧改写 + 仓归零，唯独水位钉不动 → 帧清水位不回
        c.execute(
            "UPDATE 入帧簿 SET 态='清残' WHERE 环号=? AND 态='在环'", (环号,)
        )
        c.execute("UPDATE 缓环仓 SET 已用=0 WHERE 环号=?", (环号,))
        后水位 = 前水位
        清残数 = 前在环
    elif 型 == 型_水位回帧仍在:
        # 只把水位假退，帧态与环计数原样
        c.execute(
            "UPDATE 水位钉 SET 已确认序=0, 钉时=? WHERE 环号=?", (ts, 环号)
        )
        后水位 = 0
        清残数 = 0
    else:  # 型_清残水位假降
        # 帧已改清残、水位假降，但缓环仓占用没跟着归零
        c.execute(
            "UPDATE 入帧簿 SET 态='清残' WHERE 环号=? AND 态='在环'", (环号,)
        )
        c.execute(
            "UPDATE 水位钉 SET 已确认序=0, 钉时=? WHERE 环号=?", (ts, 环号)
        )
        后水位 = 0
        清残数 = 前在环

    票号 = _票号(票键)
    c.execute(
        "INSERT INTO 清缓票(票号,票键,环号,票类,态,型,前在环,前已用,前水位,"
        "后水位,清残帧数,涉帧,错码,指纹,建时,结时) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            票号, 票键, 环号, "半截", "半截残留", 型, 前在环, 前已用, 前水位,
            后水位, 清残数, json.dumps(涉帧, ensure_ascii=False), 错码_半截,
            "", ts, "",
        ),
    )
    c.commit()
    指纹 = 摘要(样张文本(c, 环号))
    c.execute("UPDATE 清缓票 SET 指纹=? WHERE 票号=?", (指纹, 票号))
    c.commit()

    return {
        "票号": 票号,
        "票键": 票键,
        "环号": 环号,
        "票类": "半截",
        "型": 型,
        "态": "半截残留",
        "错码": 错码_半截,
        "指纹": 指纹,
        "核对": 核对清缓(c, 环号),
        "情览": 情览(c, 环号),
    }


def 边缓栈环(c, 环号: str):
    环 = c.execute("SELECT * FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
    if not 环:
        raise 边缓异常("缓环不存在")
    return 环


# ---------- 正常清缓：同票齐 + 忙点闸 + 故障回滚 ----------

def 正常清缓(
    c,
    环号: str = "环-节甲",
    票键: str = "",
    退到序: int = 0,
    故障: str | None = None,
    驻留秒: float = 0.0,
) -> dict:
    """一张清缓票内完成三件事，同成败。

    - 帧态改写：本环所有 ``在环`` 帧 → ``清残``（留证，不删帧）；
    - 环计数：``缓环仓.已用`` 按帧册在环数同票归零；
    - 水位回退：``水位钉.已确认序`` → ``退到序``（默认 0，清缓基线）。

    ``故障`` 仅用于回滚演练：``帧改写后`` / ``计数后`` / ``水位后``
    在对应写之后抛错，函数整票 rollback。``驻留秒`` 为对撞脚本/测试
    专用的闸内驻留缝，生产调用默认 0。
    """
    初始化(c)
    环 = 边缓栈环(c, 环号)
    if 退到序 < 0:
        raise 边缓异常("回退序不可为负")
    if not 票键:
        票键 = 新号("清缓键")
    if 票键.startswith("半截键"):
        raise 边缓异常("票键类别不符：半截键不能走正常清缓通道")

    # 快路径：同票键已落票（连点/重试的幂等重放，不进闸不产生第二票）
    旧票 = c.execute("SELECT * FROM 清缓票 WHERE 票键=?", (票键,)).fetchone()
    if 旧票 is not None:
        if 旧票["票类"] == "正常" and 旧票["态"] == "成" and 旧票["环号"] == 环号:
            return _重放收据(c, 旧票)
        raise 边缓异常(
            f"票键已被占用：{票键}（{旧票['票类']}/{旧票['态']}）"
        )

    # 忙点闸：不同票键的真并发在此失败闭；同票键并发则等待持票方落票后重放
    闸管 = 抢清缓闸(环号, 票键)
    try:
        闸管.__enter__()
    except 清缓忙点:
        if 忙环票键(环号) == 票键:
            return _等待同键票(c, 环号, 票键)
        raise

    try:
        if 驻留秒:
            time.sleep(驻留秒)  # 对撞确定性缝：让败方真的撞在闸上

        旧票 = c.execute("SELECT * FROM 清缓票 WHERE 票键=?", (票键,)).fetchone()
        if 旧票 is not None:
            if 旧票["票类"] == "正常" and 旧票["态"] == "成" and 旧票["环号"] == 环号:
                return _重放收据(c, 旧票)
            raise 边缓异常(
                f"票键已被占用：{票键}（{旧票['票类']}/{旧票['态']}）"
            )

        水前 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
        前水位 = 水前["已确认序"] if 水前 else 0
        前已用 = 环["已用"]
        在环帧 = c.execute(
            "SELECT 帧号 FROM 入帧簿 WHERE 环号=? AND 态='在环' "
            "ORDER BY 序 ASC, 帧号 ASC",
            (环号,),
        ).fetchall()
        涉帧 = [r["帧号"] for r in 在环帧]
        前在环 = len(涉帧)
        ts = 现在()
        票号 = _票号(票键)

        try:
            # 动一：帧态改写（在环 → 清残，证据留在入帧簿）
            c.execute(
                "UPDATE 入帧簿 SET 态='清残' WHERE 环号=? AND 态='在环'",
                (环号,),
            )
            if 故障 == "帧改写后":
                raise 边缓异常("注入故障：帧态改写后清缓砍断")

            # 动二：环计数归零（占用侧权威，与帧册同一事务）
            c.execute("UPDATE 缓环仓 SET 已用=0 WHERE 环号=?", (环号,))
            if 故障 == "计数后":
                raise 边缓异常("注入故障：环计数归零后清缓砍断")

            # 动三：水位钉回退到清缓基线
            c.execute(
                "UPDATE 水位钉 SET 已确认序=?, 钉时=? WHERE 环号=?",
                (退到序, ts, 环号),
            )
            if 故障 == "水位后":
                raise 边缓异常("注入故障：水位回退后票未提交，整票回滚")

            # 票证落表（与三店同事务；到此仍可整体回退）
            c.execute(
                "INSERT INTO 清缓票(票号,票键,环号,票类,态,型,前在环,前已用,"
                "前水位,后水位,清残帧数,涉帧,错码,指纹,建时,结时) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    票号, 票键, 环号, "正常", "成", "正常清缓", 前在环, 前已用,
                    前水位, 退到序, 前在环, json.dumps(涉帧, ensure_ascii=False),
                    "", "", ts, ts,
                ),
            )
            c.commit()
        except Exception:
            c.rollback()
            raise

        指纹 = 摘要(样张文本(c, 环号))
        c.execute("UPDATE 清缓票 SET 指纹=? WHERE 票号=?", (指纹, 票号))
        c.commit()

        return {
            "票号": 票号,
            "票键": 票键,
            "环号": 环号,
            "票类": "正常",
            "态": "成",
            "重放": False,
            "前水位": 前水位,
            "后水位": 退到序,
            "前在环": 前在环,
            "清残帧数": 前在环,
            "指纹": 指纹,
            "错码": "",
            "核对": 核对清缓(c, 环号),
            "情览": 情览(c, 环号),
        }
    finally:
        闸管.__exit__(None, None, None)


def _等待同键票(c, 环号: str, 票键: str, 超时秒: float = 20.0) -> dict:
    """同票键并发的败方/重复方：等持票方提交后取同一票收据（幂等重放）。"""
    截止 = time.monotonic() + 超时秒
    while time.monotonic() < 截止:
        行 = c.execute(
            "SELECT * FROM 清缓票 WHERE 票键=?", (票键,)
        ).fetchone()
        if 行 is not None:
            if 行["票类"] == "正常" and 行["态"] == "成":
                return _重放收据(c, 行)
            raise 边缓异常(f"同键票状态不可重放：{行['票类']}/{行['态']}")
        time.sleep(0.02)
    raise 清缓忙点(f"同键并发等待落票超时：环={环号} 键={票键}")


def _重放收据(c, 票行) -> dict:
    return {
        "票号": 票行["票号"],
        "票键": 票行["票键"],
        "环号": 票行["环号"],
        "票类": "正常",
        "态": "成",
        "重放": True,
        "前水位": 票行["前水位"],
        "后水位": 票行["后水位"],
        "前在环": 票行["前在环"],
        "清残帧数": 票行["清残帧数"],
        "指纹": 票行["指纹"],
        "错码": "",
        "核对": 核对清缓(c, 票行["环号"]),
        "情览": 情览(c, 票行["环号"]),
    }


# ---------- 回滚半截票：整票退回清缓前 ----------

def 回滚半截票(c, 环号: str = "环-节甲", 票键: str = "") -> dict:
    """把一张未结半截票的三店改动整票退回清缓前，并把票证标记已回滚。

    - 涉帧清残 → 回到 ``在环``（按票内涉帧清单，不碰更早的合法清残）；
    - 缓环仓.已用 按帧册在环数重算（占用侧权威）；
    - 水位钉恢复到票内 ``前水位``（清缓前水位）；
    - 票态 ``半截残留`` → ``已回滚``。
    回滚本身也是一个事务，同成败。
    """
    初始化(c)
    边缓栈环(c, 环号)
    if 票键:
        票 = c.execute(
            "SELECT * FROM 清缓票 WHERE 票键=? AND 环号=?", (票键, 环号)
        ).fetchone()
        if 票 is None:
            raise 边缓异常(f"无此清缓票：{票键}")
        if 票["票类"] != "半截":
            raise 边缓异常("只能回滚半截票")
    else:
        票 = _最新票(c, 环号, "半截", "半截残留")
        if 票 is None:
            raise 边缓异常("无半截票可回滚")
    if 票["态"] == "已回滚":
        raise 边缓异常("该半截票已回滚")

    涉帧 = json.loads(票["涉帧"] or "[]")
    ts = 现在()
    try:
        if 涉帧:
            占位 = ",".join("?" for _ in 涉帧)
            c.execute(
                f"UPDATE 入帧簿 SET 态='在环' WHERE 帧号 IN ({占位}) "
                f"AND 环号=? AND 态='清残'",
                (*涉帧, 环号),
            )
        # 占用侧权威：计数以帧册在环切片为准
        在环 = 在环帧计数(c, 环号)
        c.execute("UPDATE 缓环仓 SET 已用=? WHERE 环号=?", (在环, 环号))
        # 水位整票退回清缓前
        c.execute(
            "UPDATE 水位钉 SET 已确认序=?, 钉时=? WHERE 环号=?",
            (票["前水位"], ts, 环号),
        )
        c.execute(
            "UPDATE 清缓票 SET 态='已回滚', 结时=? WHERE id=?",
            (ts, 票["id"]),
        )
        c.commit()
    except Exception:
        c.rollback()
        raise

    return {
        "回滚": True,
        "票号": 票["票号"],
        "票键": 票["票键"],
        "环号": 环号,
        "恢复在环": 在环,
        "恢复水位": 票["前水位"],
        "核对": 核对清缓(c, 环号),
        "情览": 情览(c, 环号),
    }
