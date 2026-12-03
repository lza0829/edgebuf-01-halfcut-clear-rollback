import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import 缓情屏 from "./pages/缓情屏.jsx";
import 边节点 from "./pages/边节点.jsx";
import 入帧簿 from "./pages/入帧簿.jsx";
import 缓环仓 from "./pages/缓环仓.jsx";
import 水位钉 from "./pages/水位钉.jsx";
import 溢弃策 from "./pages/溢弃策.jsx";
import 补传轨 from "./pages/补传轨.jsx";
import 缓核对 from "./pages/缓核对.jsx";

const 链 = [
  ["/", "缓情屏"],
  ["/边节点", "边节点"],
  ["/入帧簿", "入帧簿"],
  ["/缓环仓", "缓环仓"],
  ["/水位钉", "水位钉"],
  ["/溢弃策", "溢弃策"],
  ["/补传轨", "补传轨"],
  ["/缓核对", "缓核对"],
];

export default function App() {
  return (
    <div className="壳">
      <header className="顶轨">
        <div className="牌">
          <div className="英标">Edgebuf</div>
          <div className="中标">边缓</div>
        </div>
        <nav className="横导">
          {链.map(([to, l]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "亮" : "")}>
              {l}
            </NavLink>
          ))}
        </nav>
        <div className="轨脚">IoT · :7800</div>
      </header>
      <section className="英雄">
        <h1>边缓</h1>
        <p>上行帧进缓环；水位钉确认；满环按溢策；补传窗冲云落；缓核对同票。</p>
      </section>
      <main className="主">
        <Routes>
          <Route path="/" element={<缓情屏 />} />
          <Route path="/边节点" element={<边节点 />} />
          <Route path="/入帧簿" element={<入帧簿 />} />
          <Route path="/缓环仓" element={<缓环仓 />} />
          <Route path="/水位钉" element={<水位钉 />} />
          <Route path="/溢弃策" element={<溢弃策 />} />
          <Route path="/补传轨" element={<补传轨 />} />
          <Route path="/缓核对" element={<缓核对 />} />
        </Routes>
      </main>
    </div>
  );
}
