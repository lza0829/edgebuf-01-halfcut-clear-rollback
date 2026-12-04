import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const 环表 = ["环-节甲", "环-节乙"];

// 缓情屏：清空徽与水位列分列；所有数字直取后端 /api/情览 与 /api/缓核对，
// 前端不做任何计数加减（在环徽与核证在环帧同源于后端同一计数函数）。
export default function 缓情屏() {
  const [环号, set环号] = useState("环-节甲");
  const [情, set情] = useState(null);
  const [核, set核] = useState(null);
  const [错, set错] = useState("");
  const [在飞, set在飞] = useState(false);
  const 飞ref = useRef(false);

  const 刷 = async (环 = 环号) => {
    const q = `?环号=${encodeURIComponent(环)}`;
    try {
      const [情览, 核对] = await Promise.all([
        api(`/api/情览${q}`),
        api(`/api/缓核对${q}`),
      ]);
      set情(情览);
      set核(核对);
      set错("");
    } catch (e) {
      set错(e.message);
    }
  };

  useEffect(() => {
    刷(环号);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [环号]);

  const 跑 = async (path, body) => {
    if (飞ref.current) return; // 连点防护：飞行中的点击直接丢弃，不重复出票
    飞ref.current = true;
    set在飞(true);
    set错("");
    try {
      const r = await api(path, {
        method: "POST",
        body: JSON.stringify(body || {}),
      });
      if (r && r.情览) set情(r.情览);
      await 刷(环号);
    } catch (e) {
      set错(e.message);
      await 刷(环号);
    } finally {
      飞ref.current = false;
      set在飞(false);
    }
  };

  const 清空徽态 = 情?.清空徽?.态 ?? "";

  return (
    <div className="卡">
      <h2>缓情屏</h2>
      <div className="行">
        <label className="环选">
          环号
          <select value={环号} onChange={(e) => set环号(e.target.value)} disabled={在飞}>
            {环表.map((h) => <option key={h} value={h}>{h}</option>)}
          </select>
        </label>
        <button className="次" onClick={() => 跑("/api/清场归零", {})} disabled={在飞}>清场归零</button>
        <button className="珀" onClick={() => 跑("/api/灌一撮帧", { 条数: 3, 环号 })} disabled={在飞}>灌一撮帧</button>
        <button className="清缓钮" onClick={() => 跑("/api/清缓", {
          环号,
          票键: `页面清缓-${环号}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
        })} disabled={在飞}>
          {在飞 ? "清缓提交中…" : "正常清缓（同票齐）"}
        </button>
        <button onClick={() => 刷(环号)} disabled={在飞}>刷新</button>
      </div>
      {错 && <div className="错">{错}</div>}

      {情 && (
        <>
          <div className="清缓分列">
            <div className={`清徽 清徽-${清空徽态}`}>
              <div className="清徽文">{情.清空徽?.文 || "—"}</div>
              <div className="清徽注">清空徽 · 取自缓核对核证（非本地估算）</div>
              {情.清空徽?.错码 && (
                <div className="清徽错">错码：{情.清空徽.错码}{情.清空徽.错型 ? ` / ${情.清空徽.错型}` : ""}</div>
              )}
            </div>
            <div className="水位列">
              <div className="数列题">水位钉 · 已确认序（水位列）</div>
              <div className="水位值">{String(情.已确认序)}</div>
              <div className="数列注">悬空序 {String(情.悬空序)} · 尾序 {String(核?.尾序 ?? "—")}</div>
            </div>
          </div>

          <ul className="徽 计数徽">
            <li className={核 && 核.在环帧数 !== 情.在环帧数 ? "计数不一致" : ""}>
              <b>{String(情.在环帧数)}</b>
              <span>在环帧（屏显）</span>
            </li>
            <li>
              <b>{String(核?.在环帧数 ?? "—")}</b>
              <span>在环帧（缓核对同一计数源）</span>
            </li>
            <li>
              <b>{String(情.清残帧数)}</b>
              <span>清残帧（留证）</span>
            </li>
            <li>
              <b>{String(情.环已用)}</b>
              <span>缓环仓已用</span>
            </li>
            <li>
              <b>{String(情.环容量)}</b>
              <span>环容量</span>
            </li>
            <li>
              <b>{String(情.云落行)}</b>
              <span>云落行</span>
            </li>
            <li>
              <b>{String(情.溢弃行)}</b>
              <span>溢弃行</span>
            </li>
          </ul>

          <div className="核证条">
            核证位：
            <strong className={核?.核对位 === "通过" ? "核过" : "核脏"}>{核?.核对位 ?? "—"}</strong>
            <span className="核证项">环号 {情.环号}</span>
            <span className="核证项">环占用对齐 {String(核?.环占用对齐)}</span>
            <span className="核证项">水位未越尾 {String(核?.水位未越尾)}</span>
            <span className="核证项">半截脏 {String(核?.半截脏)}</span>
            <span className="核证项">未结半截票 {String(核?.遗留半截票数 ?? 0)}</span>
          </div>
        </>
      )}
    </div>
  );
}
