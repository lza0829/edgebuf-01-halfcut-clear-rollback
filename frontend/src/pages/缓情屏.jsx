import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 缓情屏() {
  const [情, set情] = useState(null);
  const [错, set错] = useState("");
  const 刷 = () => api("/api/情览").then(set情).catch((e) => set错(e.message));
  useEffect(() => { 刷(); }, []);
  const 跑 = async (path, body) => {
    set错("");
    try {
      const r = await api(path, { method: "POST", body: body ? JSON.stringify(body) : "{}" });
      set情(r.情览 || (await api("/api/情览")));
    } catch (e) { set错(e.message); }
  };
  return (
    <div className="卡">
      <h2>缓情屏</h2>
      <div className="行">
        <button className="次" onClick={() => 跑("/api/清场归零")}>清场归零</button>
        <button className="珀" onClick={() => 跑("/api/灌一撮帧", { 条数: 3 })}>灌一撮帧</button>
        <button onClick={刷}>刷新</button>
      </div>
      {错 && <div className="错">{错}</div>}
      {情 && (
        <ul className="徽">
          {Object.entries(情).map(([k, v]) => (
            <li key={k}><b>{String(v)}</b><span>{k}</span></li>
          ))}
        </ul>
      )}
    </div>
  );
}
