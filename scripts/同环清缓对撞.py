#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同环清缓对撞：真双线程抢同环清缓，验证“失败闭、败方空手”。

与“连点两次”的区别（本脚本同时演示）：
- 对撞段：两个真线程、两个不同票键、Barrier 同时放行 → 一个成票，
  另一个必须吃 ``同环清缓对撞/清缓忙点拒``，且票表中败方一行不写（空手）；
- 连点段：同一票键顺序重复提交 → 第二次起幂等重放同一票，不产生第二票，
  更不会被当成双线程对撞。

用法：
    /tmp/eb-venv/bin/python scripts/同环清缓对撞.py
退出码 0 表示对撞行为全部符合预期；1 表示实现违规（见报告）。
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.modules import 边缓栈  # noqa: E402
from app.modules.半截清缓回滚 import (  # noqa: E402
    初始化 as 清缓初始化,
    确定性预置,
    正常清缓,
    核对清缓,
    样张十六进制,
)
from app.modules.清缓忙点拒 import 清缓忙点  # noqa: E402


def 开库(路径: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(路径), timeout=10.0)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout = 10000")
    return c


def 对撞(环号: str, 节点号: str, 帧数: int, 驻留秒: float):
    工作目录 = Path(tempfile.mkdtemp(prefix="edgebuf-同环对撞-"))
    库路径 = 工作目录 / "对撞.db"
    c0 = 开库(库路径)
    边缓栈.初始化(c0)
    清缓初始化(c0)
    确定性预置(c0, 环号, 节点号, 帧数=帧数, 前水位=2)
    c0.close()

    闸 = threading.Barrier(2)
    盒: list[dict] = []
    盒护 = threading.Lock()

    def 工人(名: str, 票键: str):
        cc = 开库(库路径)
        记 = {
            "名": 名,
            "票键": 票键,
            "线程名": threading.current_thread().name,
            "线程号": threading.get_ident(),
        }
        try:
            闸.wait(timeout=10)  # 真双线程同时放行（不是顺序调用冒充）
            t0 = time.perf_counter()
            try:
                r = 正常清缓(cc, 环号, 票键=票键, 驻留秒=驻留秒)
                记.update(
                    果="胜", 票号=r["票号"], 重放=r["重放"],
                    耗时秒=round(time.perf_counter() - t0, 4),
                )
            except 清缓忙点 as e:
                记.update(
                    果="败", 错码=getattr(e, "错码", "同环清缓对撞"),
                    信息=str(e), 耗时秒=round(time.perf_counter() - t0, 4),
                )
            except Exception as e:  # noqa: BLE001
                记.update(果="异", 信息=repr(e),
                          耗时秒=round(time.perf_counter() - t0, 4))
        finally:
            cc.close()
        with 盒护:
            盒.append(记)

    t甲 = threading.Thread(target=工人, args=("对撞甲线", "清缓键-对撞-甲"),
                           name="真双线程-甲")
    t乙 = threading.Thread(target=工人, args=("对撞乙线", "清缓键-对撞-乙"),
                           name="真双线程-乙")
    起 = time.perf_counter()
    t甲.start()
    t乙.start()
    t甲.join(timeout=20)
    t乙.join(timeout=20)
    总耗时 = round(time.perf_counter() - 起, 4)
    assert not t甲.is_alive() and not t乙.is_alive(), "对撞线程超时"

    c = 开库(库路径)
    try:
        票行 = [
            dict(r) for r in c.execute(
                "SELECT 票键,票类,态,票号 FROM 清缓票 WHERE 环号=? ORDER BY id",
                (环号,),
            )
        ]
        核 = 核对清缓(c, 环号)
        指纹 = 样张十六进制(c, 环号)
        连点键 = 票行[0]["票键"] if 票行 else ""
        # 连点对照：用胜方同键顺序再点两次 → 幂等重放，不增票
        连点 = []
        if 连点键:
            for _ in range(2):
                r = 正常清缓(c, 环号, 票键=连点键)
                连点.append({"重放": r["重放"], "票号": r["票号"]})
        票计数 = {
            r["票键"]: c.execute(
                "SELECT COUNT(*) FROM 清缓票 WHERE 票键=?", (r["票键"],)
            ).fetchone()[0]
            for r in 票行
        }
    finally:
        c.close()

    胜 = [x for x in 盒 if x["果"] == "胜"]
    败 = [x for x in 盒 if x["果"] == "败"]
    异 = [x for x in 盒 if x["果"] == "异"]
    败键 = 败[0]["票键"] if 败 else ""
    败方票数 = 票计数.get(败键, 0) if 败键 else 0
    胜键 = 胜[0]["票键"] if 胜 else ""
    胜方票数 = 票计数.get(胜键, 0) if 胜键 else 0
    连点增票 = bool(连点) and all(x["重放"] for x in 连点) and 胜方票数 == 1

    检查 = {
        "两条真线程": len({x["线程号"] for x in 盒}) == 2,
        "一胜": len(胜) == 1,
        "一败": len(败) == 1,
        "无异常": len(异) == 0,
        "败方错码闭合": bool(败) and ("对撞" in 败[0].get("错码", "") or "忙点" in 败[0].get("错码", "") or "对撞" in 败[0].get("信息", "")),
        "败方空手_无票行": 败方票数 == 0,
        "胜方成票唯一": len(胜) == 1 and 胜方票数 == 1 and 票行 and 票行[0]["态"] == "成",
        "终态三店齐": (
            核["核对位"] == "通过" and 核["错码"] == ""
            and 核["在环帧数"] == 0 and 核["清残帧数"] == 帧数
            and 核["仓已用"] == 0 and 核["已确认序"] == 0
        ),
        "连点同键幂等重放": 连点增票,
    }
    报告 = {
        "环号": 环号,
        "库路径": str(库路径),
        "对撞总耗时秒": 总耗时,
        "驻留秒": 驻留秒,
        "线程记录": 盒,
        "票表": 票行,
        "票键计数": 票计数,
        "终态核对": {k: 核[k] for k in (
            "核对位", "错码", "错型", "在环帧数", "清残帧数", "仓已用", "已确认序")},
        "样张指纹(sha256前16由样张hex长度)": 指纹[:64] + "...",
        "连点对照": 连点,
        "检查": 检查,
        "全部通过": all(检查.values()),
    }
    return 报告


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="同环清缓真双线程对撞")
    ap.add_argument("--环号", default="环-节甲")
    ap.add_argument("--节点号", default="节甲")
    ap.add_argument("--帧数", type=int, default=5)
    ap.add_argument("--驻留秒", type=float, default=0.35)
    ap.add_argument("--报告路径", default="")
    args = ap.parse_args()

    print("=" * 72)
    print(f"同环清缓对撞  环={args.环号}  真双线程 + Barrier 同时放行")
    print("=" * 72)
    报告 = 对撞(args.环号, args.节点号, args.帧数, args.驻留秒)
    for 记 in 报告["线程记录"]:
        print(
            f"  [{记['名']}] 线程={记['线程名']}:{记['线程号']} "
            f"键={记['票键']} → {记['果']}"
            + (f" 错码={记.get('错码')}" if 记.get("错码") else "")
            + (f" 票号={记.get('票号')}" if 记.get("票号") else "")
            + f" 耗时={记.get('耗时秒')}s"
        )
    print("-" * 72)
    print("  票表：")
    for r in 报告["票表"]:
        print(f"    {r['票键']:<28} {r['票类']} / {r['态']} / {r['票号']}")
    print("  终态核对：", json.dumps(报告["终态核对"], ensure_ascii=False))
    print("  连点对照：", json.dumps(报告["连点对照"], ensure_ascii=False))
    print("-" * 72)
    for 项, 过 in 报告["检查"].items():
        print(f"  [{'PASS' if 过 else 'FAIL'}] {项}")
    print("=" * 72)
    print("结论：", "对撞失败闭成立，败方空手；连点幂等。" if 报告["全部通过"]
          else "对撞行为不符合预期！")

    if args.报告路径:
        Path(args.报告路径).write_text(
            json.dumps(报告, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("报告已写：", args.报告路径)
    return 0 if 报告["全部通过"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
