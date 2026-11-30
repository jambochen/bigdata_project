import { createRoot } from "react-dom/client";
import AgentPanel from "./AgentPanel";
import "./style.css";

createRoot(document.getElementById("root")!).render(<main>
  <h1>EMI 師資證據與問卷助理</h1>
  <p>先看歷史授課證據，再獨立檢查自陳接受程度、承接意願與所需支援。兩者不合併成適任分數。</p>
  <AgentPanel />
</main>);
