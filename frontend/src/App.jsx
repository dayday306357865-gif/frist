import React, { useEffect, useMemo, useState } from "react";
import { Bot, Cloud, Database, FolderTree, Puzzle, RefreshCw, Search, Send, Settings, Wrench } from "lucide-react";
import "./App.css";

const API = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

const SIDEBAR = [
  ["workspace", "智领云梯工作台", <Bot size={15} />],
  ["files", "文件库 / 图谱", <FolderTree size={15} />],
  ["mcp", "MCP 库", <Wrench size={15} />],
  ["skills", "Skill 配置库", <Puzzle size={15} />],
  ["prompts", "Prompt 管理", <Search size={15} />],
  ["models", "模型平台配置", <Settings size={15} />],
];

const FLOW_TRUNK = [
  ["input", "接收输入"],
  ["intent", "意图识别"],
  ["route", "路由决策"],
];

const FLOW_BRANCHES = [
  ["general_chat", "通用对话", [["synthesis", "快速输出"]]],
  ["bidding", "招标分析", [["doc", "文档理解/OCR"], ["retrieve", "检索增强"], ["tools", "MCP/Skill 调用"], ["synthesis", "结果生成"]]],
  ["contract_audit", "合同审查", [["doc", "合同解析"], ["retrieve", "条款检索"], ["tools", "审计工具"], ["synthesis", "审查结论"]]],
];

const FLOW_KEYS = Array.from(new Set([
  ...FLOW_TRUNK.map(([k]) => k),
  ...FLOW_BRANCHES.flatMap(([, , nodes]) => nodes.map(([k]) => k)),
]));

const FLOW_RESET = Object.fromEntries(FLOW_KEYS.map((k) => [k, "pending"]));
const ARTIFACTS_RESET = { plan: null, retrieval: null, traces: [], charts: [], final: null };

function App() {
  const [view, setView] = useState("workspace");
  const [tab, setTab] = useState("logs");
  const [busy, setBusy] = useState(false);

  const [logs, setLogs] = useState(["系统已就绪"]);
  const [flow, setFlow] = useState(FLOW_RESET);
  const [meta, setMeta] = useState({ run: "", intent: "", route: "", status: "idle" });

  const [query, setQuery] = useState("");
  const [chatFile, setChatFile] = useState(null);
  const [activeBidId, setActiveBidId] = useState("");
  const [messages, setMessages] = useState([]);
  const [artifacts, setArtifacts] = useState(ARTIFACTS_RESET);

  const [bids, setBids] = useState([]);
  const [folderFiles, setFolderFiles] = useState([]);
  const [sqlRows, setSqlRows] = useState([]);
  const [ragRows, setRagRows] = useState([]);

  const [plugins, setPlugins] = useState([]);
  const [mcpResult, setMcpResult] = useState(null);
  const [mcpForm, setMcpForm] = useState({
    name: "book118-crawler",
    description: "抓取招标网页标题并入库",
    plugin_type: "crawler",
    config_text: '{"default_url":"https://max.book118.com/html/2024/0323/7140200065006055.shtm"}',
    enabled: true,
  });

  const [skills, setSkills] = useState([]);
  const [skillCfg, setSkillCfg] = useState([]);

  const [prompts, setPrompts] = useState([]);
  const [promptRuns, setPromptRuns] = useState([]);
  const [promptForm, setPromptForm] = useState({
    prompt_key: "bidding-default",
    scene: "bidding",
    system_prompt: "你是售前招标分析专家。",
    user_prompt_template: "用户问题: {user_query}",
    is_active: true,
  });

  const [providers, setProviders] = useState([]);
  const [providerCfgRows, setProviderCfgRows] = useState([]);
  const [routing, setRouting] = useState({ reasoning_provider: "siliconflow", reasoning_model: "", vision_provider: "siliconflow", vision_model: "" });
  const [providerForm, setProviderForm] = useState({ provider: "", base_url: "", api_key: "", reasoning_default: "", vision_default: "", enabled: true });

  const log = (m) => setLogs((x) => [`${new Date().toLocaleTimeString()} ${m}`, ...x].slice(0, 140));

  const req = async (path, method = "GET", body, isForm = false) => {
    const init = { method };
    if (body !== undefined) {
      if (isForm) init.body = body;
      else {
        init.headers = { "Content-Type": "application/json" };
        init.body = JSON.stringify(body);
      }
    }
    const r = await fetch(`${API}${path}`, init);
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  };

  const safeReq = async (path, fallback) => {
    try {
      return await req(path);
    } catch {
      return fallback;
    }
  };

  const run = async (name, fn) => {
    setBusy(true);
    log(`${name} 开始`);
    try {
      const x = await fn();
      log(`${name} 完成`);
      return x;
    } catch (e) {
      log(`${name} 失败: ${String(e).slice(0, 180)}`);
      throw e;
    } finally {
      setBusy(false);
    }
  };

  const refreshAll = async () => {
    const [bs, mcp, ds, sc, ps, pr, eng, pcr, sql, rag] = await Promise.all([
      safeReq("/api/v1/bids", []),
      safeReq("/api/v1/mcp/plugins", []),
      safeReq("/api/v1/skills/discovered", []),
      safeReq("/api/v1/skills/config", []),
      safeReq("/api/v1/prompts", []),
      safeReq("/api/v1/prompt-runs", []),
      safeReq("/api/v1/model-engines/providers", { providers: [], routing: {} }),
      safeReq("/api/v1/model-engines/provider-configs", []),
      safeReq("/api/v1/company-parameters", []),
      safeReq("/api/v1/knowledge/chunks", []),
    ]);
    setBids(bs || []);
    setPlugins(mcp || []);
    setSkills(ds || []);
    setSkillCfg(sc || []);
    setPrompts(ps || []);
    setPromptRuns(pr || []);
    setProviders(eng.providers || []);
    setRouting((x) => ({ ...x, ...(eng.routing || {}) }));
    setProviderCfgRows(pcr || []);
    setSqlRows(sql || []);
    setRagRows(rag || []);
    if (!activeBidId && bs?.length) setActiveBidId(bs[0].id);
  };

  useEffect(() => {
    run("初始化", refreshAll).catch(() => null);
  }, []);

  const modelMap = useMemo(() => {
    const m = {};
    for (const p of providers) m[p.provider] = (p.models || []).map((x) => x.id);
    return m;
  }, [providers]);

  const setNode = (node, status) => setFlow((x) => ({ ...x, [node]: status }));
  const failRunning = () => setFlow((x) => Object.fromEntries(Object.entries(x).map(([k, v]) => [k, v === "running" ? "fail" : v])));
  const chunk = (id, txt) => setMessages((x) => x.map((m) => (m.id === id ? { ...m, text: m.text + txt } : m)));
  const branchStatus = (branch, node) => {
    if (!meta.route) return "pending";
    if (meta.route !== branch) return "idle";
    return flow[node] || "pending";
  };

  const uploadChatFile = async () => {
    if (!chatFile) throw new Error("请先上传文件");
    const fd = new FormData();
    fd.append("project_name", "chat_upload");
    fd.append("customer_name", "chat_user");
    fd.append("tender_file", chatFile);
    const out = await req("/api/v1/bids", "POST", fd, true);
    setActiveBidId(out.bid_id);
    await refreshAll();
    return out.bid_id;
  };

  const watchRun = (runId, aid) => new Promise((resolve, reject) => {
    let done = false;
    const es = new EventSource(`${API}/api/v1/chat/runs/${runId}/events`);
    es.onmessage = (evt) => {
      try {
        const d = JSON.parse(evt.data);
        if (d.type === "node") setNode(d.node, d.status);
        if (d.type === "intent") {
          setMeta((x) => ({ ...x, intent: d.intent }));
          log(`意图: ${d.intent}`);
        }
        if (d.type === "route") {
          setMeta((x) => ({ ...x, route: d.route }));
          log(`路由: ${d.route}`);
        }
        if (d.type === "plan") setArtifacts((x) => ({ ...x, plan: d.plan || {} }));
        if (d.type === "retrieval_summary") setArtifacts((x) => ({ ...x, retrieval: d }));
        if (d.type === "tool_trace") setArtifacts((x) => ({ ...x, traces: d.traces || [] }));
        if (d.type === "visualization") setArtifacts((x) => ({ ...x, charts: d.charts || [] }));
        if (d.type === "message_chunk") chunk(aid, d.chunk || "");
        if (d.type === "final") setArtifacts((x) => ({ ...x, final: d.payload || {} }));
        if (d.type === "error") {
          chunk(aid, `\n\n执行异常：${d.message || "unknown"}`);
          failRunning();
        }
        if (d.type === "done") {
          done = true;
          setMeta((x) => ({ ...x, status: "done" }));
          es.close();
          resolve();
        }
      } catch {
        // ignore
      }
    };
    es.onerror = () => {
      es.close();
      if (!done) reject(new Error("event stream disconnected"));
    };
  });

  const onSend = async () => {
    const text = query.trim();
    if (!text) return;
    const uid = `u_${Date.now()}`;
    const aid = `a_${Date.now()}`;
    setMessages((x) => [...x, { id: uid, role: "user", text }, { id: aid, role: "assistant", text: "" }]);
    setQuery("");
    setFlow(FLOW_RESET);
    setArtifacts(ARTIFACTS_RESET);
    setMeta({ run: "", intent: "", route: "", status: "running" });

    setBusy(true);
    log("执行 chat/run");
    try {
      let bid = activeBidId;
      if (chatFile) bid = await uploadChatFile();
      const r = await req("/api/v1/chat/run", "POST", { user_query: text, bid_id: bid || undefined, auto_ocr: true, rag_top_k: 5 });
      setMeta((x) => ({ ...x, run: r.run_id }));
      await watchRun(r.run_id, aid);
      log("run 完成");
    } catch (e) {
      chunk(aid, `执行失败：${String(e).slice(0, 220)}`);
      failRunning();
      setMeta((x) => ({ ...x, status: "error" }));
      log(`run 失败: ${String(e).slice(0, 180)}`);
    } finally {
      setBusy(false);
    }
  };

  const uploadFolder = async () => {
    if (!folderFiles.length) throw new Error("请先选择文件夹");
    await run("上传文件夹", async () => {
      const fd = new FormData();
      fd.append("project_name", "file_library_batch");
      fd.append("customer_name", "library");
      for (const f of folderFiles) {
        fd.append("tender_files", f);
        fd.append("relative_paths", f.webkitRelativePath || f.name);
      }
      await req("/api/v1/bids/bundle", "POST", fd, true);
      await refreshAll();
    });
  };

  const seedSql = async () => {
    await run("注入结构化样例", async () => {
      const rows = [
        { domain: "presales", param_key: "elevator_model", param_value: "EZ-1600", source: "mock_seed" },
        { domain: "presales", param_key: "install_days", param_value: "45", source: "mock_seed" },
      ];
      await Promise.all(rows.map((r) => req("/api/v1/company-parameters", "POST", r)));
      await refreshAll();
    });
  };

  const seedRag = async () => {
    await run("注入非结构化样例", async () => {
      const rows = [
        { source_type: "history_contract", source_id: "seed-1", chunk_text: "往期合同建议在报价中预留3%-5%安装波动空间。", metadata: { tag: "pricing" } },
        { source_type: "law_rule", source_id: "seed-2", chunk_text: "合同应明确维保响应SLA与违约处罚。", metadata: { tag: "compliance" } },
      ];
      await Promise.all(rows.map((r) => req("/api/v1/knowledge/chunks", "POST", r)));
      await refreshAll();
    });
  };

  const saveMcp = async () => {
    const config = safeJson(mcpForm.config_text);
    if (config === null) throw new Error("MCP 配置 JSON 非法");
    await run("保存 MCP", async () => {
      await req("/api/v1/mcp/plugins", "POST", { ...mcpForm, config });
      await refreshAll();
    });
  };

  const toggleMcp = async (p, enabled) => {
    await run(`${enabled ? "启用" : "禁用"} MCP`, async () => {
      await req("/api/v1/mcp/plugins", "POST", { name: p.name, description: p.description || "", plugin_type: p.plugin_type, config: p.config || {}, enabled });
      await refreshAll();
    });
  };

  const runMcp = async (p) => {
    await run(`执行 ${p.name}`, async () => {
      const params = p.plugin_type === "crawler" ? { url: p.config?.default_url || "https://max.book118.com/html/2024/0323/7140200065006055.shtm" } : {};
      const out = await req(`/api/v1/mcp/plugins/${p.id}/run`, "POST", params);
      setMcpResult(out);
      await refreshAll();
    });
  };

  const toggleSkill = async (name, enabled) => {
    await run("更新 Skill", async () => {
      await req("/api/v1/skills/config", "POST", { skill_name: name, enabled, tags: ["agent"], notes: "updated in UI" });
      await refreshAll();
    });
  };

  const savePrompt = async () => {
    await run("创建 Prompt 版本", async () => {
      await req("/api/v1/prompts", "POST", promptForm);
      await refreshAll();
    });
  };

  const activatePrompt = async (id) => {
    await run("激活 Prompt", async () => {
      await req(`/api/v1/prompts/${id}/activate`, "POST", {});
      await refreshAll();
    });
  };

  const saveRouting = async () => {
    await run("保存路由", async () => {
      await req("/api/v1/model-engines/routing", "PUT", routing);
      await refreshAll();
    });
  };

  const saveProvider = async () => {
    await run("保存供应商", async () => {
      await req("/api/v1/model-engines/provider-configs", "POST", providerForm);
      await refreshAll();
    });
  };

  const deleteProvider = async (name) => {
    await run("删除供应商覆盖", async () => {
      await req(`/api/v1/model-engines/provider-configs/${name}`, "DELETE");
      await refreshAll();
    });
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><Cloud size={17} /><span>智领云梯</span></div>
        {SIDEBAR.map(([k, label, icon]) => (
          <button key={k} className={`nav-item ${view === k ? "active" : ""}`} onClick={() => setView(k)}>{icon}<span>{label}</span></button>
        ))}
        <button className="small-btn" onClick={() => run("刷新全部", refreshAll)} disabled={busy}><RefreshCw size={13} /> 刷新</button>
      </aside>

      <main className="main">
        {view === "workspace" && (
          <>
            <section className="flow">
              <div className="flow-head">
                <div><h3>实时流转图</h3><p>run: {meta.run || "-"} | intent: {meta.intent || "-"} | route: {meta.route || "-"} | status: {meta.status}</p></div>
              </div>
              <div className="flow-dac">
                <div className="flow-trunk">
                  {FLOW_TRUNK.map(([k, label], i) => (
                    <React.Fragment key={k}>
                      <div className={`flow-node ${flow[k]}`}><b>{label}</b><span>{flow[k]}</span></div>
                      {i < FLOW_TRUNK.length - 1 && <div className="flow-arrow">→</div>}
                    </React.Fragment>
                  ))}
                </div>
                <div className="flow-branches">
                  {FLOW_BRANCHES.map(([branch, branchLabel, nodes]) => (
                    <div key={branch} className={`flow-branch ${meta.route === branch ? "active" : "inactive"}`}>
                      <div className="flow-branch-title">
                        <span className="branch-route">{branch}</span>
                        <span>{branchLabel}</span>
                      </div>
                      <div className="flow-branch-row">
                        {nodes.map(([k, label], i) => {
                          const status = branchStatus(branch, k);
                          return (
                            <React.Fragment key={`${branch}_${k}_${i}`}>
                              <div className={`flow-node ${status}`}><b>{label}</b><span>{status}</span></div>
                              {i < nodes.length - 1 && <div className="flow-arrow">→</div>}
                            </React.Fragment>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            <div className="workspace">
              <section className="chat-panel">
                <header className="panel-header"><h3>智能对话</h3></header>
                <div className="chat-scroll">
                  {messages.map((m) => (
                    <div key={m.id} className={`msg ${m.role}`}><div className="msg-role">{m.role === "user" ? "你" : "助手"}</div><pre>{m.text}</pre></div>
                  ))}
                </div>
                <div className="composer">
                  <label className="upload-one">上传文件（OCR 输入）<input type="file" onChange={(e) => setChatFile(e.target.files?.[0] || null)} /></label>
                  <div className="send-row">
                    <textarea value={query} onChange={(e) => setQuery(e.target.value)} placeholder="例如：分析该招标文件并给出报价建议。" />
                    <button className="send-btn" onClick={onSend} disabled={busy}><Send size={15} /> 发送</button>
                  </div>
                </div>
              </section>

              <section className="side-panel card">
                <div className="tabs">
                  {["logs", "plan", "retrieval", "tools", "charts", "final"].map((k) => (
                    <button key={k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{k}</button>
                  ))}
                </div>
                <div className="tab-content">
                  {tab === "logs" && <pre className="log">{logs.join("\n")}</pre>}
                  {tab === "plan" && <pre className="json">{JSON.stringify(artifacts.plan || { message: "等待 plan" }, null, 2)}</pre>}
                  {tab === "retrieval" && <pre className="json">{JSON.stringify(artifacts.retrieval || { message: "等待 retrieval_summary" }, null, 2)}</pre>}
                  {tab === "tools" && <pre className="json">{JSON.stringify(artifacts.traces || [], null, 2)}</pre>}
                  {tab === "charts" && <pre className="json">{JSON.stringify(artifacts.charts || [], null, 2)}</pre>}
                  {tab === "final" && <pre className="json">{JSON.stringify(artifacts.final || { message: "等待 final" }, null, 2)}</pre>}
                </div>
              </section>
            </div>
          </>
        )}

        {view === "files" && (
          <section className="card">
            <h3>文件库 / 图谱配置</h3>
            <div className="action-row">
              <label className="upload-one">上传文件夹<input type="file" multiple directory="" webkitdirectory="" onChange={(e) => setFolderFiles(Array.from(e.target.files || []))} /></label>
              <button className="btn" onClick={uploadFolder}>入库</button>
              <button className="btn ghost" onClick={seedSql}>注入结构化样例</button>
              <button className="btn ghost" onClick={seedRag}>注入非结构化样例</button>
            </div>
            <Table headers={["Domain", "Key", "Value"]} rows={sqlRows.map((r) => [r.domain, r.param_key, r.param_value])} />
            <Table headers={["Source", "ID", "Chunk"]} rows={ragRows.map((r) => [r.source_type, r.source_id, r.chunk_text])} />
            <Table headers={["Bid", "状态", "文件"]} rows={bids.map((b) => [b.id, b.status, b.tender_file_url])} />
          </section>
        )}

        {view === "mcp" && (
          <section className="card">
            <h3>MCP 库</h3>
            <div className="form-grid">
              <input placeholder="name" value={mcpForm.name} onChange={(e) => setMcpForm((x) => ({ ...x, name: e.target.value }))} />
              <select value={mcpForm.plugin_type} onChange={(e) => setMcpForm((x) => ({ ...x, plugin_type: e.target.value }))}><option value="crawler">crawler</option><option value="http_rest">http_rest</option><option value="http_jsonrpc">http_jsonrpc</option></select>
              <input placeholder="description" value={mcpForm.description} onChange={(e) => setMcpForm((x) => ({ ...x, description: e.target.value }))} />
              <textarea value={mcpForm.config_text} onChange={(e) => setMcpForm((x) => ({ ...x, config_text: e.target.value }))} />
            </div>
            <div className="action-row"><button className="btn" onClick={saveMcp}>保存插件</button></div>
            <Table
              headers={["Name", "Type", "Enabled", "操作"]}
              rows={plugins.map((p) => [
                p.name,
                p.plugin_type,
                String(p.enabled),
                <div key={p.id} className="row-actions"><button className="mini-btn" onClick={() => runMcp(p)}>测试</button><button className="mini-btn ghost" onClick={() => toggleMcp(p, !p.enabled)}>{p.enabled ? "禁用" : "启用"}</button></div>,
              ])}
            />
            <pre className="json">{JSON.stringify(mcpResult || { message: "暂无插件返回" }, null, 2)}</pre>
          </section>
        )}

        {view === "skills" && (
          <section className="card">
            <h3>Skill 配置库</h3>
            <Table
              headers={["Skill", "Path", "Enabled", "操作"]}
              rows={skills.map((s) => {
                const cfg = skillCfg.find((x) => x.skill_name === s.skill_name);
                const en = cfg ? cfg.enabled : true;
                return [s.skill_name, s.path, String(en), <button key={s.skill_name} className="mini-btn" onClick={() => toggleSkill(s.skill_name, !en)}>{en ? "禁用" : "启用"}</button>];
              })}
            />
          </section>
        )}

        {view === "prompts" && (
          <section className="card">
            <h3>Prompt 管理</h3>
            <div className="form-grid">
              <select value={promptForm.scene} onChange={(e) => setPromptForm((x) => ({ ...x, scene: e.target.value }))}><option value="bidding">bidding</option><option value="contract_audit">contract_audit</option><option value="general_chat">general_chat</option></select>
              <input value={promptForm.prompt_key} onChange={(e) => setPromptForm((x) => ({ ...x, prompt_key: e.target.value }))} />
              <textarea value={promptForm.system_prompt} onChange={(e) => setPromptForm((x) => ({ ...x, system_prompt: e.target.value }))} />
              <textarea value={promptForm.user_prompt_template} onChange={(e) => setPromptForm((x) => ({ ...x, user_prompt_template: e.target.value }))} />
            </div>
            <button className="btn" onClick={savePrompt}>创建版本</button>
            <Table headers={["Scene", "Key", "Version", "Active", "操作"]} rows={prompts.map((p) => [p.scene, p.prompt_key, String(p.version), String(p.is_active), <button key={p.id} className="mini-btn" onClick={() => activatePrompt(p.id)}>激活</button>])} />
            <Table headers={["Scene", "PromptVersion", "Score"]} rows={promptRuns.map((r) => [r.scene, r.prompt_version_id, r.score === null ? "-" : String(r.score)])} />
          </section>
        )}

        {view === "models" && (
          <section className="card">
            <h3>模型平台配置</h3>
            <div className="form-grid two-col">
              <label>推理 Provider<select value={routing.reasoning_provider} onChange={(e) => setRouting((x) => ({ ...x, reasoning_provider: e.target.value, reasoning_model: "" }))}>{providers.map((p) => <option key={p.provider} value={p.provider}>{p.provider}</option>)}</select></label>
              <label>推理 Model<select value={routing.reasoning_model} onChange={(e) => setRouting((x) => ({ ...x, reasoning_model: e.target.value }))}><option value="">默认</option>{(modelMap[routing.reasoning_provider] || []).map((m) => <option key={m} value={m}>{m}</option>)}</select></label>
              <label>视觉 Provider<select value={routing.vision_provider} onChange={(e) => setRouting((x) => ({ ...x, vision_provider: e.target.value, vision_model: "" }))}>{providers.map((p) => <option key={p.provider} value={p.provider}>{p.provider}</option>)}</select></label>
              <label>视觉 Model<select value={routing.vision_model} onChange={(e) => setRouting((x) => ({ ...x, vision_model: e.target.value }))}><option value="">默认</option>{(modelMap[routing.vision_provider] || []).map((m) => <option key={m} value={m}>{m}</option>)}</select></label>
            </div>
            <button className="btn" onClick={saveRouting}>保存路由</button>

            <h4>供应商覆盖</h4>
            <div className="form-grid two-col">
              <input placeholder="provider" value={providerForm.provider} onChange={(e) => setProviderForm((x) => ({ ...x, provider: e.target.value }))} />
              <input placeholder="base_url" value={providerForm.base_url} onChange={(e) => setProviderForm((x) => ({ ...x, base_url: e.target.value }))} />
              <input placeholder="api_key (可留空沿用)" value={providerForm.api_key} onChange={(e) => setProviderForm((x) => ({ ...x, api_key: e.target.value }))} />
              <select value={providerForm.enabled ? "true" : "false"} onChange={(e) => setProviderForm((x) => ({ ...x, enabled: e.target.value === "true" }))}><option value="true">enabled</option><option value="false">disabled</option></select>
              <input placeholder="reasoning_default" value={providerForm.reasoning_default} onChange={(e) => setProviderForm((x) => ({ ...x, reasoning_default: e.target.value }))} />
              <input placeholder="vision_default" value={providerForm.vision_default} onChange={(e) => setProviderForm((x) => ({ ...x, vision_default: e.target.value }))} />
            </div>
            <button className="btn" onClick={saveProvider}>保存供应商</button>
            <Table
              headers={["Provider", "Enabled", "Base URL", "API Key", "操作"]}
              rows={providerCfgRows.map((p) => [
                p.provider,
                String(p.enabled),
                p.base_url || "-",
                p.has_api_key ? "已配置" : "未配置",
                <button key={p.provider} className="mini-btn ghost" onClick={() => deleteProvider(p.provider)}>删除覆盖</button>,
              ])}
            />
          </section>
        )}
      </main>
    </div>
  );
}

function safeJson(text) {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function Table({ headers, rows }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{headers.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.length === 0 ? <tr><td colSpan={headers.length}>暂无数据</td></tr> : rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

export default App;


