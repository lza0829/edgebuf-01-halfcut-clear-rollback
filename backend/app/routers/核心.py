from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接
from app.modules import 边缓栈
from app.modules import 半截清缓回滚 as 清缓

api = APIRouter()


class 灌入体(BaseModel):
    条数: int = Field(default=3, ge=1, le=16)
    环号: str = "环-节甲"


class 水位体(BaseModel):
    环号: str = "环-节甲"
    到序: int | None = None


class 溢策体(BaseModel):
    策略: str
    环号: str = "环-节甲"


class 窗体(BaseModel):
    环号: str = "环-节甲"
    窗号: str = ""


class 清缓体(BaseModel):
    环号: str = "环-节甲"
    票键: str = ""
    退到序: int = 0


class 半截体(BaseModel):
    环号: str = "环-节甲"
    型: str = "帧清水位未退"
    票键: str = ""


def _run(fn, *a, **k):
    c = 连接()
    try:
        return fn(c, *a, **k)
    except 边缓栈.边缓异常 as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    finally:
        c.close()


@api.get("/api/情览")
def 情览(环号: str = "环-节甲"):
    return _run(清缓.情览, 环号)


@api.post("/api/清场归零")
def 清场归零():
    return _run(边缓栈.清场归零)


@api.post("/api/灌一撮帧")
def 灌一撮帧(body: 灌入体):
    return _run(边缓栈.灌一撮帧, body.条数, body.环号)


@api.post("/api/钉确认水位")
def 钉确认水位(body: 水位体):
    return _run(边缓栈.钉确认水位, body.环号, body.到序)


@api.post("/api/改溢策")
def 改溢策(body: 溢策体):
    return _run(边缓栈.改溢策, body.策略, body.环号)


@api.post("/api/压满溢弃")
def 压满溢弃(body: 窗体):
    return _run(边缓栈.压满溢弃, body.环号)


@api.post("/api/开补传窗")
def 开补传窗(body: 窗体):
    return _run(边缓栈.开补传窗, body.环号)


@api.post("/api/冲补一截")
def 冲补一截(body: 窗体):
    return _run(边缓栈.冲补一截, body.窗号, body.环号)


@api.post("/api/清缓")
def 清缓提交(body: 清缓体):
    """正常清缓同票：帧态改写 + 环计数归零 + 水位回退，同成败。"""
    return _run(清缓.正常清缓, body.环号, body.票键, body.退到序)


@api.post("/api/半截清缓")
def 半截清缓(body: 半截体):
    """造半截清残现场（三种型），落半截证并由缓核对直接判错。"""
    return _run(清缓.造半截清残, body.环号, body.型, body.票键)


@api.post("/api/回滚半截票")
def 回滚半截票(body: 清缓体):
    """把未结半截票整票退回清缓前水位与帧态。"""
    return _run(清缓.回滚半截票, body.环号, body.票键)


@api.get("/api/缓核对")
def 缓核对(环号: str = "环-节甲"):
    return _run(清缓.核对清缓, 环号)


@api.get("/api/列表/{name}")
def 列表(name: str):
    return _run(边缓栈.列表, name)
