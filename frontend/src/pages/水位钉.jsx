import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 水位钉() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷 = () => api("/api/列表/水位钉").then(setRows).catch((e) => set错(e.message));
  useEffect(() => { 刷(); }, []);
  const 钉 = async () => {
    set错("");
    try {
      await api("/api/钉确认水位", { method: "POST", body: "{}" });
      刷();
    } catch (e) { set错(e.message); }
  };
  const cols = rows[0] ? Object.keys(rows[0]) : [];
  return (
    <div className="卡">
      <h2>水位钉</h2>
      <div className="行">
        <button className="珀" onClick={钉}>钉确认水位</button>
        <button className="次" onClick={刷}>刷新</button>
      </div>
      {错 && <div className="错">{错}</div>}
      <table>
        <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{cols.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
