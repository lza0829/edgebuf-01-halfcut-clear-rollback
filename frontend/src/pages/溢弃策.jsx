import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 溢弃策() {
  const [策, set策] = useState([]);
  const [账, set账] = useState([]);
  const [错, set错] = useState("");
  const 刷 = async () => {
    set策(await api("/api/列表/溢弃策"));
    set账(await api("/api/列表/溢弃账"));
  };
  useEffect(() => { 刷().catch((e) => set错(e.message)); }, []);
  const 改 = async (策略) => {
    set错("");
    try {
      await api("/api/改溢策", { method: "POST", body: JSON.stringify({ 策略 }) });
      await 刷();
    } catch (e) { set错(e.message); }
  };
  const 压 = async () => {
    set错("");
    try {
      await api("/api/压满溢弃", { method: "POST", body: "{}" });
      await 刷();
    } catch (e) { set错(e.message); }
  };
  const cols = 账[0] ? Object.keys(账[0]) : [];
  return (
    <div className="卡">
      <h2>溢弃策</h2>
      <div className="行">
        <button onClick={() => 改("拒新")}>策略·拒新</button>
        <button onClick={() => 改("丢旧")}>策略·丢旧</button>
        <button className="珀" onClick={压}>压满溢弃</button>
        <button className="次" onClick={() => 刷().catch((e) => set错(e.message))}>刷新</button>
      </div>
      {错 && <div className="错">{错}</div>}
      <p>当前：{策.map((r) => `${r.环号}=${r.策略}`).join(" · ") || "无"}</p>
      <table>
        <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {账.map((r, i) => (
            <tr key={i}>{cols.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
