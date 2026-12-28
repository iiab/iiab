// static/js/main.js

// Default language
const DEFAULT_LANG = "en";

// The <option> list of #lang-switch in index.html is the one list of the
// languages of this page. Ansible renders static/content/<code>.md for each
// option, so this file does not repeat the list.
function supportedLangs() {
  const select = document.getElementById("lang-switch");
  if (!select) return [DEFAULT_LANG];
  return Array.from(select.options).map((o) => o.value);
}

// Languages that are written from right to left
const RTL_LANGS = ["ar", "fa"];

// Browser codes that have a different code on this page
// (Norwegian Bokmal and Nynorsk use the Norwegian page)
const LANG_ALIASES = { nb: "no", nn: "no" };

// The page code for a browser language tag such as "nb-NO" or "pt-BR".
// Use all of the first part: "kok-IN" (Konkani) is not "ko" (Korean).
function pageLang(tag) {
  const base = (tag || "").split("-")[0].toLowerCase();
  return LANG_ALIASES[base] || base;
}

// Load markdown file for a given language, with fallback to DEFAULT_LANG
async function loadMarkdown(lang) {
  let targetLang = supportedLangs().includes(lang) ? lang : DEFAULT_LANG;
  let path = `static/content/${targetLang}.md`;

  try {
    const res = await fetch(path);
    if (res.ok) {
      return await res.text();
    }
    console.warn(`Markdown not found for '${targetLang}', falling back to default.`);
  } catch (err) {
    console.error(`Error loading markdown for '${targetLang}':`, err);
  }

  // Fallback to default language file
  if (targetLang !== DEFAULT_LANG) {
    try {
      const fallbackRes = await fetch(`static/content/${DEFAULT_LANG}.md`);
      if (fallbackRes.ok) {
        return await fallbackRes.text();
      }
    } catch (fallbackErr) {
      console.error("Error loading fallback markdown:", fallbackErr);
    }
  }

  // Last resort content if everything fails
  return "# Content not available\n\nPlease try again later.";
}

// Render markdown for a given language into #content
async function renderContent(lang) {
  if (!supportedLangs().includes(lang)) lang = DEFAULT_LANG;
  const md = await loadMarkdown(lang);
  const html = marked.parse(md); // 'marked' is provided by marked.min.js
  const contentEl = document.getElementById("content");
  if (contentEl) {
    contentEl.innerHTML = html;
  }

  // Tell the browser (fonts, screen readers) and the layout the language
  document.documentElement.lang = lang;
  document.documentElement.dir = RTL_LANGS.includes(lang) ? "rtl" : "ltr";

  // Keep the selector in sync with the actual language used
  const select = document.getElementById("lang-switch");
  if (select) {
    select.value = lang;
  }
}

// Setup language selector behavior
function setupLangSwitch() {
  const select = document.getElementById("lang-switch");
  if (!select) return;

  select.addEventListener("change", async (ev) => {
    const lang = ev.target.value || DEFAULT_LANG;
    try {
      // Remember language choice
      window.localStorage.setItem("minisite_lang", lang);
    } catch (e) {
      // Ignore storage errors (private mode, etc.)
    }
    await renderContent(lang);
  });
}

// Decide initial language (stored preference > browser > default)
function detectInitialLanguage() {
  const langs = supportedLangs();

  try {
    const stored = window.localStorage.getItem("minisite_lang");
    if (stored && langs.includes(stored)) {
      return stored;
    }
  } catch (e) {
    // Ignore
  }

  const browserLang = pageLang(navigator.language);
  return langs.includes(browserLang) ? browserLang : DEFAULT_LANG;
}

// Init
document.addEventListener("DOMContentLoaded", async () => {
  setupLangSwitch();
  const initialLang = detectInitialLanguage();
  await renderContent(initialLang);
});
