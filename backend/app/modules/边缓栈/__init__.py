"""边侧遥测缓冲主链。"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

默认容量 = 8


class 边缓异常(Exception):
    pass


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 新号(前缀: str) -> str:
    return f"{前缀}-{uuid.uuid4().hex[:10]}"


def 摘要(文本: str) -> str:
    return hashlib.sha256(文本.encode("utf-8")).hexdigest()[:16]


def 初始化(c) -> None:
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 边节点 (
  节点号 TEXT PRIMARY KEY,
  名 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '在线',
  入册时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 缓环仓 (
  环号 TEXT PRIMARY KEY,
  节点号 TEXT NOT NULL,
  容量 INTEGER NOT NULL,
  已用 INTEGER NOT NULL DEFAULT 0,
  头序 INTEGER NOT NULL DEFAULT 0,
  尾序 INTEGER NOT NULL DEFAULT 0,
  建时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 入帧簿 (
  帧号 TEXT PRIMARY KEY,
  节点号 TEXT NOT NULL,
  环号 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  载荷摘要 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '在环',
  入时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 水位钉 (
  环号 TEXT PRIMARY KEY,
  已确认序 INTEGER NOT NULL DEFAULT 0,
  悬空序 INTEGER NOT NULL DEFAULT 0,
  钉时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 溢弃策 (
  环号 TEXT PRIMARY KEY,
  策略 TEXT NOT NULL DEFAULT '拒新',
  改时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 溢弃账 (
  账号 TEXT PRIMARY KEY,
  环号 TEXT NOT NULL,
  帧号 TEXT NOT NULL,
  因 TEXT NOT NULL,
  记时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 补传轨 (
  窗号 TEXT PRIMARY KEY,
  环号 TEXT NOT NULL,
  起序 INTEGER NOT NULL,
  止序 INTEGER NOT NULL,
  态 TEXT NOT NULL DEFAULT '开',
  开时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 云落册 (
  落号 TEXT PRIMARY KEY,
  帧号 TEXT NOT NULL,
  环号 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  云摘要 TEXT NOT NULL,
  落时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  说明 TEXT NOT NULL DEFAULT '',
  态 TEXT NOT NULL DEFAULT '空'
);
"""
    )


def 清场归零(c) -> dict:
    初始化(c)
    try:
        from app.modules import 半截清缓回滚 as 清缓回滚
        清缓回滚.初始化(c)
        票表 = "清缓票"
    except Exception:
        票表 = None
    表们 = ("云落册", "补传轨", "溢弃账", "溢弃策", "水位钉", "入帧簿", "缓环仓", "边节点")
    if 票表:
        表们 = (票表,) + 表们
    for t in 表们:
        c.execute(f"DELETE FROM {t}")
    ts = 现在()
    c.execute(
        "INSERT INTO 边节点(节点号,名,态,入册时) VALUES(?,?,?,?)",
        ("节甲", "边缘柜甲", "在线", ts),
    )
    c.execute(
        "INSERT INTO 边节点(节点号,名,态,入册时) VALUES(?,?,?,?)",
        ("节乙", "边缘柜乙", "离线", ts),
    )
    环号 = "环-节甲"
    c.execute(
        "INSERT INTO 缓环仓(环号,节点号,容量,已用,头序,尾序,建时) VALUES(?,?,?,?,?,?,?)",
        (环号, "节甲", 默认容量, 0, 0, 0, ts),
    )
    c.execute(
        "INSERT INTO 水位钉(环号,已确认序,悬空序,钉时) VALUES(?,?,?,?)",
        (环号, 0, 0, ts),
    )
    c.execute(
        "INSERT INTO 溢弃策(环号,策略,改时) VALUES(?,?,?)",
        (环号, "拒新", ts),
    )
    c.commit()
    return 情览(c)


def 情览(c) -> dict:
    环 = c.execute("SELECT * FROM 缓环仓 WHERE 环号='环-节甲'").fetchone()
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号='环-节甲'").fetchone()
    return {
        "节点数": c.execute("SELECT COUNT(*) FROM 边节点").fetchone()[0],
        "在线数": c.execute("SELECT COUNT(*) FROM 边节点 WHERE 态='在线'").fetchone()[0],
        "环已用": 环["已用"] if 环 else 0,
        "环容量": 环["容量"] if 环 else 0,
        "已确认序": 水["已确认序"] if 水 else 0,
        "悬空序": 水["悬空序"] if 水 else 0,
        "在环帧": c.execute("SELECT COUNT(*) FROM 入帧簿 WHERE 态='在环'").fetchone()[0],
        "溢弃行": c.execute("SELECT COUNT(*) FROM 溢弃账").fetchone()[0],
        "补传窗": c.execute("SELECT COUNT(*) FROM 补传轨 WHERE 态='开'").fetchone()[0],
        "云落行": c.execute("SELECT COUNT(*) FROM 云落册").fetchone()[0],
    }


def _环(c, 环号: str = "环-节甲"):
    环 = c.execute("SELECT * FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
    if not 环:
        raise 边缓异常("缓环不存在")
    return 环


def 灌一撮帧(c, 条数: int = 3, 环号: str = "环-节甲") -> dict:
    环 = _环(c, 环号)
    节 = c.execute("SELECT * FROM 边节点 WHERE 节点号=?", (环["节点号"],)).fetchone()
    if not 节 or 节["态"] != "在线":
        raise 边缓异常("离线拒入帧")
    策 = c.execute("SELECT * FROM 溢弃策 WHERE 环号=?", (环号,)).fetchone()
    策略 = 策["策略"] if 策 else "拒新"
    写入 = []
    for i in range(max(1, min(条数, 16))):
        环 = _环(c, 环号)
        if 环["已用"] >= 环["容量"]:
            if 策略 == "拒新":
                raise 边缓异常("满环拒新闸")
            # 丢旧：丢掉头序最早在环帧
            旧 = c.execute(
                "SELECT * FROM 入帧簿 WHERE 环号=? AND 态='在环' ORDER BY 序 ASC LIMIT 1",
                (环号,),
            ).fetchone()
            if not 旧:
                raise 边缓异常("满环无旧可丢")
            c.execute("UPDATE 入帧簿 SET 态='溢弃' WHERE 帧号=?", (旧["帧号"],))
            账号 = 新号("溢")
            c.execute(
                "INSERT INTO 溢弃账(账号,环号,帧号,因,记时) VALUES(?,?,?,?,?)",
                (账号, 环号, 旧["帧号"], "丢旧腾位", 现在()),
            )
            新头 = 环["头序"] + 1
            c.execute(
                "UPDATE 缓环仓 SET 已用=已用-1, 头序=? WHERE 环号=?",
                (新头, 环号),
            )
            环 = _环(c, 环号)
        序 = 环["尾序"] + 1
        帧号 = 新号("帧")
        载荷 = f"{环['节点号']}:{序}:{uuid.uuid4().hex[:8]}"
        ts = 现在()
        c.execute(
            "INSERT INTO 入帧簿(帧号,节点号,环号,序,载荷摘要,态,入时) VALUES(?,?,?,?,?,?,?)",
            (帧号, 环["节点号"], 环号, 序, 摘要(载荷), "在环", ts),
        )
        c.execute(
            "UPDATE 缓环仓 SET 已用=已用+1, 尾序=? WHERE 环号=?",
            (序, 环号),
        )
        c.execute(
            "UPDATE 水位钉 SET 悬空序=?, 钉时=? WHERE 环号=?",
            (序, ts, 环号),
        )
        写入.append({"帧号": 帧号, "序": 序})
    c.commit()
    return {"写入": 写入, "情览": 情览(c)}


def 钉确认水位(c, 环号: str = "环-节甲", 到序: int | None = None) -> dict:
    环 = _环(c, 环号)
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
    if not 水:
        raise 边缓异常("无水位钉")
    if 到序 is None:
        到序 = 环["尾序"]
    if 到序 < 水["已确认序"]:
        raise 边缓异常("水位不可回退")
    if 到序 > 环["尾序"]:
        raise 边缓异常("确认序超过尾序")
    c.execute(
        "UPDATE 水位钉 SET 已确认序=?, 钉时=? WHERE 环号=?",
        (到序, 现在(), 环号),
    )
    c.commit()
    return {"已确认序": 到序, "情览": 情览(c)}


def 改溢策(c, 策略: str, 环号: str = "环-节甲") -> dict:
    if 策略 not in ("拒新", "丢旧"):
        raise 边缓异常("未知溢策")
    _环(c, 环号)
    c.execute(
        "INSERT INTO 溢弃策(环号,策略,改时) VALUES(?,?,?) "
        "ON CONFLICT(环号) DO UPDATE SET 策略=excluded.策略, 改时=excluded.改时",
        (环号, 策略, 现在()),
    )
    c.commit()
    return {"策略": 策略, "情览": 情览(c)}


def 压满溢弃(c, 环号: str = "环-节甲") -> dict:
    环 = _环(c, 环号)
    策 = c.execute("SELECT * FROM 溢弃策 WHERE 环号=?", (环号,)).fetchone()
    策略 = 策["策略"] if 策 else "拒新"
    目标 = 环["容量"] + 1
    还需 = max(0, 目标 - 环["已用"])
    if 还需 == 0:
        还需 = 1
    if 策略 == "拒新" and 环["已用"] >= 环["容量"]:
        # 刻意再灌一条以触发拒
        try:
            return 灌一撮帧(c, 1, 环号)
        except 边缓异常 as e:
            return {"ok": False, "错码": str(e), "情览": 情览(c)}
    return 灌一撮帧(c, 还需, 环号)


def 开补传窗(c, 环号: str = "环-节甲") -> dict:
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
    环 = _环(c, 环号)
    if not 水:
        raise 边缓异常("无水位钉")
    起 = 水["已确认序"] + 1
    止 = 环["尾序"]
    if 起 > 止:
        raise 边缓异常("无可补传段")
    开 = c.execute(
        "SELECT * FROM 补传轨 WHERE 环号=? AND 态='开'", (环号,)
    ).fetchone()
    if 开:
        raise 边缓异常("已有开窗")
    窗号 = 新号("窗")
    c.execute(
        "INSERT INTO 补传轨(窗号,环号,起序,止序,态,开时) VALUES(?,?,?,?,?,?)",
        (窗号, 环号, 起, 止, "开", 现在()),
    )
    c.commit()
    return {"窗号": 窗号, "起序": 起, "止序": 止, "情览": 情览(c)}


def 冲补一截(c, 窗号: str = "", 环号: str = "环-节甲") -> dict:
    if 窗号:
        窗 = c.execute("SELECT * FROM 补传轨 WHERE 窗号=?", (窗号,)).fetchone()
    else:
        窗 = c.execute(
            "SELECT * FROM 补传轨 WHERE 环号=? AND 态='开' ORDER BY 开时 DESC LIMIT 1",
            (环号,),
        ).fetchone()
    if not 窗:
        raise 边缓异常("无开窗")
    if 窗["态"] != "开":
        raise 边缓异常("窗已收")
    帧们 = c.execute(
        "SELECT * FROM 入帧簿 WHERE 环号=? AND 态='在环' AND 序>=? AND 序<=? ORDER BY 序",
        (窗["环号"], 窗["起序"], 窗["止序"]),
    ).fetchall()
    落 = []
    ts = 现在()
    for f in 帧们:
        已 = c.execute("SELECT 1 FROM 云落册 WHERE 帧号=?", (f["帧号"],)).fetchone()
        if 已:
            continue
        落号 = 新号("落")
        c.execute(
            "INSERT INTO 云落册(落号,帧号,环号,序,云摘要,落时) VALUES(?,?,?,?,?,?)",
            (落号, f["帧号"], f["环号"], f["序"], f["载荷摘要"], ts),
        )
        c.execute("UPDATE 入帧簿 SET 态='已落' WHERE 帧号=?", (f["帧号"],))
        落.append(落号)
    if 落:
        最大 = max(f["序"] for f in 帧们) if 帧们 else 窗["止序"]
        c.execute(
            "UPDATE 水位钉 SET 已确认序=?, 钉时=? WHERE 环号=?",
            (最大, ts, 窗["环号"]),
        )
        # 腾环：已落帧不占已用
        已用 = c.execute(
            "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 态='在环'",
            (窗["环号"],),
        ).fetchone()[0]
        c.execute("UPDATE 缓环仓 SET 已用=? WHERE 环号=?", (已用, 窗["环号"]))
    c.execute("UPDATE 补传轨 SET 态='收' WHERE 窗号=?", (窗["窗号"],))
    c.commit()
    return {"窗号": 窗["窗号"], "落数": len(落), "情览": 情览(c)}


def 半截清缓(c, 环号: str = "环-节甲") -> dict:
    """故意半截：清在环帧后不改水位，便于邻题补回滚。底座给出可观测半截态。"""
    环 = _环(c, 环号)
    水前 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
    c.execute("UPDATE 入帧簿 SET 态='清残' WHERE 环号=? AND 态='在环'", (环号,))
    c.execute("UPDATE 缓环仓 SET 已用=0 WHERE 环号=?", (环号,))
    # 故意不改水位钉 → 半截
    c.commit()
    return {
        "半截": True,
        "环已用": 0,
        "水位仍确认": 水前["已确认序"] if 水前 else 0,
        "情览": 情览(c),
    }


def 缓核对(c, 环号: str = "环-节甲") -> dict:
    环 = _环(c, 环号)
    水 = c.execute("SELECT * FROM 水位钉 WHERE 环号=?", (环号,)).fetchone()
    在环 = c.execute(
        "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 态='在环'", (环号,)
    ).fetchone()[0]
    云落 = c.execute(
        "SELECT COUNT(*) FROM 云落册 WHERE 环号=?", (环号,)
    ).fetchone()[0]
    位通 = 环["已用"] == 在环
    水通 = 水 is not None and 水["已确认序"] <= 环["尾序"]
    云通 = 云落 >= 0
    半截脏 = (
        在环 == 0
        and 水 is not None
        and 水["已确认序"] > 0
        and 环["已用"] == 0
        and c.execute(
            "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 态='清残'", (环号,)
        ).fetchone()[0]
        > 0
        and c.execute(
            "SELECT COUNT(*) FROM 云落册 WHERE 环号=?", (环号,)
        ).fetchone()[0]
        == 0
    )
    ok = 位通 and 水通 and 云通 and not 半截脏
    return {
        "核对位": "通过" if ok else "未过",
        "环占用对齐": 位通,
        "水位未越尾": 水通,
        "半截脏": 半截脏,
        "云落行": 云落,
        "情览": 情览(c),
    }


def 列表(c, 表: str) -> list[dict]:
    允许 = {
        "边节点",
        "入帧簿",
        "缓环仓",
        "水位钉",
        "溢弃策",
        "溢弃账",
        "补传轨",
        "云落册",
        "清缓票",
        "空桩",
    }
    if 表 not in 允许:
        raise 边缓异常("未知表")
    rows = c.execute(f"SELECT * FROM {表}").fetchall()
    return [dict(r) for r in rows]
