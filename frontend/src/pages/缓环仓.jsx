import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 缓环仓() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷 = () => api("/api/列表/缓环仓").then(setRows).catch((e) => set错(e.message));
  useEffect(() => { 刷(); }, []);
  const cols = rows[0] ? Object.keys(rows[0]) : [];
  return (
    <div className="卡">
      <h2>缓环仓</h2>
      
      <div className="行"><button className="次" onClick={刷}>刷新</button></div>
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
