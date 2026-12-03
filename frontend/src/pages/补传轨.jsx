import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 补传轨() {
  const [窗, set窗] = useState([]);
  const [云, set云] = useState([]);
  const [错, set错] = useState("");
  const 刷 = async () => {
    set窗(await api("/api/列表/补传轨"));
    set云(await api("/api/列表/云落册"));
  };
  useEffect(() => { 刷().catch((e) => set错(e.message)); }, []);
  const 跑 = async (path) => {
    set错("");
    try {
      await api(path, { method: "POST", body: "{}" });
      await 刷();
    } catch (e) { set错(e.message); }
  };
  const colsW = 窗[0] ? Object.keys(窗[0]) : [];
  const colsC = 云[0] ? Object.keys(云[0]) : [];
  return (
    <div className="卡">
      <h2>补传轨</h2>
      <div className="行">
        <button className="珀" onClick={() => 跑("/api/开补传窗")}>开补传窗</button>
        <button onClick={() => 跑("/api/冲补一截")}>冲补一截</button>
        <button className="次" onClick={() => 刷().catch((e) => set错(e.message))}>刷新</button>
      </div>
      {错 && <div className="错">{错}</div>}
      <h2>窗</h2>
      <table>
        <thead><tr>{colsW.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {窗.map((r, i) => (
            <tr key={i}>{colsW.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <h2>云落册</h2>
      <table>
        <thead><tr>{colsC.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {云.map((r, i) => (
            <tr key={i}>{colsC.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
