import { getJson, postJson } from "./api.js";
import { GraphDataBuilder, GraphInteractionController, GraphRenderer } from "./graph.js";
import { loadProfile, saveProfile } from "./storage.js";
import { bilingual, escapeHtml, safeUrl } from "./ui.js";

const graphCanvas = document.getElementById("graph-canvas");
const graphSummary = document.getElementById("graph-summary");
const detailContent = document.getElementById("detail-content");
const filterCampus = document.getElementById("filter-campus");
const filterFaculty = document.getElementById("filter-faculty");
const filterMode = document.getElementById("filter-mode");
const filterRelevant = document.getElementById("filter-relevant");
const graphZoom = document.getElementById("graph-zoom");
const qaForm = document.getElementById("qa-form");
const qaInput = document.getElementById("qa-input");
const qaAnswer = document.getElementById("qa-answer");
const qaSystemStatus = document.getElementById("qa-system-status");
const qaAnswerProvider = document.getElementById("qa-answer-provider");

let currentProfile = null;
let currentRoutes = [];
let selectedNodeId = null;
let currentGraph = { nodes: [], edges: [] };

const graphController = new GraphInteractionController(
  new GraphRenderer(graphCanvas, (nodeId) => {
    selectedNodeId = nodeId;
    graphController.setSelectedNode(nodeId);
    loadRouteDetails(nodeId);
  }),
  new GraphDataBuilder(),
  {
    campus: filterCampus,
    faculty: filterFaculty,
    mode: filterMode,
    relevant: filterRelevant,
    zoom: graphZoom,
  }
);

function statusClass(status) {
  const classes = {
    eligible: "status-eligible",
    "conditionally eligible": "status-conditional",
    "adviser review": "status-review",
    "not eligible": "status-ineligible",
    "not eligible but close": "status-close",
    "foundation available": "status-foundation",
  };
  return classes[status] || "status-eligible";
}

function statusLabel(status) {
  const labels = {
    eligible: { cn: "符合要求", en: "Eligible" },
    "conditionally eligible": { cn: "有条件符合", en: "Conditionally eligible" },
    "adviser review": { cn: "建议人工审核", en: "Adviser review" },
    "not eligible": { cn: "当前不符合", en: "Not eligible" },
    "not eligible but close": { cn: "暂不符合但接近", en: "Not eligible but close" },
    "foundation available": { cn: "可走预科路径", en: "Foundation available" },
  };
  return labels[status] || labels.eligible;
}

function renderDetails(route) {
  const label = statusLabel(route.status);
  detailContent.className = "detail-content";
  detailContent.innerHTML = `
    <div class="route-heading">
      <div>
        <h3>${bilingual(route.titleCn, route.titleEn)}</h3>
      </div>
      <span class="status-pill ${statusClass(route.status)}">${bilingual(label.cn, label.en)}</span>
    </div>

    <div class="detail-section">
      <h4>当前条件<span class="en-sub">Current conditions</span></h4>
      ${
        route.gapList.length
          ? `<ul class="detail-list">${route.gapList.map((item, index) => `<li>${bilingual(item, route.gapListEn[index] || "")}</li>`).join("")}</ul>`
          : "<p>当前条件已满足。<span class=\"en-sub\">Current conditions are met.</span></p>"
      }
    </div>

    <div class="detail-section">
      <h4>要求清单<span class="en-sub">Requirement List</span></h4>
      <ul class="detail-list">
        ${route.requirements.map((item, index) => `<li>${bilingual(item, route.requirementsEn[index] || "")}</li>`).join("")}
      </ul>
    </div>

    <div class="detail-section">
      <h4>官网链接<span class="en-sub">Official links</span></h4>
      <ul class="citation-list">
        ${(route.evidence || [])
          .map(
            (item, index) =>
              `<li><a href="${safeUrl(item.url)}" target="_blank" rel="noreferrer">${bilingual(item.cn, `${item.en} [E${index + 1}]`)}</a></li>`
          )
          .join("")}
      </ul>
    </div>
  `;
}

function renderQaEmptyState(messageCn, messageEn) {
  qaAnswer.className = "qa-answer empty-state";
  qaAnswer.innerHTML = `${escapeHtml(messageCn)}<span class="en-sub">${escapeHtml(messageEn)}</span>`;
}

function renderQaSystemStatus(health) {
  if (!health?.llm) {
    qaSystemStatus.innerHTML = "AI 状态：无法读取<span class=\"en-sub\">AI status: Unavailable</span>";
    return;
  }
  if (health.llm.ready && health.llm.provider === "openai") {
    qaSystemStatus.innerHTML = `AI 状态：OpenAI 已连接<span class="en-sub">AI status: OpenAI connected (${escapeHtml(health.llm.model || "model")})</span>`;
    return;
  }
  if (health.llm.configured) {
    qaSystemStatus.innerHTML = `AI 状态：已配置但不可用<span class="en-sub">AI status: Configured but unavailable (${escapeHtml(health.llm.error || "error")})</span>`;
    return;
  }
  qaSystemStatus.innerHTML = "AI 状态：未配置<span class=\"en-sub\">AI status: Not configured</span>";
}

function renderQaAnswerProvider(provider = "") {
  const normalized = String(provider || "").toLowerCase();
  if (!normalized) {
    qaAnswerProvider.innerHTML = "当前回答来源：未提问<span class=\"en-sub\">Current answer provider: No answer yet</span>";
    return;
  }
  if (normalized === "openai") {
    qaAnswerProvider.innerHTML = "当前回答来源：OpenAI<span class=\"en-sub\">Current answer provider: OpenAI</span>";
    return;
  }
  if (normalized === "guardrail") {
    qaAnswerProvider.innerHTML = "当前回答来源：规则保护回退<span class=\"en-sub\">Current answer provider: Guardrail fallback</span>";
    return;
  }
  qaAnswerProvider.innerHTML = "当前回答来源：本地模板<span class=\"en-sub\">Current answer provider: Local template</span>";
}

function formatQaSources(chunks = []) {
  const seen = new Set();
  const items = [];
  chunks.forEach((chunk) => {
    const title = chunk.sourceTitle || chunk.cn || chunk.en || chunk.id || "Source";
    const key = `${chunk.url || chunk.sourceUrl}|${chunk.requirementType}|${chunk.chunkId || title}`;
    if (seen.has(key)) {
      return;
    }
    seen.add(key);
    items.push({
      title,
      url: chunk.url || chunk.sourceUrl || "",
      requirementType: chunk.requirementType || "",
    });
  });
  return items.slice(0, 4);
}

function renderQaResult(data) {
  const answerCn = data.answer?.cn || data.summary?.cn || "";
  const answerEn = data.answer?.en || data.summary?.en || "";
  const sources = formatQaSources(data.retrieval?.chunks || []);
  renderQaAnswerProvider(data.retrieval?.provider || data.guardrail?.provider || "");
  const sourceMarkup = sources.length
    ? `
      <div class="detail-section">
        <h4>参考来源<span class="en-sub">Reference Sources</span></h4>
        <ul class="citation-list">
          ${sources
            .map(
              (item) =>
                `<li><a href="${safeUrl(item.url)}" target="_blank" rel="noreferrer">${escapeHtml(item.title)}</a></li>`
            )
            .join("")}
        </ul>
      </div>
    `
    : "";

  qaAnswer.className = "qa-answer";
  qaAnswer.innerHTML = `
    <p>${bilingual(answerCn, answerEn)}</p>
    ${sourceMarkup}
  `;
}

async function loadRouteDetails(routeId) {
  if (!currentProfile) {
    return;
  }
  detailContent.className = "detail-content empty-state";
  detailContent.innerHTML = "正在加载路径详情。<span class=\"en-sub\">Loading route details.</span>";

  try {
    const data = await postJson("/api/routes/details", { profile: currentProfile, routeId });
    renderDetails(data.route);
    renderQaAnswerProvider("");
    renderQaEmptyState("已切换到当前路径，可继续提问。", "Route updated. You can continue asking about this route.");
  } catch (error) {
    detailContent.className = "detail-content empty-state";
    detailContent.innerHTML = bilingual("详情加载失败。", error.message);
  }
}

function renderSummary(summary) {
  graphSummary.innerHTML = bilingual(summary.cn, summary.en);
}

function renderProfileRequiredState() {
  currentProfile = null;
  currentRoutes = [];
  currentGraph = { nodes: [], edges: [] };
  graphSummary.innerHTML = `
    请先完成输入模块，再查看路径分析结果。
    <span class="en-sub">Complete the planner first before viewing pathway results.</span>
  `;
  graphCanvas.innerHTML = `
    <div class="graph-empty-state">
      <p>当前还没有可分析的学生画像。<span class="en-sub">There is no saved student profile to analyse yet.</span></p>
      <a class="secondary-button" href="planner.html">进入输入模块<span class="en-sub">Open Planner</span></a>
    </div>
  `;
  detailContent.className = "detail-content empty-state";
  detailContent.innerHTML = `
    请先在输入模块提交真实学生画像，再查看路径详情。
    <span class="en-sub">Submit a real student profile in the planner before viewing route details.</span>
  `;
  renderQaAnswerProvider("");
  renderQaEmptyState("请先提交学生画像后再使用问答。", "Submit a student profile before using AI Q&A.");
}

function selectRecommendedRoute(result) {
  return result.recommendedRouteId || "main-route";
}

async function generatePathways(profile) {
  const normalized = await postJson("/api/profile/submit", profile);
  const result = await postJson("/api/pathways/generate", { profile: normalized.profile });
  currentProfile = result.profile;
  saveProfile(result.profile);
  currentRoutes = result.routes;
  currentGraph = result.graph;
  selectedNodeId = selectRecommendedRoute(result);

  renderSummary(result.summary);
  graphController.setGraph(result.graph, selectedNodeId);
  await loadRouteDetails(selectedNodeId);
  renderQaEmptyState("请输入问题并开始提问。", "Enter a question to start asking.");
}

qaForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = qaInput.value.trim();
  if (!currentProfile) {
    renderQaEmptyState("请先提交学生画像。", "Submit a student profile first.");
    return;
  }
  if (!selectedNodeId || selectedNodeId === "profile" || selectedNodeId === "screening") {
    renderQaEmptyState("请先选择一条路径后再提问。", "Choose a route before asking a question.");
    return;
  }
  if (!question) {
    renderQaEmptyState("请输入一个具体问题。", "Enter a specific question.");
    return;
  }

  renderQaAnswerProvider("");
  qaAnswer.className = "qa-answer empty-state";
  qaAnswer.innerHTML = "正在生成回答。<span class=\"en-sub\">Generating answer.</span>";

  try {
    const data = await postJson("/api/qa", {
      profile: currentProfile,
      routeId: selectedNodeId,
      question,
    });
    renderQaResult(data);
  } catch (error) {
    renderQaEmptyState("问答加载失败。", error.message);
  }
});

const savedProfile = loadProfile();
getJson("/api/health")
  .then((health) => renderQaSystemStatus(health))
  .catch(() => {
    qaSystemStatus.innerHTML = "AI 状态：无法连接后端<span class=\"en-sub\">AI status: Backend unavailable</span>";
  });

if (savedProfile) {
  generatePathways(savedProfile).catch((error) => {
    graphSummary.innerHTML = bilingual("路径初始化失败。", error.message);
    detailContent.className = "detail-content empty-state";
    detailContent.innerHTML = bilingual("初始化失败，请检查后端服务。", error.message);
    renderQaEmptyState("问答模块初始化失败。", error.message);
  });
} else {
  renderProfileRequiredState();
}
