"""清缓忙点拒：同环清缓的忙点仲裁闸。

同一环号同一时刻只允许一张清缓票处在临界区；第二个真并发抢入者
非阻塞失败闭（错码 ``清缓忙点拒`` / ``同环清缓对撞``），且不写任何票。

连点两次走的是同一票键的幂等重放（见 ``半截清缓回滚.正常清缓``），
不经过本闸的对撞判定；本闸只裁“不同票键的真并发”。
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from app.modules.边缓栈 import 边缓异常

错码_忙点拒 = "清缓忙点拒"
错码_对撞 = "同环清缓对撞"


class 清缓忙点(边缓异常):
    """同环清缓忙点：已有一张清缓票在临界区。"""

    错码 = 错码_对撞


_闸表: dict[str, threading.Lock] = {}
_表护 = threading.Lock()
# 环号 → 正持闸的票键（供同键重复提交识别并 coalesce）
_忙环票键: dict[str, str] = {}


def 环闸(环号: str) -> threading.Lock:
    """取（必要时建）某环号的专用闸。"""
    with _表护:
        闸 = _闸表.get(环号)
        if 闸 is None:
            闸 = threading.Lock()
            _闸表[环号] = 闸
        return 闸


def 忙环票键(环号: str) -> str:
    """当前正占着该环清缓闸的票键；无则空串。"""
    with _表护:
        return _忙环票键.get(环号, "")


@contextmanager
def 抢清缓闸(环号: str, 票键: str = ""):
    """非阻塞抢同环清缓闸；抢不到立即抛 ``清缓忙点``（失败闭）。

    用法::

        with 抢清缓闸(环号, 票键):
            ...  # 同环仅此一线程在临界区

    同票键的重复并发由调用方按 ``忙环票键`` 识别后走幂等重放；
    不同票键的真并发在此直接失败闭，败方空手。
    """
    闸 = 环闸(环号)
    if not 闸.acquire(blocking=False):
        raise 清缓忙点(f"{错码_对撞}：{错码_忙点拒}（环={环号}，败方空手）")
    with _表护:
        _忙环票键[环号] = 票键
    try:
        yield 闸
    finally:
        with _表护:
            _忙环票键.pop(环号, None)
        闸.release()


def 闸在忙(环号: str) -> bool:
    """仅供观测：该环闸是否正被持有。"""
    闸 = _闸表.get(环号)
    return bool(闸 and 闸.locked())
