#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清缓料袋十六进制对拍：按环号回翻 clear_ok/clear_torn 料袋，重放后字节级比对。

用法：/tmp/eb-venv/bin/python scripts/清缓料袋对拍.py
退出码 0 = 全部样张与当前实现重放一致（不漂）；1 = 有漂移或缺料。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.modules.半截清缓回滚 import (  # noqa: E402
    确定性预置,
    造半截清残,
    正常清缓,
    样张文本,
)

FIX = ROOT / "fixtures"


def 内存库() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    return c


def 对拍正例(袋目录: Path) -> list[str]:
    料单 = json.loads((袋目录 / "料单.json").read_text(encoding="utf-8"))
    问题 = []
    c = 内存库()
    try:
        确定性预置(c, 料单["环号"], 料单["节点号"],
                  帧数=料单["帧数"], 前水位=料单["前水位"])
        正常清缓(c, 料单["环号"], 票键=料单["票键"], 退到序=料单.get("退到序", 0))
        实测 = 样张文本(c, 料单["环号"]).encode("utf-8").hex()
        袋样 = (袋目录 / 料单["样张"]).read_text(encoding="utf-8").strip()
        if 实测 != 袋样:
            问题.append(f"{袋目录.name}/{料单['样张']} 十六进制漂移")
    finally:
        c.close()
    return 问题


def 对拍半截(袋目录: Path) -> list[str]:
    料单 = json.loads((袋目录 / "料单.json").read_text(encoding="utf-8"))
    问题 = []
    for 场景 in 料单["场景"]:
        c = 内存库()
        try:
            确定性预置(c, 料单["环号"], 料单["节点号"],
                      帧数=料单["帧数"], 前水位=料单["前水位"])
            if 场景["动作"] == "半截":
                造半截清残(c, 料单["环号"], 型=场景["型"], 票键=场景["票键"])
            else:
                for 步 in 场景["序列"]:
                    if 步["动作"] == "半截":
                        造半截清残(c, 料单["环号"], 型=步["型"], 票键=步["票键"])
                    else:
                        正常清缓(c, 料单["环号"], 票键=步["票键"],
                                退到序=步.get("退到序", 0))
            实测 = 样张文本(c, 料单["环号"]).encode("utf-8").hex()
            样文件 = 袋目录 / 场景["样张"]
            if not 样文件.exists():
                问题.append(f"{袋目录.name}/{场景['名']} 缺样张 {场景['样张']}")
                continue
            袋样 = 样文件.read_text(encoding="utf-8").strip()
            if 实测 != 袋样:
                问题.append(f"{袋目录.name}/{场景['名']} 十六进制漂移")
        finally:
            c.close()
    return 问题


def main() -> int:
    问题: list[str] = []
    计数 = 0
    for 根名, 函数 in (("clear_ok", 对拍正例), ("clear_torn", 对拍半截)):
        根 = FIX / 根名
        if not 根.is_dir():
            问题.append(f"缺料袋目录：{根}")
            continue
        for 袋目录 in sorted(p for p in 根.iterdir() if p.is_dir()):
            计数 += 1
            问题.extend(函数(袋目录))
            print(f"[对拍] {根名}/{袋目录.name} 完成")
    print("=" * 60)
    if 问题:
        for q in 问题:
            print("DRIFT/缺料:", q)
        print(f"对拍失败：{len(问题)} 处问题，共 {计数} 个环袋")
        return 1
    print(f"对拍通过：{计数} 个环袋全部字节一致，未漂。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
