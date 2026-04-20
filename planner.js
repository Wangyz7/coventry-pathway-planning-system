import { postJson } from "./api.js";
import { clearProfile, loadProfile, saveProfile } from "./storage.js";

const form = document.getElementById("student-form");
const formMessage = document.getElementById("form-message");
const clearProfileButton = document.getElementById("clear-profile");

function populateForm(profile) {
  Object.entries(profile).forEach(([key, value]) => {
    if (form.elements[key]) {
      form.elements[key].value = value;
    }
  });
}

function getProfileFromForm() {
  const formData = new FormData(form);
  return Object.fromEntries(formData.entries());
}

clearProfileButton.addEventListener("click", () => {
  clearProfile();
  form.reset();
  formMessage.innerHTML = "已清空本地保存的学生画像。<span class=\"en-sub\">The saved student profile has been cleared.</span>";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const profile = getProfileFromForm();
  formMessage.innerHTML = "正在校验并保存学生画像。<span class=\"en-sub\">Validating and saving the student profile.</span>";

  try {
    const data = await postJson("/api/profile/submit", profile);
    saveProfile(data.profile);
    formMessage.innerHTML = "学生画像已通过校验，正在跳转到输出模块。<span class=\"en-sub\">Profile validated. Redirecting to the output module.</span>";
    window.location.href = "results.html";
  } catch (error) {
    formMessage.innerHTML = `保存失败：${error.message}<span class="en-sub">Save failed: ${error.message}</span>`;
  }
});

const existingProfile = loadProfile();
if (existingProfile) {
  populateForm(existingProfile);
}
