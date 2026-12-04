import React, { useEffect, useState } from "react";
import { api } from "../api.js";

const 环表 = ["环-节甲", "环-节乙"];
const 半截型 = [
  ["帧清水位未退", "A 帧清水位不回"],
  ["水位回帧仍在", "B 水位回帧仍在"],
  ["清残水位假降", "C 清残水位假降"],
];

export default function 缓核对() {
  const [环号, set环号] = useState("环-节甲");
  const [型, set型] = useState("帧清水位未退");
  const [k, setK] = useState(null);
  const [错, set错] = useState("");
  const [在飞, set在飞] = useState(false);

  const 刷 = async (环 = 环号) => {
    try {
      setK(await api(`/api/缓核对?环号=${encodeURIComponent(环)}`));
      set错("");
    } catch (e) {
      set错(e.message);
    }
  };

  useEffect(() => { 刷(环号); }, [环号]); // eslint-disable-line react-hooks/exhaustive-deps

  const 跑 = async (path, body) => {
    set错("");
    set在飞(true);
    try {
      await api(path, { method: "POST", body: JSON.stringify(body || {}) });
      await 刷(环号);
    } catch (e) {
      set错(e.message);
      await 刷(环号);
    } finally {
      set在飞(false);
    }
  };

  return (
    <div className="卡">
      <h2>缓核对</h2>
      <div className="行">
        <label className="环选">
          环号
          <select value={环号} onChange={(e) => set环号(e.target.value)} disabled={在飞}>
            {环表.map((h) => <option key={h} value={h}>{h}</option>)}
          </select>
        </label>
        <label className="环选">
          半截型
          <select value={型} onChange={(e) => set型(e.target.value)} disabled={在飞}>
            {半截型.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </label>
        <button className="珀" onClick={() => 刷(环号)} disabled={在飞}>再核一次</button>
        <button className="次" onClick={() => 跑("/api/半截清缓", { 环号, 型 })} disabled={在飞}>
          造半截清残
        </button>
        <button className="清缓钮" onClick={() => 跑("/api/回滚半截票", { 环号 })} disabled={在飞}>
          回滚半截票
        </button>
      </div>
      {错 && <div className="错">{错}</div>}
      {k && (
        <>
          <ul className="徽">
            <li><b className={k.核对位 === "通过" ? "核过字" : "核脏字"}>{k.核对位}</b><span>核对位</span></li>
            <li><b>{k.环号}</b><span>环号</span></li>
            <li><b className={k.错码 ? "核脏字" : "核过字"}>{k.错码 || "无"}</b><span>错码 · 半截清缓</span></li>
            <li><b>{k.错型 || "—"}</b><span>错型</span></li>
            <li><b>{String(k.在环帧数)}</b><span>在环帧数</span></li>
            <li><b>{String(k.清残帧数)}</b><span>清残帧数</span></li>
            <li><b>{String(k.已确认序)}</b><span>已确认序（水位钉）</span></li>
            <li><b>{String(k.仓已用)}</b><span>缓环仓已用</span></li>
            <li><b>{String(k.尾序)}</b><span>尾序</span></li>
            <li><b>{String(k.环占用对齐)}</b><span>环占用对齐</span></li>
            <li><b>{String(k.水位未越尾)}</b><span>水位未越尾</span></li>
            <li><b>{String(k.半截脏)}</b><span>半截脏</span></li>
            <li><b>{String(k.遗留半截票数 ?? 0)}</b><span>未结半截票</span></li>
            <li><b>{k.云落行}</b><span>云落行</span></li>
          </ul>
          <p className="核对说明">
            核对按环号切片同读入帧簿、缓环仓、水位钉；在环帧数与缓情屏在环徽同为后端计数源。
            出现「半截清缓」错码时禁止对外报清缓成功，须「回滚半截票」整票退回清缓前水位。
          </p>
        </>
      )}
    </div>
  );
}
