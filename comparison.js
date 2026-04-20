import { postJson } from "./api.js";
import { loadProfile, saveProfile } from "./storage.js";
import { bilingual } from "./ui.js";

const comparisonContent = document.getElementById("comparison-content");
const runWhatIfButton = document.getElementById("run-what-if");
const whatIfGrades = document.getElementById("what-if-grades");
const whatIfEnglish = document.getElementById("what-if-english");
const whatIfSubject = document.getElementById("what-if-subject");
const whatIfCampus = document.getElementById("what-if-campus");
const whatIfMode = document.getElementById("what-if-mode");
const profileSummary = document.getElementById("comparison-profile-summary");

let currentProfile = loadProfile();

function ensureSelectOption(select, value) {
  if (!value) {
    return;
  }

  const exists = Array.from(select.options).some((option) => option.value === value);
  if (!exists) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = `${value} (Current)`;
    select.prepend(option);
  }
}

function syncWhatIfControls(profile) {
  whatIfGrades.value = profile.predictedGrades;
  ensureSelectOption(whatIfEnglish, profile.englishStatus);
  ensureSelectOption(whatIfSubject, profile.targetSubject);
  ensureSelectOption(whatIfCampus, profile.campusPreference);
  ensureSelectOption(whatIfMode, profile.studyMode);
  whatIfEnglish.value = profile.englishStatus;
  whatIfSubject.value = profile.targetSubject;
  whatIfCampus.value = profile.campusPreference;
  whatIfMode.value = profile.studyMode;
}

function renderProfileSummary(profile) {
  profileSummary.innerHTML = bilingual(
    `当前基线场景：${profile.qualificationSystem} / ${profile.predictedGrades} / ${profile.englishStatus} / ${profile.campusPreference} / ${profile.studyMode} / ${profile.targetSubject}`,
    `Current baseline profile: ${profile.qualificationSystem} / ${profile.predictedGrades} / ${profile.englishStatus} / ${profile.campusPreference} / ${profile.studyMode} / ${profile.targetSubject}`
  );
}

async function normalizeCurrentProfile() {
  const data = await postJson("/api/profile/submit", currentProfile);
  currentProfile = data.profile;
  saveProfile(currentProfile);
  syncWhatIfControls(currentProfile);
  renderProfileSummary(currentProfile);
}

function renderProfileRequiredState() {
  profileSummary.innerHTML = `
    请先在输入模块提交真实学生画像。
    <span class="en-sub">Submit a real student profile in the planner first.</span>
  `;
  comparisonContent.className = "comparison-content empty-state";
  comparisonContent.innerHTML = `
    当前没有可用于对比的基线画像。
    <span class="en-sub">There is no saved baseline profile for comparison yet.</span>
    <div class="empty-action-row">
      <a class="secondary-button" href="planner.html">进入输入模块<span class="en-sub">Open Planner</span></a>
    </div>
  `;
  runWhatIfButton.disabled = true;
}

function renderComparison(data) {
  const diffs = data.diffs || data.route_changes || [];
  comparisonContent.className = "comparison-content";
  comparisonContent.innerHTML = diffs
    .map(
      (route) => `
        <div class="comparison-row">
          <div>
            <div class="comparison-route">${bilingual(route.titleCn, route.titleEn)}</div>
            <div class="comparison-delta">${bilingual(`基础场景：${route.baselineLabel.cn} -> 对比场景：${route.scenarioLabel.cn}`, `Baseline: ${route.baselineLabel.en} -> Scenario: ${route.scenarioLabel.en}`)}</div>
          </div>
          <div class="${route.trend.tone}">${bilingual(route.trend.cn, route.trend.en)}</div>
        </div>
      `
    )
    .join("");
}

runWhatIfButton.addEventListener("click", async () => {
  const modifiedProfile = {
    ...currentProfile,
    predictedGrades: whatIfGrades.value.trim() || currentProfile.predictedGrades,
    englishStatus: whatIfEnglish.value,
    targetSubject: whatIfSubject.value,
    campusPreference: whatIfCampus.value,
    studyMode: whatIfMode.value,
  };

  comparisonContent.className = "comparison-content empty-state";
  comparisonContent.innerHTML = "正在运行场景对比。<span class=\"en-sub\">Running scenario comparison.</span>";

  try {
    const data = await postJson("/api/compare", {
      currentProfile,
      modifiedProfile,
    });
    renderComparison(data);
  } catch (error) {
    comparisonContent.className = "comparison-content empty-state";
    comparisonContent.innerHTML = bilingual("场景对比失败。", error.message);
  }
});

if (currentProfile) {
  normalizeCurrentProfile().catch((error) => {
    comparisonContent.className = "comparison-content empty-state";
    comparisonContent.innerHTML = bilingual("初始化失败，请检查后端服务。", error.message);
  });
} else {
  renderProfileRequiredState();
}
