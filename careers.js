import { postJson } from "./api.js";
import { loadProfile, saveProfile } from "./storage.js";
import { bilingual, escapeHtml } from "./ui.js";

const profileSummary = document.getElementById("career-profile-summary");
const headline = document.getElementById("career-headline");
const rolePills = document.getElementById("career-role-pills");
const targetSubject = document.getElementById("career-target-subject");
const roles = document.getElementById("career-roles");
const industries = document.getElementById("career-industries");
const skills = document.getElementById("career-skills");
const roadmap = document.getElementById("career-roadmap");

const SUBJECT_LABELS = {
  "Computer Science": { cn: "计算机科学", en: "Computer Science" },
  "Business Analytics": { cn: "商业分析", en: "Business Analytics" },
  Engineering: { cn: "工程学", en: "Engineering" },
  "Health Sciences": { cn: "健康科学", en: "Health Sciences" },
};

function pair(value, fallbackCn = "", fallbackEn = "") {
  if (value && typeof value === "object") {
    return {
      cn: value.cn || value.titleCn || value.headlineCn || value.overviewCn || fallbackCn,
      en: value.en || value.titleEn || value.headlineEn || value.overviewEn || fallbackEn,
    };
  }
  if (typeof value === "string") {
    return { cn: value, en: value };
  }
  return { cn: fallbackCn, en: fallbackEn };
}

function pairList(items, fallbackCn, fallbackEn) {
  if (!Array.isArray(items) || !items.length) {
    return [{ cn: fallbackCn, en: fallbackEn }];
  }
  return items.map((item) => pair(item, fallbackCn, fallbackEn));
}

function mergeParallelList(cnItems, enItems, fallbackCn, fallbackEn) {
  if (!Array.isArray(cnItems) || !cnItems.length) {
    return [{ cn: fallbackCn, en: fallbackEn }];
  }
  return cnItems.map((item, index) => ({
    cn: item || fallbackCn,
    en: (Array.isArray(enItems) && enItems[index]) || fallbackEn,
  }));
}

function normalizeCareerData(data, fallbackProfile) {
  const profile = data.profile || fallbackProfile;

  return {
    profile,
    subject: data.subject || profile.targetSubject || "",
    headline: pair(data.headline, data.headlineCn || "未来就业发展将在这里显示。", data.headlineEn || "The employment outlook will appear here."),
    roles: Array.isArray(data.roles)
      ? pairList(data.roles, "岗位方向待补充", "Role directions to be added")
      : mergeParallelList(data.rolesCn, data.rolesEn, "岗位方向待补充", "Role directions to be added"),
    industries: Array.isArray(data.industries)
      ? pairList(data.industries, "行业方向待补充", "Industry directions to be added")
      : mergeParallelList(data.industriesCn, data.industriesEn, "行业方向待补充", "Industry directions to be added"),
    skills: Array.isArray(data.skills)
      ? pairList(data.skills, "核心能力待补充", "Core skills to be added")
      : mergeParallelList(data.skillsCn, data.skillsEn, "核心能力待补充", "Core skills to be added"),
    sources: Array.isArray(data.sources) ? data.sources : [],
    milestones: Array.isArray(data.milestones) ? data.milestones : [],
  };
}

function subjectPair(subject) {
  return SUBJECT_LABELS[subject] || { cn: subject || "未选择", en: subject || "Not selected" };
}

function compactCopy(text, language) {
  const raw = String(text || "").trim();
  if (!raw) {
    return "";
  }

  if (language === "cn") {
    const match = raw.match(/^(.+?[。；])/);
    return match ? match[1] : raw;
  }

  const match = raw.match(/^(.+?[.!?])(\s|$)/);
  return match ? match[1].trim() : raw;
}

function renderProfile(profile) {
  profileSummary.innerHTML = `
    <span class="career-meta-strong">${escapeHtml(
      `${profile.qualificationSystem} / ${profile.predictedGrades} / ${profile.englishStatus}`
    )}</span>
    <span class="en-sub">${escapeHtml(`${profile.campusPreference} / ${profile.studyMode} / ${profile.targetSubject}`)}</span>
  `;
}

function renderPairs(container, items) {
  container.innerHTML = items
    .map(
      (item) => `
        <li>${bilingual(item.cn, item.en)}</li>
      `
    )
    .join("");
}

function renderData(data) {
  data = normalizeCareerData(data, data.profile || loadProfile() || {});
  const subject = subjectPair(data.subject || data.profile.targetSubject);
  renderProfile(data.profile);
  targetSubject.className = "career-mode-pill career-mode-subject";
  targetSubject.innerHTML = bilingual(subject.cn, subject.en);
  headline.innerHTML = `
    <span class="career-headline-cn">${escapeHtml(data.headline.cn)}</span>
    <span class="career-headline-en">${escapeHtml(data.headline.en)}</span>
  `;

  rolePills.innerHTML = data.roles
    .slice(0, 4)
    .map((item) => `<span class="career-pill">${bilingual(item.cn, item.en)}</span>`)
    .join("");

  renderPairs(roles, data.roles);
  renderPairs(industries, data.industries);
  renderPairs(skills, data.skills);

  roadmap.innerHTML = data.milestones.length
    ? data.milestones
        .map(
          (item) => `
            <article class="roadmap-card">
              <p class="roadmap-stage">${item.stageCn}<span class="en-sub">${item.stageEn}</span></p>
              <h4>${item.titleCn}<span class="en-sub">${item.titleEn}</span></h4>
              <p>${item.bodyCn}<span class="en-sub">${item.bodyEn}</span></p>
            </article>
          `
        )
        .join("")
    : `
        <article class="roadmap-card">
          <p class="roadmap-stage">当前阶段<span class="en-sub">Current stage</span></p>
          <h4>先明确当前目标专业方向<span class="en-sub">Clarify the current target subject first</span></h4>
          <p>当前页面尚未返回完整发展路径，建议先围绕所选目标专业补充课程理解、项目经历和求职准备。<span class="en-sub">A full roadmap is not available yet, so first build subject understanding, project experience, and career preparation around the selected target subject.</span></p>
        </article>
      `;
}

async function loadCareers() {
  const baseProfile = loadProfile();
  if (!baseProfile) {
    targetSubject.className = "career-mode-pill career-mode-subject";
    targetSubject.innerHTML = bilingual("等待输入", "Waiting for profile");
    headline.innerHTML = `
      <span class="career-headline-cn">请先完成输入模块。</span>
      <span class="career-headline-en">Complete the planner first.</span>
    `;
    profileSummary.innerHTML = `
      当前没有已保存的学生画像。
      <span class="en-sub">No saved student profile is available yet.</span>
    `;
    return;
  }

  try {
    const normalized = await postJson("/api/profile/submit", baseProfile);
    saveProfile(normalized.profile);
    const data = await postJson("/api/careers", { profile: normalized.profile });
    renderData(data);
  } catch (error) {
    targetSubject.className = "career-mode-pill career-mode-subject";
    targetSubject.innerHTML = bilingual("加载失败", "Failed to load");
    headline.innerHTML = `
      <span class="career-headline-cn">页面加载失败</span>
      <span class="career-headline-en">Page failed to load</span>
    `;
    profileSummary.innerHTML = bilingual("请检查后端服务。", error.message || "Please check the backend service.");
  }
}

loadCareers();
