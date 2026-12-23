"use strict";

const token = document.querySelector('meta[name="token"]').content;

function byId(id) {
  return document.getElementById(id);
}

const keyStatus = byId("key-status");
const ollamaStatus = byId("ollama-status");
const stateError = byId("state-error");
const keyDetails = byId("key-details");
const keySavedRow = byId("key-saved-row");
const keyForm = byId("key-form");
const keyChangeButton = byId("key-change-button");
const apiKeyInput = byId("api-key");
const keySaveButton = byId("key-save");
const keyDeleteButton = byId("key-delete");
const keyMessage = byId("key-message");
const keyError = byId("key-error");

const dropArea = byId("drop-area");
const pdfFileInput = byId("pdf-file");
const uploadProgress = byId("upload-progress");
const uploadInfo = byId("upload-info");
const uploadError = byId("upload-error");
const uploadReady = byId("upload-ready");
const uploadReadyText = byId("upload-ready-text");
const uploadReadyButton = byId("upload-ready-button");

const settingsSection = byId("step-settings");
const langSelect = byId("lang");
const titleInput = byId("title");
const authorInput = byId("author");
const epubNameInput = byId("epub-name");
const pagesInput = byId("pages");
const maxCostInput = byId("max-cost");
const ollamaWarning = byId("ollama-warning");
const startWarning = byId("start-warning");
const startWarningText = byId("start-warning-text");
const startKeyButton = byId("start-key-button");
const advancedDetails = byId("advanced-details");
const settingsError = byId("settings-error");
const startButton = byId("start-button");

const progressSection = byId("step-progress");
const progressError = byId("progress-error");

const resultSection = byId("step-result");
const downloadLink = byId("download-link");
const downloadLinkHeader = byId("download-link-header");
const reviewOpenButton = byId("review-open-button");

const reviewSection = byId("step-review");
const reviewForm = byId("review-form");
const reviewFormSummary = byId("review-form-summary");
const reviewFormSummaryText = byId("review-form-summary-text");
const reviewAgainButton = byId("review-again-button");
const reviewEmberPanel = byId("review-ember-panel");
const reviewOtherPanel = byId("review-other-panel");
const reviewMaxCostInput = byId("review-max-cost");
const reviewUploadWarning = byId("review-upload-warning");
const confirmUploadInput = byId("confirm-upload");
const reviewError = byId("review-error");
const reviewStartButton = byId("review-start-button");
const reviewKeyWarning = byId("review-key-warning");
const reviewKeyButton = byId("review-key-button");
const reviewProgressSection = byId("review-progress-section");
const reviewProgressError = byId("review-progress-error");
const reviewPromptText = byId("review-prompt");
const copyPromptButton = byId("copy-prompt-button");
const copyMessage = byId("copy-message");
const promptError = byId("prompt-error");
const reviewResult = byId("review-result");
const findingsBody = byId("findings-body");

const previousSection = byId("step-previous");
const previousDetails = byId("previous-details");
const previousCount = byId("previous-count");
const runningOther = byId("running-other");
const runningOtherText = byId("running-other-text");
const runningOtherOpen = byId("running-other-open");
const jobsList = byId("jobs-list");
const jobsEmpty = byId("jobs-empty");
const jobsError = byId("jobs-error");

const correctionCounter = byId("correction-counter");
const correctionError = byId("correction-error");
const correctionCards = byId("correction-cards");
const correctionMarksDetails = byId("correction-marks-details");
const correctionMarksSummary = byId("correction-marks-summary");
const correctionMarksCards = byId("correction-marks-cards");
const correctionWeakDetails = byId("correction-weak-details");
const correctionWeakSummary = byId("correction-weak-summary");
const correctionWeakCards = byId("correction-weak-cards");

const replaceSection = byId("step-replace");
const replaceToggle = byId("replace-toggle");
const replaceError = byId("replace-error");
const replaceAllRow = byId("replace-all-row");
const replaceAllButton = byId("replace-all-button");
const replaceSuggestions = byId("replace-suggestions");
const replaceFindInput = byId("replace-find");
const replaceNewInput = byId("replace-new");
const replaceSearchButton = byId("replace-search-button");
const replaceManualButton = byId("replace-manual-button");
const replacePreviewBox = byId("replace-preview");
const replacePreviewText = byId("replace-preview-text");
const replacePreviewPlaces = byId("replace-preview-places");
const replaceRulesSection = byId("replace-rules-section");
const replaceRules = byId("replace-rules");

const outdatedBar = byId("outdated-bar");
const outdatedText = byId("outdated-text");
const unappliedText = byId("unapplied-text");
const rebuildButton = byId("rebuild-button");
const outdatedDownloadLink = byId("outdated-download-link");
const rebuildError = byId("rebuild-error");

const estimateEls = {
  cost: byId("estimate-cost"),
  seconds: byId("estimate-seconds"),
  input: byId("estimate-input"),
  output: byId("estimate-output"),
  cache: byId("estimate-cache"),
  cached: byId("estimate-cached"),
  list: byId("estimate-list"),
  loading: byId("estimate-loading"),
  summary: byId("estimate-summary"),
  pagesInfo: byId("estimate-pages-info"),
  fresh: byId("estimate-fresh"),
  error: byId("estimate-error"),
};

const reviewEstimateEls = {
  cost: byId("review-estimate-cost"),
  seconds: byId("review-estimate-seconds"),
  input: byId("review-estimate-input"),
  output: byId("review-estimate-output"),
  cache: byId("review-estimate-cache"),
  cached: byId("review-estimate-cached"),
  list: byId("review-estimate-list"),
  loading: byId("review-estimate-loading"),
  summary: byId("review-estimate-summary"),
  pagesInfo: byId("review-estimate-pages-info"),
  fresh: byId("review-estimate-fresh"),
  error: byId("review-estimate-error"),
};

const extractRunEls = {
  bar: byId("progress-bar"),
  text: byId("progress-text"),
  status: byId("progress-status"),
  elapsed: byId("elapsed-time"),
  remaining: byId("remaining-time"),
  input: byId("token-input"),
  output: byId("token-output"),
  cache: byId("token-cache"),
  cost: byId("running-cost"),
  cancel: byId("cancel-button"),
  meter: {
    box: byId("cost-meter"),
    now: byId("cost-now"),
    estimate: byId("cost-estimate"),
    estimateItem: byId("cost-estimate-item"),
    projected: byId("cost-projected"),
    projectedItem: byId("cost-projected-item"),
    projectedMark: byId("cost-projected-mark"),
    limit: byId("cost-limit"),
    track: byId("cost-track"),
    fill: byId("cost-fill"),
    mark: byId("cost-mark"),
    note: byId("cost-note"),
  },
  error: progressError,
};

const reviewRunEls = {
  bar: byId("review-progress-bar"),
  text: byId("review-progress-text"),
  status: byId("review-progress-status"),
  elapsed: byId("review-elapsed-time"),
  remaining: byId("review-remaining-time"),
  input: byId("review-token-input"),
  output: byId("review-token-output"),
  cache: byId("review-token-cache"),
  cost: byId("review-running-cost"),
  cancel: byId("review-cancel-button"),
  meter: {
    box: byId("review-cost-meter"),
    now: byId("review-cost-now"),
    estimate: byId("review-cost-estimate"),
    estimateItem: byId("review-cost-estimate-item"),
    projected: byId("review-cost-projected"),
    projectedItem: byId("review-cost-projected-item"),
    projectedMark: byId("review-cost-projected-mark"),
    limit: byId("review-cost-limit"),
    track: byId("review-cost-track"),
    fill: byId("review-cost-fill"),
    mark: byId("review-cost-mark"),
    note: byId("review-cost-note"),
  },
  error: reviewProgressError,
};

const stepEls = {
  upload: {
    section: byId("step-upload"),
    toggle: byId("upload-toggle"),
    body: byId("step-upload-body"),
    summary: byId("upload-summary"),
  },
  settings: {
    section: settingsSection,
    toggle: byId("settings-toggle"),
    body: byId("step-settings-body"),
    summary: byId("settings-summary"),
  },
  progress: {
    section: progressSection,
    toggle: byId("progress-toggle"),
    body: byId("step-progress-body"),
    summary: byId("progress-summary"),
  },
  result: {
    section: resultSection,
    toggle: byId("result-toggle"),
    body: byId("step-result-body"),
    summary: byId("result-summary"),
  },
  review: {
    section: reviewSection,
    toggle: byId("review-toggle"),
    body: byId("step-review-body"),
    summary: byId("review-summary"),
  },
  replace: {
    section: replaceSection,
    toggle: replaceToggle,
    body: byId("step-replace-body"),
    summary: byId("replace-summary"),
  },
};

let keySaved = false;
let keyFormForcedOpen = false;
let ollamaReady = false;
let currentJobId = null;
let currentJob = null;
let starting = false;
let reviewing = false;
let pollTimer = null;
let tickTimer = null;
let pollKind = null;
let pollingJobId = null;
let pollInFlight = false;
let lastElapsedBase = null;
let lastPollAt = 0;
let estimateTimer = null;
let estimateSeq = 0;
let reviewEstimateTimer = null;
let reviewEstimateSeq = 0;
let promptLoading = false;
let promptLoaded = false;
let uploading = false;
let uploadedName = "";
let uploadedPages = 0;
let justRebuilt = false;
let rebuilding = false;
let marksRendered = false;
let bookSeq = 0;
let lastJobs = [];
let runningOtherJob = null;
let runningOtherFallback = null;
let statePollTimer = null;
const decidingCards = new Set();
let lastEstimateData = null;
let lastEstimateLocal = false;
let lastReviewEstimateData = null;
let promptRaw = "";
let keyMessageKind = null;
let limitChosen = false;
let reviewLimitChosen = false;
let limitTyped = false;
const typedSinceStop = { extract: false, review: false };
const resumeEstimates = { extract: null, review: null };
let pendingUpload = null;
let replaceList = { suggestions: [], rules: [] };
let replaceLoaded = false;
let replacePreview = null;
const replaceChoices = new Map();
let replacing = false;
let replaceSearching = false;
let replaceLoadSeq = 0;

const reportState = {
  extract: { loaded: false, loading: false, raw: null },
  review: { loaded: false, loading: false, raw: null },
};

const reportEls = {
  extract: {
    details: byId("report-details"),
    text: byId("report-text"),
    error: byId("report-error"),
  },
  review: {
    details: byId("review-report-details"),
    text: byId("review-report-text"),
    error: byId("review-report-error"),
  },
};

function tServer(text) {
  return getLang() === "en" && typeof serverTextEn === "function" ? serverTextEn(text) : text;
}

function reportTextFor(raw) {
  return getLang() === "en" && typeof reportTextEn === "function" ? reportTextEn(raw) : raw;
}

function locale() {
  return getLang() === "en" ? "en-US" : "tr-TR";
}

const errorOriginals = new Map();
let enReverse = null;

function originalOfDisplayed(text) {
  if (getLang() !== "en") {
    return text;
  }
  const dict = typeof EN !== "undefined" ? EN : window.EN;
  if (!dict) {
    return text;
  }
  if (!enReverse) {
    enReverse = {};
    for (const key of Object.keys(dict)) {
      if (!(dict[key] in enReverse)) {
        enReverse[dict[key]] = key;
      }
    }
  }
  return enReverse[text] || text;
}

function displayOriginal(text) {
  return tServer(t(text));
}

function showError(el, message) {
  if (message) {
    const original = originalOfDisplayed(String(message));
    errorOriginals.set(el, original);
    el.textContent = displayOriginal(original);
    el.hidden = false;
  } else {
    clearError(el);
  }
}

function clearError(el) {
  errorOriginals.delete(el);
  el.textContent = "";
  el.hidden = true;
}

function refreshErrors() {
  for (const entry of Array.from(errorOriginals.entries())) {
    const el = entry[0];
    if (!el.isConnected) {
      errorOriginals.delete(el);
      continue;
    }
    el.textContent = displayOriginal(entry[1]);
    el.hidden = false;
  }
}

function fmtInt(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return "0";
  }
  return Math.round(number).toLocaleString(locale());
}

function fmtCost(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return "$0.00";
  }
  if (number !== 0 && Math.abs(number) < 0.01) {
    return "$" + number.toFixed(4);
  }
  return "$" + number.toFixed(2);
}

function fmtDuration(value) {
  const totalSeconds = Math.round(Number(value));
  if (!Number.isFinite(totalSeconds) || totalSeconds < 0) {
    return t("{n} sn", { n: fmtInt(0) });
  }
  if (totalSeconds < 60) {
    return t("{n} sn", { n: fmtInt(totalSeconds) });
  }
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  if (minutes < 60) {
    return t("{m} dk {s} sn", { m: fmtInt(minutes), s: fmtInt(seconds) });
  }
  const hours = Math.floor(minutes / 60);
  const restMinutes = minutes % 60;
  return t("{h} sa {m} dk", { h: fmtInt(hours), m: fmtInt(restMinutes) });
}

function fmtApproxDuration(value) {
  const totalSeconds = Math.round(Number(value));
  if (!Number.isFinite(totalSeconds) || totalSeconds < 0) {
    return t("{n} sn", { n: fmtInt(0) });
  }
  if (totalSeconds < 60) {
    return t("{n} sn", { n: fmtInt(totalSeconds) });
  }
  const totalMinutes = Math.round(totalSeconds / 60);
  if (totalMinutes < 60) {
    return t("{m} dk", { m: fmtInt(totalMinutes) });
  }
  const hours = Math.floor(totalMinutes / 60);
  const restMinutes = totalMinutes % 60;
  return t("{h} sa {m} dk", { h: fmtInt(hours), m: fmtInt(restMinutes) });
}

function fmtRate(value) {
  if (value === null || value === undefined) {
    return "—";
  }
  let number = Number(value);
  if (!Number.isFinite(number)) {
    return "—";
  }
  if (number <= 1) {
    number = number * 100;
  }
  const formatted = number.toLocaleString(locale(), {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  return getLang() === "en" ? formatted + "%" : "%" + formatted;
}

function fmtDate(created) {
  if (created === null || created === undefined || created === "") {
    return "";
  }
  let date = null;
  if (typeof created === "number") {
    const ms = created < 1000000000000 ? created * 1000 : created;
    date = new Date(ms);
  } else {
    date = new Date(created);
  }
  if (Number.isNaN(date.getTime())) {
    return String(created);
  }
  return date.toLocaleString(locale(), {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusTr(status) {
  if (status === "running") {
    return t("çalışıyor");
  }
  if (status === "cancelling") {
    return t("durduruluyor");
  }
  if (status === "cancelled") {
    return t("durduruldu");
  }
  if (status === "failed") {
    return t("hata");
  }
  if (status === "done") {
    return t("bitti");
  }
  return status ? String(status) : "—";
}

function isActiveStatus(status) {
  return status === "running" || status === "cancelling";
}

function isTerminalStatus(status) {
  return status === "done" || status === "failed" || status === "cancelled";
}

function modeLabel(mode) {
  if (mode === "both") {
    return t("GLM-OCR + Ember");
  }
  if (mode === "ember") {
    return t("Yalnız Ember");
  }
  if (mode === "local") {
    return t("Yalnız GLM-OCR");
  }
  return mode ? String(mode) : "";
}

function langLabel(value) {
  if (value === "tr") {
    return t("Türkçe");
  }
  if (value === "en") {
    return t("İngilizce");
  }
  return value ? String(value) : "";
}

function getMode() {
  const checked = document.querySelector('input[name="mode"]:checked');
  return checked ? checked.value : "both";
}

function setMode(value) {
  const radios = document.querySelectorAll('input[name="mode"]');
  for (const radio of radios) {
    if (radio.value === value) {
      radio.checked = true;
      return;
    }
  }
}

function getReviewMode() {
  const checked = document.querySelector('input[name="review-mode"]:checked');
  return checked ? checked.value : "ember";
}

function getSample() {
  const checked = document.querySelector('input[name="sample"]:checked');
  return checked ? Number(checked.value) : 0;
}

function setBookLang(value) {
  if (value === null || value === undefined) {
    return;
  }
  const text = String(value).trim().toLowerCase();
  const folded = text.normalize("NFD").replace(/[̀-ͯ]/g, "");
  let lang = null;
  if (text === "tr" || folded.startsWith("turk")) {
    lang = "tr";
  } else if (text === "en" || folded.startsWith("ingiliz") || folded.startsWith("english")) {
    lang = "en";
  } else if (text) {
    lang = text;
  }
  if (lang) {
    const exists = Array.from(langSelect.options).some(function (option) {
      return option.value === lang;
    });
    if (exists) {
      langSelect.value = lang;
    }
  }
}

function stripEpubSuffix(name) {
  const text = String(name || "").trim();
  if (text.toLowerCase().endsWith(".epub")) {
    return text.slice(0, -5);
  }
  return text;
}

function parseOptionalCost(raw) {
  const text = String(raw || "").trim().replace(",", ".");
  if (text === "") {
    return null;
  }
  const number = Number(text);
  if (!Number.isFinite(number) || number < 0) {
    return NaN;
  }
  return number;
}

async function fetchJson(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (err) {
    throw new Error(t("Sunucuya ulaşılamıyor"));
  }
  if (!response.ok) {
    let message = t("İstek başarısız oldu.");
    try {
      const data = await response.json();
      if (data && data.error) {
        message = String(data.error);
      }
    } catch (err) {
      message = t("İstek başarısız oldu.");
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function apiGet(path) {
  return fetchJson(path, {
    method: "GET",
    headers: { "X-Token": token },
  });
}

function apiPostJson(path, body) {
  return fetchJson(path, {
    method: "POST",
    headers: {
      "X-Token": token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
}

function scrollToElement(el) {
  if (!el || typeof el.scrollIntoView !== "function") {
    return;
  }
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  try {
    el.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  } catch (err) {
    try {
      el.scrollIntoView();
    } catch (err2) {
      return;
    }
  }
}

function setStepOpen(name, open) {
  const step = stepEls[name];
  if (!step || !step.section || !step.toggle || !step.body) {
    return;
  }
  step.section.hidden = false;
  step.toggle.setAttribute("aria-expanded", open ? "true" : "false");
  step.body.hidden = !open;
  if (step.summary) {
    step.summary.hidden = open || !step.summary.textContent;
  }
}

function isStepOpen(name) {
  const step = stepEls[name];
  return Boolean(step && step.toggle && step.toggle.getAttribute("aria-expanded") === "true");
}

function openOnlyStep(name, shouldScroll) {
  for (const key of Object.keys(stepEls)) {
    const step = stepEls[key];
    if (!step.section.hidden || key === name) {
      setStepOpen(key, key === name);
    }
  }
  if (shouldScroll) {
    scrollToElement(stepEls[name].section);
  }
}

function updatePreviousVisibility() {
  previousSection.hidden = false;
  previousDetails.open = !currentJobId;
}

function stopStatePolling() {
  if (statePollTimer !== null) {
    window.clearInterval(statePollTimer);
    statePollTimer = null;
  }
}

function updateRunningOther(jobs) {
  const list = Array.isArray(jobs) ? jobs : lastJobs;
  const other = list.find(function (job) {
    return job && job.id !== currentJobId &&
      (isActiveStatus(job.extract && job.extract.status) || isActiveStatus(job.review && job.review.status));
  });
  runningOtherJob = other ? other.id : null;
  runningOtherFallback = other || null;
  if (!other) {
    runningOther.hidden = true;
    runningOtherText.textContent = "";
    stopStatePolling();
    return;
  }
  const run = isActiveStatus(other.review && other.review.status) ? other.review : other.extract;
  const title = other.title || other.name || t("İsimsiz kitap");
  runningOtherText.textContent = t("Çalışan iş: {title} · {done} / {total}", {
    title: String(title),
    done: fmtInt(run && run.done ? run.done : 0),
    total: fmtInt(run && run.total ? run.total : 0),
  });
  runningOther.hidden = false;
  if (statePollTimer === null) {
    statePollTimer = window.setInterval(function () {
      void loadState(false);
    }, 5000);
  }
}

function openKeyForm() {
  keyFormForcedOpen = true;
  updateKeyUI();
  scrollToElement(keyDetails);
  apiKeyInput.focus();
}

function updateSettingsInputsDisabled() {
  const busy = starting || isExtractActive() || isReviewActive();
  const radios = document.querySelectorAll('input[name="mode"]');
  for (const radio of radios) {
    radio.disabled = busy;
  }
  langSelect.disabled = busy;
  titleInput.disabled = busy;
  authorInput.disabled = busy;
  epubNameInput.disabled = busy;
  pagesInput.disabled = busy;
  maxCostInput.disabled = busy;
  updateReplaceButtons();
}

function isKeptResult(run) {
  return Boolean(run && run.result && (run.result_kept || run.status === "cancelled" || run.status === "failed"));
}

function runErrorText(run, fallback) {
  if (!run) {
    return fallback;
  }
  if (run.error) {
    return String(run.error);
  }
  if (run.status === "cancelled") {
    return t("durduruldu");
  }
  return fallback;
}

// The new limit of a stopped run comes from an estimate of the job itself, never of the form.
// value: undefined while it is asked for, null if there is no usable number.
function resumeEstimate(kind, job) {
  const run = job[kind];
  const key = JSON.stringify([job.id, run.cost, run.max_cost, run.elapsed]);
  if (resumeEstimates[kind] && resumeEstimates[kind].key === key) {
    return resumeEstimates[kind];
  }
  const entry = { key: key, value: undefined };
  resumeEstimates[kind] = entry;
  const request = kind === "review"
    ? apiPostJson("/api/review-estimate", { id: job.id, sample: resumeSample(run) })
    : apiPostJson("/api/estimate", { id: job.id, mode: job.mode, lang: job.lang, pages: job.pages || "" });
  request.then(function (data) {
    const value = Number(data && data.suggested_max_cost);
    return value > 0 ? value : null;
  }, function () {
    return null;
  }).then(function (value) {
    entry.value = value;
    if (resumeEstimates[kind] === entry) {
      updateResumeButtons();
    }
  });
  return entry;
}

function resumeSample(run) {
  return run.sample !== null && run.sample !== undefined ? Number(run.sample) : getSample();
}

function hadLimit(run) {
  return run.max_cost !== null && run.max_cost !== undefined;
}

// A limit typed since the run stopped wins. A job that was stopped by its limit can only go on
// with a higher one; the button names it.
function resumeLimit(kind) {
  const run = currentJob ? currentJob[kind] : null;
  if (!run) {
    return { value: null, raised: false };
  }
  if (typedSinceStop[kind]) {
    const input = kind === "review" ? reviewMaxCostInput : maxCostInput;
    return { value: parseOptionalCost(input.value), raised: true };
  }
  if (!hadLimit(run)) {
    return { value: null, raised: false };
  }
  const cost = Number(run.cost || 0);
  const limit = Number(run.max_cost);
  if (cost < limit * 0.8 && cost + 0.05 <= limit) {
    return { value: limit, raised: false };
  }
  return { value: resumeEstimate(kind, currentJob).value, raised: true };
}

function resumeLabel(limit) {
  return limit.raised && limit.value > 0 ? t("Devam et (yeni sınır {cost})", { cost: fmtCost(limit.value) }) : t("Devam et");
}

// The limit to resume with, or undefined after saying in errorEl why the run cannot start.
function limitForResume(kind, errorEl) {
  const limit = resumeLimit(kind).value;
  let problem = null;
  if (Number.isNaN(limit)) {
    problem = t("Harcama sınırını kontrol edin.");
  } else if (limit === undefined) {
    problem = t("Tahmin hazır olmadan başlanamaz; birazdan yeniden deneyin veya bir harcama sınırı yazın.");
  } else if (limit === null && hadLimit(currentJob[kind])) {
    problem = t("Yeni harcama sınırı belli değil; birazdan yeniden deneyin veya bir harcama sınırı yazın.");
    resumeEstimates[kind] = null;
    updateResumeButtons();
  }
  if (problem) {
    showError(errorEl, problem);
    return undefined;
  }
  return limit;
}

function updateResumeButtons() {
  const extract = currentJob ? currentJob.extract : null;
  const showExtract = Boolean(extract && (extract.status === "cancelled" || extract.status === "failed"));
  byId("resume-button").hidden = !showExtract;
  byId("resume-text").hidden = !showExtract;
  if (showExtract) {
    byId("resume-button").textContent = resumeLabel(resumeLimit("extract"));
  }
  const review = currentJob ? currentJob.review : null;
  const showReview = Boolean(review && (review.status === "cancelled" || review.status === "failed"));
  byId("review-resume-button").hidden = !showReview;
  byId("review-resume-text").hidden = !showReview;
  if (showReview) {
    byId("review-resume-button").textContent = resumeLabel(resumeLimit("review"));
  }
}

function refreshKeyMessage() {
  if (keyMessageKind === "saved") {
    keyMessage.textContent = t("API anahtarı kaydedildi.");
    keyMessage.hidden = false;
  } else if (keyMessageKind === "deleted") {
    keyMessage.textContent = t("API anahtarı silindi.");
    keyMessage.hidden = false;
  } else {
    keyMessage.textContent = "";
    keyMessage.hidden = true;
  }
}

function updateKeyUI() {
  keyStatus.textContent = keySaved ? t("API anahtarı kayıtlı") : t("API anahtarı kayıtlı değil");
  keyDeleteButton.hidden = !keySaved;
  const showForm = !keySaved || keyFormForcedOpen;
  keySavedRow.hidden = keySaved && !keyFormForcedOpen ? false : true;
  keyForm.hidden = !showForm;
  keyDetails.classList.toggle("key-saved", keySaved && !keyFormForcedOpen);
}

function extractPageCount(job) {
  if (job && job.page_count) {
    return Number(job.page_count) || 0;
  }
  if (!job || !job.extract) {
    return 0;
  }
  const result = job.extract.result;
  if (result && result.pages) {
    return Number(result.pages) || 0;
  }
  return Number(job.extract.total || 0) || 0;
}

function updateStepSummaries() {
  const uploadSummary = stepEls.upload.summary;
  if (uploadSummary) {
    const name = uploadedName || (currentJob && currentJob.name) || "";
    const pages = uploadedPages || extractPageCount(currentJob);
    uploadSummary.textContent = name
      ? (pages ? t("{name} · {pages} sayfa", { name: name, pages: fmtInt(pages) }) : name)
      : t("Henüz dosya seçilmedi");
  }

  const settingsSummary = stepEls.settings.summary;
  if (settingsSummary) {
    settingsSummary.textContent = t("{mode} · {lang}", { mode: modeLabel(getMode()), lang: langLabel(langSelect.value) });
  }

  const progressSummary = stepEls.progress.summary;
  if (progressSummary) {
    const run = currentJob ? currentJob.extract : null;
    if (!run) {
      progressSummary.textContent = t("Henüz başlamadı");
    } else if (run.status === "done") {
      const pages = run.result && run.result.pages ? run.result.pages : run.total || 0;
      progressSummary.textContent = t("Bitti · {pages} sayfa · {duration} · {cost}", {
        pages: fmtInt(pages),
        duration: fmtDuration(run.elapsed || 0),
        cost: fmtCost(run.cost || 0),
      });
    } else if (run.status === "failed") {
      progressSummary.textContent = t("Başarısız · {done} / {total} sayfa", { done: fmtInt(run.done || 0), total: fmtInt(run.total || 0) });
    } else if (run.status === "cancelled") {
      progressSummary.textContent = t("Durduruldu · {done} / {total} sayfa", { done: fmtInt(run.done || 0), total: fmtInt(run.total || 0) });
    } else {
      progressSummary.textContent = t("Çalışıyor · {done} / {total} sayfa", { done: fmtInt(run.done || 0), total: fmtInt(run.total || 0) });
    }
  }

  const resultSummary = stepEls.result.summary;
  if (resultSummary) {
    const run = currentJob ? currentJob.extract : null;
    resultSummary.textContent = run && run.result ? t("EPUB hazır") : t("Henüz hazır değil");
  }

  const reviewSummary = stepEls.review.summary;
  if (reviewSummary) {
    const run = currentJob ? currentJob.review : null;
    if (!run) {
      reviewSummary.textContent = t("Henüz denetlenmedi");
    } else if (run.result) {
      const findings = Array.isArray(run.result.findings) ? run.result.findings : [];
      const errors = findings.filter(function (finding) {
        return finding && finding.kind !== "mark";
      }).length;
      reviewSummary.textContent = t("{clean} / {checked} sayfa hatasız · {errors} olası hata", {
        clean: fmtInt(run.result.clean || 0),
        checked: fmtInt(run.result.checked || 0),
        errors: fmtInt(errors),
      });
    } else if (run.status === "failed") {
      reviewSummary.textContent = t("Başarısız");
    } else if (run.status === "cancelled") {
      reviewSummary.textContent = t("Durduruldu");
    } else if (isActiveStatus(run.status)) {
      reviewSummary.textContent = t("Çalışıyor · {done} / {total} sayfa", { done: fmtInt(run.done || 0), total: fmtInt(run.total || 0) });
    } else {
      reviewSummary.textContent = t("Henüz denetlenmedi");
    }
  }

  const replaceSummary = stepEls.replace.summary;
  if (replaceSummary) {
    let text = "";
    if (replaceList.suggestions.length > 0) {
      text = t("{n} öneri", { n: fmtInt(replaceList.suggestions.length) });
    } else if (replaceList.rules.length > 0) {
      text = t("{n} değiştirme etkin", { n: fmtInt(replaceList.rules.length) });
    }
    replaceSummary.textContent = text;
    replaceSummary.hidden = isStepOpen("replace") ? true : !text;
  }
}

function currentFindings() {
  if (currentJob && currentJob.review && currentJob.review.result && Array.isArray(currentJob.review.result.findings)) {
    return currentJob.review.result.findings;
  }
  return [];
}

function downloadHref() {
  return currentJobId ? "/api/download?id=" + encodeURIComponent(currentJobId) : "#";
}

function updateOutdatedBar() {
  errorOriginals.delete(rebuildError);
  rebuildError.hidden = true;
  rebuildError.textContent = "";
  const unapplied = currentJob && Array.isArray(currentJob.unapplied) ? currentJob.unapplied : [];
  if (unapplied.length > 0) {
    unappliedText.textContent = t("{n} düzeltme metinde bulunamadığı için işlenmedi: sayfa {pages}", {
      n: fmtInt(unapplied.length),
      pages: unapplied.map(function (item) { return fmtInt(item && item.page ? item.page : 0); }).join(", "),
    });
    unappliedText.hidden = false;
  } else {
    unappliedText.textContent = "";
    unappliedText.hidden = true;
  }
  if (!currentJob || !currentJob.epub_outdated) {
    if (unapplied.length > 0 || justRebuilt) {
      outdatedText.textContent = justRebuilt ? t("EPUB güncellendi") : "";
      outdatedText.hidden = !justRebuilt;
      rebuildButton.hidden = true;
      outdatedDownloadLink.href = downloadHref();
      outdatedDownloadLink.hidden = false;
      outdatedBar.hidden = false;
      return;
    }
    outdatedText.hidden = false;
    outdatedBar.hidden = true;
    return;
  }
  outdatedText.hidden = false;
  outdatedText.textContent = t("Kararlar EPUB'a işlenmedi");
  rebuildButton.hidden = false;
  if (!rebuilding) {
    rebuildButton.disabled = false;
  }
  rebuildButton.textContent = rebuilding ? t("Güncelleniyor…") : t("EPUB'ı güncelle");
  outdatedDownloadLink.hidden = true;
  outdatedBar.hidden = false;
}

function applyState(data) {
  keySaved = Boolean(data && data.key_saved);
  ollamaReady = Boolean(data && data.ollama_ready);
  ollamaStatus.textContent = ollamaReady ? t("Ollama hazır") : t("Ollama hazır değil");
  updateKeyUI();
  updateStartButton();
  updateReviewStartState();
}

async function loadState(openRunning) {
  const seq = bookSeq;
  try {
    const data = await apiGet("/api/state");
    clearError(stateError);
    applyState(data);
    const jobs = data && Array.isArray(data.jobs) ? data.jobs : [];
    lastJobs = jobs;
    renderJobs(jobs);
    updateRunningOther(jobs);
    if (openRunning && seq === bookSeq) {
      const running = jobs.find(function (job) {
        return job && (isActiveStatus(job.extract && job.extract.status) || isActiveStatus(job.review && job.review.status));
      });
      if (running) {
        openJob(running);
      }
    }
    return data;
  } catch (err) {
    showError(stateError, err.message);
    keyFormForcedOpen = true;
    updateKeyUI();
    return null;
  }
}

function jobStatus(job) {
  const review = job ? job.review : null;
  const extract = job ? job.extract : null;
  if (review && isActiveStatus(review.status)) {
    return review.status;
  }
  if (extract && isActiveStatus(extract.status)) {
    return extract.status;
  }
  if (review) {
    return review.status;
  }
  if (extract) {
    return extract.status;
  }
  return null;
}

function renderJobs(jobs) {
  previousCount.textContent = fmtInt(jobs.length);
  while (jobsList.firstChild) {
    jobsList.removeChild(jobsList.firstChild);
  }
  jobsEmpty.hidden = jobs.length > 0;
  for (const job of jobs) {
    const item = document.createElement("li");
    item.className = "job-item";

    const main = document.createElement("div");
    main.className = "job-main";

    const title = document.createElement("span");
    title.className = "job-title";
    title.textContent = (job && (job.title || job.name)) || t("İsimsiz kitap");

    const meta = document.createElement("span");
    meta.className = "job-meta";
    const parts = [];
    const dateText = job ? fmtDate(job.created) : "";
    if (dateText) {
      parts.push(dateText);
    }
    parts.push(statusTr(jobStatus(job)));
    const label = job ? modeLabel(job.mode) : "";
    if (label) {
      parts.push(label);
    }
    meta.textContent = parts.join(" · ");

    main.appendChild(title);
    main.appendChild(meta);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "button";
    button.textContent = t("Aç");
    button.addEventListener("click", function () {
      void openJobById(job.id, job);
    });

    item.appendChild(main);
    item.appendChild(button);
    jobsList.appendChild(item);
  }
}

async function openJobById(id, fallback) {
  const seq = bookSeq;
  let job = null;
  try {
    job = await apiGet("/api/job?id=" + encodeURIComponent(id));
  } catch (err) {
    if (seq !== bookSeq) {
      return;
    }
    showError(jobsError, err.message);
    if (fallback) {
      openJob(fallback, { scroll: true });
    }
    return;
  }
  if (seq !== bookSeq) {
    return;
  }
  clearError(jobsError);
  openJob(job, { scroll: true });
}

function resetReports() {
  for (const kind of ["extract", "review"]) {
    reportState[kind].loaded = false;
    reportState[kind].loading = false;
    reportState[kind].raw = null;
    reportEls[kind].text.textContent = "";
    reportEls[kind].details.open = false;
    clearError(reportEls[kind].error);
  }
}

function resetCorrections() {
  while (correctionCards.firstChild) {
    correctionCards.removeChild(correctionCards.firstChild);
  }
  while (correctionMarksCards.firstChild) {
    correctionMarksCards.removeChild(correctionMarksCards.firstChild);
  }
  correctionWeakCards.replaceChildren();
  correctionWeakDetails.open = false;
  marksRendered = false;
  correctionMarksDetails.open = false;
  correctionMarksSummary.textContent = t("Nokta ve şapka farkları ({n})", { n: fmtInt(0) });
  clearError(correctionError);
  correctionCounter.textContent = t("{looked} / {total} bakıldı", { looked: fmtInt(0), total: fmtInt(0) });
}

function reviewFormSummaryLabel() {
  const run = currentJob ? currentJob.review : null;
  const reviewer = getReviewMode() === "other" && !run ? t("Başka yapay zeka") : "Ember";
  const sample = run && run.sample !== null && run.sample !== undefined ? Number(run.sample) : getSample();
  const scope = sample === 0 ? t("Bütün sayfalar") : t("Rastgele {n} sayfa", { n: fmtInt(sample) });
  return t("{reviewer} · {scope}", { reviewer: reviewer, scope: scope });
}

function foldReviewForm() {
  reviewForm.hidden = true;
  reviewFormSummary.hidden = false;
  reviewFormSummaryText.textContent = reviewFormSummaryLabel();
}

function expandReviewForm() {
  reviewForm.hidden = false;
  reviewFormSummary.hidden = true;
}

function updateReviewFormForJob() {
  const run = currentJob ? currentJob.review : null;
  if (run && (isActiveStatus(run.status) || run.result)) {
    foldReviewForm();
  } else {
    expandReviewForm();
  }
}

function openJob(job, options) {
  if (!job) {
    return;
  }
  const shouldScroll = Boolean(options && options.scroll);
  bookSeq++;
  currentJob = job;
  currentJobId = job.id;
  uploadedName = job.name ? String(job.name) : "";
  uploadedPages = extractPageCount(job);
  justRebuilt = false;
  stopPolling();
  stopStatePolling();
  if (lastJobs.length > 0) {
    updateRunningOther(lastJobs);
  }
  resetReports();
  resetCorrections();
  resetReplace();
  confirmUploadInput.checked = false;
  reviewMaxCostInput.value = "";
  reviewLimitChosen = false;
  resetResumeState();
  if (pendingUpload && pendingUpload.id === job.id) {
    hideUploadReady();
  }
  pagesInput.value = job.pages !== undefined && job.pages !== null ? String(job.pages) : "";
  maxCostInput.value = job.max_cost !== undefined && job.max_cost !== null ? String(job.max_cost) : "";
  limitChosen = maxCostInput.value !== "";
  advancedDetails.open = Boolean(pagesInput.value.trim());

  if (job.title !== undefined && job.title !== null) {
    titleInput.value = String(job.title);
  }
  if (job.author !== undefined && job.author !== null) {
    authorInput.value = String(job.author);
  }
  if (job.epub_name !== undefined && job.epub_name !== null) {
    epubNameInput.value = stripEpubSuffix(job.epub_name);
  }
  if (job.mode) {
    setMode(job.mode);
  }
  if (job.lang) {
    setBookLang(job.lang);
  }

  settingsSection.hidden = false;
  updateStartButton();
  scheduleEstimate();

  resultSection.hidden = true;
  reviewSection.hidden = true;
  reviewResult.hidden = true;
  reviewProgressSection.hidden = true;

  if (job.extract) {
    progressSection.hidden = false;
    renderRun(job.extract, extractRunEls);
    clearError(progressError);
    if (job.extract.result) {
      populateResult(job);
      if (isKeptResult(job.extract)) {
        showError(progressError, runErrorText(job.extract, t("Dönüştürme başarısız oldu.")));
      }
    } else if (job.extract.status === "failed" || job.extract.status === "cancelled") {
      showError(progressError, runErrorText(job.extract, t("Dönüştürme başarısız oldu.")));
    }
  } else {
    progressSection.hidden = true;
    byId("result-kept").hidden = true;
  }

  if (job.review) {
    showReview(job);
    updateReviewModeUI(false);
  } else {
    byId("review-result-kept").hidden = true;
    updateReviewStartState();
  }

  updateReviewFormForJob();

  let rightStep = "settings";
  if (job.review) {
    rightStep = "review";
  } else if (job.extract && job.extract.result && job.extract.status === "done") {
    rightStep = "result";
  } else if (job.extract) {
    rightStep = "progress";
  }
  updateReplaceVisibility();
  void loadReplacements();
  openOnlyStep(rightStep, shouldScroll);
  updatePreviousVisibility();
  updateStepSummaries();
  updateOutdatedBar();
  updateResumeButtons();
  updateSettingsInputsDisabled();

  if (isActiveStatus(job.review && job.review.status)) {
    startPolling("review");
  } else if (isActiveStatus(job.extract && job.extract.status)) {
    startPolling("extract");
  }
  void loadState(false);
}

function showReview(job) {
  reviewSection.hidden = false;
  reviewProgressSection.hidden = false;
  renderRun(job.review, reviewRunEls);
  clearError(reviewProgressError);
  if (job.review.result) {
    populateReviewResult(job.review.result);
    if (isKeptResult(job.review)) {
      showError(reviewProgressError, runErrorText(job.review, t("Denetim başarısız oldu.")));
    }
  } else if (job.review.status === "failed" || job.review.status === "cancelled") {
    showError(reviewProgressError, runErrorText(job.review, t("Denetim başarısız oldu.")));
  }
}

function resetResumeState() {
  limitTyped = false;
  typedSinceStop.extract = false;
  typedSinceStop.review = false;
  resumeEstimates.extract = null;
  resumeEstimates.review = null;
}

function suggestLimit(els, data) {
  const isReview = els === reviewEstimateEls;
  if (isReview ? reviewLimitChosen : limitChosen) {
    return;
  }
  const value = data ? data.suggested_max_cost : null;
  (isReview ? reviewMaxCostInput : maxCostInput).value = value === null || value === undefined ? "" : Number(value).toFixed(2);
}

function limitMissing(chosen, input) {
  return !chosen && input.value.trim() === "";
}

function setEstimateLoading(els) {
  suggestLimit(els, null);
  if (els === estimateEls) {
    lastEstimateData = null;
  } else {
    lastReviewEstimateData = null;
  }
  els.loading.hidden = false;
  els.loading.textContent = t("Hesaplanıyor…");
  els.summary.hidden = true;
  els.summary.textContent = "";
  if (els.pagesInfo) {
    els.pagesInfo.hidden = true;
    els.pagesInfo.textContent = "";
  }
  els.fresh.hidden = true;
  els.fresh.textContent = "";
  els.cached.hidden = true;
  els.list.hidden = true;
  clearError(els.error);
}

function setEstimateError(els, message) {
  if (els === estimateEls) {
    lastEstimateData = null;
  } else {
    lastReviewEstimateData = null;
  }
  els.loading.hidden = true;
  if (els.pagesInfo) {
    els.pagesInfo.hidden = true;
  }
  els.summary.hidden = true;
  els.fresh.hidden = true;
  els.cached.hidden = true;
  els.list.hidden = true;
  showError(els.error, message);
}

function renderEstimate(data, els, options) {
  if (!data) {
    return;
  }
  const isLocal = Boolean(options && options.local);
  if (els === estimateEls) {
    lastEstimateData = data;
    lastEstimateLocal = isLocal;
  } else {
    lastReviewEstimateData = data;
  }
  suggestLimit(els, data);
  els.loading.hidden = true;
  clearError(els.error);
  const pages = Number(data.pages || 0);
  const cachedPages = Number(data.cached_pages || 0);
  if (els.pagesInfo && pages > 0) {
    const bookPages = Number(uploadedPages || 0);
    els.pagesInfo.textContent = bookPages > 0 && pages < bookPages
      ? t("{pages} sayfa seçili (kitap {book} sayfa)", { pages: fmtInt(pages), book: fmtInt(bookPages) })
      : t("{pages} sayfa", { pages: fmtInt(pages) });
    els.pagesInfo.hidden = false;
  }

  if (pages > 0 && cachedPages >= pages) {
    els.list.hidden = true;
    els.cached.hidden = true;
    els.summary.hidden = false;
    els.summary.textContent = t("Ek masraf yok: {pages} sayfanın tamamı bu modda daha önce işlendi.", { pages: fmtInt(pages) });
    const hasFresh =
      data.fresh_cost_low !== null && data.fresh_cost_low !== undefined &&
      data.fresh_cost_high !== null && data.fresh_cost_high !== undefined &&
      data.fresh_seconds !== null && data.fresh_seconds !== undefined;
    if (hasFresh) {
      els.fresh.hidden = false;
      els.fresh.textContent = isLocal
        ? t("İlk kez işlenseydi: Ücretsiz, yaklaşık {duration}.", { duration: fmtApproxDuration(data.fresh_seconds) })
        : t("İlk kez işlenseydi: {low} – {high}, yaklaşık {duration}.", {
            low: fmtCost(data.fresh_cost_low),
            high: fmtCost(data.fresh_cost_high),
            duration: fmtApproxDuration(data.fresh_seconds),
          });
    } else {
      els.fresh.hidden = true;
      els.fresh.textContent = "";
    }
    return;
  }

  els.summary.hidden = true;
  els.fresh.hidden = true;
  els.list.hidden = false;
  const low = data.cost_low !== undefined && data.cost_low !== null ? data.cost_low : data.cost;
  const high = data.cost_high !== undefined && data.cost_high !== null ? data.cost_high : data.cost;
  els.cost.textContent = isLocal ? t("Ücretsiz") : fmtCost(low) + " – " + fmtCost(high);
  els.seconds.textContent = data.seconds === null || data.seconds === undefined ? "—" : fmtDuration(data.seconds);
  els.input.textContent = fmtInt(data.input || 0);
  els.output.textContent = fmtInt(data.output || 0);
  els.cache.textContent = fmtInt(data.cache_read || 0);
  els.cached.hidden = !(cachedPages > 0);
  if (cachedPages > 0) {
    els.cached.textContent = t("{cached} / {pages} sayfa daha önce işlendi, onlar için ödeme yok.", {
      cached: fmtInt(cachedPages),
      pages: fmtInt(pages),
    });
  }
}

function scheduleEstimate() {
  if (!currentJobId) {
    return;
  }
  setEstimateLoading(estimateEls);
  if (estimateTimer !== null) {
    window.clearTimeout(estimateTimer);
  }
  estimateTimer = window.setTimeout(function () {
    estimateTimer = null;
    void refreshEstimate();
  }, 300);
}

async function refreshEstimate() {
  if (!currentJobId) {
    return;
  }
  const seq = ++estimateSeq;
  const jobId = currentJobId;
  setEstimateLoading(estimateEls);
  try {
    const data = await apiPostJson("/api/estimate", {
      id: jobId,
      mode: getMode(),
      lang: langSelect.value,
      pages: pagesInput.value.trim(),
    });
    if (seq !== estimateSeq || jobId !== currentJobId) {
      return;
    }
    clearError(settingsError);
    renderEstimate(data, estimateEls, { local: getMode() === "local" });
  } catch (err) {
    if (seq !== estimateSeq || jobId !== currentJobId) {
      return;
    }
    clearError(settingsError);
    setEstimateError(estimateEls, err.message);
  }
}

function scheduleReviewEstimate() {
  if (!currentJobId) {
    return;
  }
  setEstimateLoading(reviewEstimateEls);
  if (reviewEstimateTimer !== null) {
    window.clearTimeout(reviewEstimateTimer);
  }
  reviewEstimateTimer = window.setTimeout(function () {
    reviewEstimateTimer = null;
    void refreshReviewEstimate();
  }, 300);
}

async function refreshReviewEstimate() {
  if (!currentJobId) {
    return;
  }
  const seq = ++reviewEstimateSeq;
  const jobId = currentJobId;
  setEstimateLoading(reviewEstimateEls);
  try {
    const data = await apiPostJson("/api/review-estimate", {
      id: jobId,
      sample: getSample(),
    });
    if (seq !== reviewEstimateSeq || jobId !== currentJobId) {
      return;
    }
    clearError(reviewError);
    renderEstimate(data, reviewEstimateEls, { local: false });
  } catch (err) {
    if (seq !== reviewEstimateSeq || jobId !== currentJobId) {
      return;
    }
    clearError(reviewError);
    setEstimateError(reviewEstimateEls, err.message);
  }
}

function isExtractActive() {
  return Boolean(currentJob && currentJob.extract && isActiveStatus(currentJob.extract.status));
}

function isReviewActive() {
  return Boolean(currentJob && currentJob.review && isActiveStatus(currentJob.review.status));
}

function updateStartButton() {
  const mode = getMode();
  byId("max-cost-field").hidden = mode === "local";
  const needsKey = mode !== "local";
  const noKey = needsKey && !keySaved;
  startWarning.hidden = !noKey;
  if (noKey) {
    startWarningText.textContent = t("Bu mod için API anahtarı gerekli. Önce anahtarınızı kaydedin.");
  }
  const usesGlm = mode === "both" || mode === "local";
  ollamaWarning.hidden = !(usesGlm && !ollamaReady);
  if (usesGlm && !ollamaReady) {
    ollamaWarning.textContent = t("GLM-OCR için Ollama hazır değil.");
  }
  startButton.disabled = noKey || !currentJobId || starting || isExtractActive();
  updateSettingsInputsDisabled();
}

function updateReviewStartState() {
  const isLocal = Boolean(currentJob && currentJob.mode === "local");
  reviewUploadWarning.hidden = !isLocal;
  reviewKeyWarning.hidden = keySaved;
  reviewStartButton.disabled = !keySaved || !currentJobId || reviewing || isReviewActive() || (isLocal && !confirmUploadInput.checked);
}

// The bar fills up to the limit (without one, up to the highest of the other values).
// Solid mark: the estimate from before the start. Dashed mark: the total at the present rate.
function renderCostMeter(run, meter, free) {
  const cost = Number(run && run.cost ? run.cost : 0);
  const estimate = Number(run && run.estimated_cost ? run.estimated_cost : 0);
  const limit = Number(run && run.max_cost ? run.max_cost : 0);
  const projected = Number(run && run.projected_cost ? run.projected_cost : 0);
  const full = limit || Math.max(estimate * 1.4, cost, projected * 1.1);
  const known = Boolean(run) && run.estimated_cost !== null && run.estimated_cost !== undefined;
  meter.box.hidden = free || !(full > 0) || !(known || limit);
  if (meter.box.hidden) {
    return;
  }
  meter.now.textContent = fmtCost(cost);
  meter.estimateItem.hidden = !known;
  meter.estimate.textContent = t("Başlamadan önceki tahmin: {cost}", { cost: fmtCost(estimate) });
  meter.projectedItem.hidden = !isActiveStatus(run && run.status) || run.projected_cost === undefined;
  meter.projected.textContent = projected > 0
    ? t("Bu gidişle toplam: {cost}", { cost: fmtCost(projected) })
    : t("Bu gidişle toplam: sayfaların 1/10'u bitince görünür");
  meter.projectedMark.hidden = meter.projectedItem.hidden || !(projected > 0);
  meter.projectedMark.style.left = Math.min(100, (projected / full) * 100) + "%";
  meter.limit.textContent = limit ? t("sınır {cost}", { cost: fmtCost(limit) }) : t("sınır yok");
  meter.fill.style.width = Math.min(100, (cost / full) * 100) + "%";
  meter.mark.style.left = Math.min(100, (estimate / full) * 100) + "%";
  meter.mark.hidden = !(estimate > 0 && estimate < full);
  meter.track.setAttribute("aria-valuemax", full.toFixed(4));
  meter.track.setAttribute("aria-valuenow", Math.min(cost, full).toFixed(4));
  meter.track.setAttribute("aria-valuetext", fmtCost(cost));
  const nearLimit = limit > 0 && cost >= limit * 0.8;
  const overEstimate = estimate > 0 && cost > estimate * 1.4;  // the upper end of the estimate shown
  const willStop = limit > 0 && projected > limit;
  meter.box.classList.toggle("near-limit", nearLimit);
  meter.box.classList.toggle("over-estimate", (overEstimate || willStop) && !nearLimit);
  let note = "";
  if (nearLimit) {
    note = t("Sınıra yaklaşıldı.");
  } else if (willStop) {
    note = t("Bu gidişle iş bitmeden sınıra ulaşılır.");
  } else if (overEstimate) {
    note = t("Tahmin aşıldı.");
  }
  if (meter.note.textContent !== note) {
    meter.note.textContent = note;
  }
  meter.note.hidden = !note;
}

function renderRun(run, els) {
  const total = Number(run && run.total ? run.total : 0);
  const done = Number(run && run.done ? run.done : 0);
  els.bar.max = total > 0 ? total : 100;
  els.bar.value = done;
  els.text.textContent = t("{done} / {total} sayfa", { done: fmtInt(done), total: fmtInt(total) });
  els.status.textContent = run ? statusTr(run.status) : "—";
  els.elapsed.textContent = fmtDuration(run && run.elapsed ? run.elapsed : 0);
  els.remaining.textContent = !run || run.remaining === null || run.remaining === undefined ? "—" : fmtDuration(run.remaining);
  const usage = run && run.usage ? run.usage : {};
  els.input.textContent = fmtInt(usage.input || 0);
  els.output.textContent = fmtInt(usage.output || 0);
  els.cache.textContent = fmtInt(usage.cache_read || 0);
  els.cost.textContent = fmtCost(run && run.cost ? run.cost : 0);
  renderCostMeter(run, els.meter, els === extractRunEls && Boolean(currentJob && currentJob.mode === "local"));
  els.cancel.hidden = !(run && isActiveStatus(run.status));
  els.cancel.disabled = !(run && run.status === "running");

  lastElapsedBase = run ? Number(run.elapsed || 0) : 0;
  lastPollAt = Date.now();
  updateStepSummaries();
  updateResumeButtons();
  updateSettingsInputsDisabled();
}

function populateResult(job) {
  const run = job.extract;
  const result = run && run.result ? run.result : null;
  if (!result) {
    resultSection.hidden = true;
    updateReplaceVisibility();
    byId("result-kept").hidden = true;
    downloadLink.hidden = true;
    downloadLinkHeader.hidden = true;
    return;
  }
  byId("result-kept").hidden = !isKeptResult(run);
  byId("result-pages").textContent = fmtInt(result.pages || 0);
  byId("result-rechecked").textContent = fmtInt(result.rechecked || 0);
  byId("result-words").textContent = fmtInt(result.words_checked || 0);
  const doubtful = Array.isArray(result.doubtful) ? result.doubtful : [];
  byId("result-doubtful").textContent = doubtful.length > 0 ? doubtful.map(function (page) { return fmtInt(page); }).join(", ") : t("Yok");
  byId("result-cost").textContent = Number(run.cost || 0) === 0 ? t("ek masraf yok") : fmtCost(run.cost || 0);
  const totalRow = byId("result-total-cost-row");
  if (result.total_cost === null || result.total_cost === undefined) {
    totalRow.hidden = true;
  } else {
    totalRow.hidden = false;
    byId("result-total-cost").textContent = fmtCost(result.total_cost);
  }
  const href = "/api/download?id=" + encodeURIComponent(job.id);
  downloadLink.href = href;
  downloadLink.hidden = false;
  downloadLinkHeader.href = href;
  downloadLinkHeader.hidden = false;
  outdatedDownloadLink.href = href;
  resultSection.hidden = false;
  updateReplaceVisibility();
  updateStepSummaries();
}

function kindLabel(kind) {
  if (kind === "word") {
    return t("kelime");
  }
  if (kind === "missing") {
    return t("eksik");
  }
  if (kind === "added") {
    return t("fazla");
  }
  if (kind === "other") {
    return t("diğer");
  }
  if (kind === "mark") {
    return t("nokta/şapka");
  }
  return kind ? String(kind) : "";
}

function decidedText(finding) {
  const state = finding.decision === "fixed" ? t("düzeltildi") : t("geçildi");
  return t("Sayfa {page}: {wrong} → {correct} · {state}", {
    page: String(finding.page),
    wrong: findingWrong(finding),
    correct: findingCorrect(finding),
    state: state,
  });
}

function findingWrong(finding) {
  return finding && finding.wrong !== undefined && finding.wrong !== null ? String(finding.wrong) : "";
}

function findingCorrect(finding) {
  if (finding && finding.decision === "fixed" && finding.replacement !== null && finding.replacement !== undefined) {
    return String(finding.replacement);
  }
  if (finding && finding.printed !== null && finding.printed !== undefined) {
    return String(finding.printed);
  }
  if (finding && finding.replacement !== null && finding.replacement !== undefined) {
    return String(finding.replacement);
  }
  return "";
}

function appendHighlighted(container, wrong, correct) {
  container.textContent = "";
  if (!wrong) {
    if (wrong) {
      container.textContent = wrong;
    }
    return;
  }
  let start = 0;
  while (start < wrong.length && start < correct.length && wrong[start] === correct[start]) {
    start++;
  }
  let endWrong = wrong.length;
  let endCorrect = correct.length;
  while (endWrong > start && endCorrect > start && wrong[endWrong - 1] === correct[endCorrect - 1]) {
    endWrong--;
    endCorrect--;
  }
  if (start > 0) {
    container.appendChild(document.createTextNode(wrong.slice(0, start)));
  }
  if (endWrong > start) {
    const mark = document.createElement("mark");
    mark.textContent = wrong.slice(start, endWrong);
    container.appendChild(mark);
  }
  if (endWrong < wrong.length) {
    container.appendChild(document.createTextNode(wrong.slice(endWrong)));
  }
  if (!container.firstChild) {
    container.textContent = wrong;
  }
}

function showCardError(card, message) {
  const el = card.querySelector(".correction-card-error");
  if (el) {
    showError(el, message);
  } else {
    showError(correctionError, message);
  }
}

function clearCardError(card) {
  const el = card.querySelector(".correction-card-error");
  if (el) {
    clearError(el);
  }
}

function createDecidedCard(finding, n) {
  const card = document.createElement("article");
  card.className = "correction-card decided";
  card.dataset.n = String(n);
  card.tabIndex = 0;

  const text = document.createElement("span");
  text.className = "correction-decided-text";
  text.textContent = decidedText(finding);

  const undo = document.createElement("button");
  undo.type = "button";
  undo.className = "button small";
  undo.dataset.action = "undo";
  undo.textContent = t("Geri al");

  card.appendChild(text);
  card.appendChild(undo);
  return card;
}

function createCorrectionCard(finding, n) {
  if (finding && (finding.decision === "fixed" || finding.decision === "skipped")) {
    return createDecidedCard(finding, n);
  }

  const card = document.createElement("article");
  card.className = "correction-card";
  card.dataset.n = String(n);
  card.tabIndex = 0;

  const top = document.createElement("div");
  top.className = "correction-top";
  const pageLink = document.createElement("a");
  pageLink.href = "/api/page?id=" + encodeURIComponent(currentJobId) + "&page=" + encodeURIComponent(finding.page);
  pageLink.target = "_blank";
  pageLink.rel = "noopener";
  pageLink.textContent = t("Sayfa {page}", { page: String(finding.page) });
  top.appendChild(pageLink);
  const kind = document.createElement("span");
  kind.className = "correction-kind";
  kind.textContent = kindLabel(finding.kind);
  top.appendChild(kind);
  card.appendChild(top);

  const crop = document.createElement("img");
  crop.className = "correction-crop";
  crop.src = "/api/crop?id=" + encodeURIComponent(currentJobId) + "&n=" + encodeURIComponent(n);
  crop.alt = t("Sayfa {page}'den kesit", { page: String(finding.page) });
  crop.loading = "lazy";
  card.appendChild(crop);

  const wrongLine = document.createElement("p");
  wrongLine.className = "correction-line";
  const wrongLabel = document.createElement("span");
  wrongLabel.className = "correction-label";
  wrongLabel.textContent = t("EPUB'da:");
  wrongLine.appendChild(wrongLabel);
  wrongLine.appendChild(document.createTextNode(" "));
  const wrongText = document.createElement("span");
  wrongText.className = "correction-wrong";
  appendHighlighted(wrongText, findingWrong(finding), findingCorrect(finding));
  wrongLine.appendChild(wrongText);
  card.appendChild(wrongLine);

  const field = document.createElement("div");
  field.className = "field correction-field";
  const inputId = "correction-input-" + n;
  const label = document.createElement("label");
  label.htmlFor = inputId;
  label.textContent = t("Ember'ın önerisi (değiştirebilirsiniz):");
  field.appendChild(label);
  const input = document.createElement("input");
  input.type = "text";
  input.id = inputId;
  input.value = findingCorrect(finding);
  input.autocomplete = "off";
  input.spellcheck = false;
  field.appendChild(input);
  card.appendChild(field);

  const places = finding.places === undefined || finding.places === null ? null : Number(finding.places);
  if (places !== null && places > 1) {
    const note = document.createElement("p");
    note.className = "hint correction-places";
    note.textContent = t("Bu sayfada {n} yerde geçiyor, hepsi değişir", { n: fmtInt(places) });
    card.appendChild(note);
  }
  if (places === 0) {
    const note = document.createElement("p");
    note.className = "hint correction-places";
    note.textContent = t("Metinde tek parça bulunamadı");
    card.appendChild(note);
  }

  const actions = document.createElement("div");
  actions.className = "button-row correction-actions";
  const fixButton = document.createElement("button");
  fixButton.type = "button";
  fixButton.className = "button primary small";
  fixButton.dataset.action = "fix";
  fixButton.textContent = t("Düzelt");
  if (places === 0) {
    fixButton.disabled = true;
  }
  actions.appendChild(fixButton);

  const skipButton = document.createElement("button");
  skipButton.type = "button";
  skipButton.className = "button small";
  skipButton.dataset.action = "skip";
  skipButton.textContent = t("Geç");
  actions.appendChild(skipButton);
  card.appendChild(actions);

  const error = document.createElement("p");
  error.className = "error correction-card-error";
  error.hidden = true;
  card.appendChild(error);
  return card;
}

function updateCorrectionCounter() {
  const findings = currentFindings().filter(function (finding) { return finding && finding.kind !== "mark" && !finding.weak; });
  const looked = findings.filter(function (finding) {
    return finding && finding.decision;
  }).length;
  correctionCounter.textContent = t("{looked} / {total} bakıldı", { looked: fmtInt(looked), total: fmtInt(findings.length) });
}

function renderMarksCards() {
  if (marksRendered) {
    return;
  }
  marksRendered = true;
  while (correctionMarksCards.firstChild) {
    correctionMarksCards.removeChild(correctionMarksCards.firstChild);
  }
  const findings = currentFindings();
  findings.forEach(function (finding, n) {
    if (finding && finding.kind === "mark") {
      correctionMarksCards.appendChild(createCorrectionCard(finding, n));
    }
  });
}

function focusNextUndecided(fromCard) {
  const cards = Array.from(document.querySelectorAll(".correction-card"));
  const index = cards.indexOf(fromCard);
  function usable(card) {
    if (card.classList.contains("decided")) {
      return false;
    }
    const details = card.closest("details");
    if (details && !details.open) {
      return false;
    }
    return true;
  }
  for (let offset = 1; offset < cards.length; offset++) {
    const candidate = cards[(index + offset) % cards.length];
    if (usable(candidate)) {
      candidate.focus();
      return;
    }
  }
  fromCard.focus();
}

function setCardBusy(card, busy) {
  const buttons = card.querySelectorAll("button");
  for (const button of buttons) {
    button.disabled = busy;
  }
}

async function decideCorrection(n, decision, replacement, card) {
  if (decidingCards.has(n) || !currentJobId) {
    return;
  }
  const findingsBefore = currentFindings();
  const before = findingsBefore[n];
  if (!before) {
    return;
  }
  if (decision === "fixed" && before.places !== null && before.places !== undefined && Number(before.places) === 0) {
    showCardError(card, t("Metinde tek parça bulunamadı"));
    return;
  }
  decidingCards.add(n);
  setCardBusy(card, true);
  clearCardError(card);
  clearError(correctionError);
  const previousJob = currentJob;
  const jobId = currentJobId;
  const seq = bookSeq;
  try {
    const job = await apiPostJson("/api/decide", {
      id: jobId,
      n: n,
      decision: decision,
      replacement: decision === "fixed" ? replacement : null,
    });
    if (seq !== bookSeq || jobId !== currentJobId || !card.isConnected) {
      return;
    }
    currentJob = job;
    if (!job || !job.review || !job.review.result || !Array.isArray(job.review.result.findings)) {
      const findingsCopy = findingsBefore.map(function (finding) {
        return Object.assign({}, finding);
      });
      if (findingsCopy[n]) {
        findingsCopy[n].decision = decision;
        findingsCopy[n].replacement = decision === "fixed" ? replacement : null;
      }
      const previousReview = previousJob && previousJob.review ? previousJob.review : {};
      const previousResult = previousReview.result || {};
      currentJob = Object.assign({}, job, {
        review: Object.assign({}, previousReview, job && job.review ? job.review : {}, {
          result: Object.assign({}, previousResult, {
            findings: findingsCopy,
          }),
        }),
        epub_outdated: job && job.epub_outdated !== undefined ? job.epub_outdated : true,
      });
    } else if (currentJob.review.result.findings[n] && currentJob.review.result.findings[n].decision === undefined) {
      currentJob.review.result.findings[n].decision = decision;
      currentJob.review.result.findings[n].replacement = decision === "fixed" ? replacement : null;
    }
    justRebuilt = false;
    const updatedBase = currentFindings()[n] || before;
    const updated = Object.assign({}, updatedBase);
    if (updated.decision === undefined) {
      updated.decision = decision;
    }
    if (decision === "fixed" && (updated.replacement === null || updated.replacement === undefined)) {
      updated.replacement = replacement;
    }
    if (decision === null) {
      updated.decision = null;
      updated.replacement = null;
    }
    redrawChangedCards(findingsBefore, n);
    const newCard = decision !== null && (updated.decision === "fixed" || updated.decision === "skipped")
      ? createDecidedCard(updated, n)
      : createCorrectionCard(updated, n);
    if (decision === null) {
      newCard.className = "correction-card";
    }
    card.replaceWith(newCard);
    updateCorrectionCounter();
    updateOutdatedBar();
    updateStepSummaries();
    if (decision === null) {
      newCard.focus();
    } else {
      focusNextUndecided(newCard);
    }
  } catch (err) {
    if (seq !== bookSeq || jobId !== currentJobId) {
      return;
    }
    showCardError(card, err.message);
    if (card.isConnected) {
      setCardBusy(card, false);
      if (before.places !== null && before.places !== undefined && Number(before.places) === 0) {
        const fixButton = card.querySelector('button[data-action="fix"]');
        if (fixButton) {
          fixButton.disabled = true;
        }
      }
    }
  } finally {
    decidingCards.delete(n);
  }
}

// The server gives one decision to every finding with the same page and word.
function redrawChangedCards(before, clicked) {
  currentFindings().forEach(function (finding, n) {
    const old = before[n];
    if (n === clicked || !old || !finding || decidingCards.has(n)) {
      return;
    }
    if ((old.decision || null) === (finding.decision || null) && (old.replacement ?? null) === (finding.replacement ?? null)) {
      return;
    }
    const card = document.querySelector('.correction-card[data-n="' + n + '"]');
    if (card) {
      card.replaceWith(createCorrectionCard(finding, n));
    }
  });
}

function handleFixCard(card) {
  if (card.classList.contains("decided")) {
    return;
  }
  const n = Number(card.dataset.n);
  const input = card.querySelector("input");
  const replacement = input ? input.value : "";
  if (!String(replacement).trim()) {
    showCardError(card, t("Öneri kutusu boş olamaz."));
    return;
  }
  void decideCorrection(n, "fixed", replacement, card);
}

function handleSkipCard(card) {
  if (card.classList.contains("decided")) {
    return;
  }
  void decideCorrection(Number(card.dataset.n), "skipped", null, card);
}

function handleUndoCard(card) {
  void decideCorrection(Number(card.dataset.n), null, null, card);
}

function reviewCounts(result) {
  const all = result && Array.isArray(result.findings) ? result.findings : [];
  const indexed = all.map(function (finding, n) {
    return { finding: finding, n: n };
  });
  return {
    indexed: indexed,
    errors: indexed.filter(function (item) { return !item.finding || item.finding.kind !== "mark"; }),
    marks: indexed.filter(function (item) { return item.finding && item.finding.kind === "mark"; }),
  };
}

function renderFindingsTable(result) {
  const counts = reviewCounts(result);
  while (findingsBody.firstChild) {
    findingsBody.removeChild(findingsBody.firstChild);
  }
  for (const item of counts.errors.concat(counts.marks)) {
    const finding = item.finding;
    const row = document.createElement("tr");
    const pageCell = document.createElement("td");
    pageCell.textContent = finding && finding.page !== undefined && finding.page !== null ? String(finding.page) : "";
    const wrongCell = document.createElement("td");
    wrongCell.textContent = finding && finding.wrong !== undefined && finding.wrong !== null ? String(finding.wrong) : "";
    const printedCell = document.createElement("td");
    printedCell.textContent = finding && finding.printed !== undefined && finding.printed !== null ? String(finding.printed) : "";
    const kindCell = document.createElement("td");
    kindCell.textContent = finding ? kindLabel(finding.kind) : "";
    row.appendChild(pageCell);
    row.appendChild(wrongCell);
    row.appendChild(printedCell);
    row.appendChild(kindCell);
    findingsBody.appendChild(row);
  }
}

function refreshCorrectionSummaries() {
  const counts = reviewCounts(currentJob && currentJob.review ? currentJob.review.result : null);
  const weakCount = counts.errors.filter(function (item) { return Boolean(item.finding && item.finding.weak); }).length;
  correctionWeakSummary.textContent = t("Muhtemelen yanlış öneriler ({n})", { n: fmtInt(weakCount) });
  correctionWeakDetails.hidden = weakCount === 0;
  correctionMarksSummary.textContent = t("Nokta ve şapka farkları ({n})", { n: fmtInt(counts.marks.length) });
  correctionMarksDetails.hidden = counts.marks.length === 0;
}

function refreshCardTexts(card) {
  const finding = currentFindings()[Number(card.dataset.n)];
  if (!finding) {
    return;
  }
  if (card.classList.contains("decided")) {
    const decided = card.querySelector(".correction-decided-text");
    if (decided) {
      decided.textContent = decidedText(finding);
    }
    const undo = card.querySelector('button[data-action="undo"]');
    if (undo) {
      undo.textContent = t("Geri al");
    }
    return;
  }
  const link = card.querySelector(".correction-top a");
  if (link) {
    link.textContent = t("Sayfa {page}", { page: String(finding.page) });
  }
  const kindEl = card.querySelector(".correction-kind");
  if (kindEl) {
    kindEl.textContent = kindLabel(finding.kind);
  }
  const crop = card.querySelector(".correction-crop");
  if (crop) {
    crop.alt = t("Sayfa {page}'den kesit", { page: String(finding.page) });
  }
  const wrongLabel = card.querySelector(".correction-label");
  if (wrongLabel) {
    wrongLabel.textContent = t("EPUB'da:");
  }
  const label = card.querySelector("label");
  if (label) {
    label.textContent = t("Ember'ın önerisi (değiştirebilirsiniz):");
  }
  const note = card.querySelector(".correction-places");
  if (note) {
    const places = finding.places === undefined || finding.places === null ? null : Number(finding.places);
    if (places !== null && places > 1) {
      note.textContent = t("Bu sayfada {n} yerde geçiyor, hepsi değişir", { n: fmtInt(places) });
    } else if (places === 0) {
      note.textContent = t("Metinde tek parça bulunamadı");
    }
  }
  const fix = card.querySelector('button[data-action="fix"]');
  if (fix) {
    fix.textContent = t("Düzelt");
  }
  const skip = card.querySelector('button[data-action="skip"]');
  if (skip) {
    skip.textContent = t("Geç");
  }
}

function refreshReviewResultTexts() {
  const result = currentJob && currentJob.review ? currentJob.review.result : null;
  if (!result) {
    return;
  }
  byId("review-checked").textContent = fmtInt(result.checked || 0);
  byId("review-clean").textContent = fmtInt(result.clean || 0);
  byId("review-page-rate").textContent = fmtRate(result.page_rate);
  byId("review-word-rate").textContent = fmtRate(result.word_rate);
  const counts = reviewCounts(result);
  byId("review-possible-errors").textContent = fmtInt(counts.errors.length);
  byId("review-marks").hidden = counts.marks.length === 0;
  byId("review-marks").textContent = t("{n} nokta/şapka farkı daha bulundu; bunlar oranlara katılmaz, listenin sonundadır.", { n: fmtInt(counts.marks.length) });
  const failed = Array.isArray(result.failed) ? result.failed : [];
  byId("review-failed-pages").hidden = failed.length === 0;
  byId("review-failed").textContent = failed.map(function (page) { return fmtInt(page); }).join(", ");
  renderFindingsTable(result);
  refreshCorrectionSummaries();
  document.querySelectorAll(".correction-card").forEach(refreshCardTexts);
  updateCorrectionCounter();
}

function populateReviewResult(result) {
  byId("review-result-kept").hidden = !isKeptResult(currentJob && currentJob.review);
  const counts = reviewCounts(result);
  renderFindingsTable(result);
  resetCorrections();
  for (const item of counts.errors) {
    const weak = Boolean(item.finding && item.finding.weak);
    (weak ? correctionWeakCards : correctionCards).appendChild(createCorrectionCard(item.finding, item.n));
  }
  refreshCorrectionSummaries();
  marksRendered = false;
  byId("review-checked").textContent = fmtInt(result.checked || 0);
  byId("review-clean").textContent = fmtInt(result.clean || 0);
  byId("review-page-rate").textContent = fmtRate(result.page_rate);
  byId("review-word-rate").textContent = fmtRate(result.word_rate);
  byId("review-possible-errors").textContent = fmtInt(counts.errors.length);
  byId("review-marks").hidden = counts.marks.length === 0;
  byId("review-marks").textContent = t("{n} nokta/şapka farkı daha bulundu; bunlar oranlara katılmaz, listenin sonundadır.", { n: fmtInt(counts.marks.length) });
  const failed = Array.isArray(result.failed) ? result.failed : [];
  byId("review-failed-pages").hidden = failed.length === 0;
  byId("review-failed").textContent = failed.map(function (page) { return fmtInt(page); }).join(", ");
  updateCorrectionCounter();
  reviewResult.hidden = false;
  updateStepSummaries();
  updateOutdatedBar();
}

function hasFinishedConversion() {
  return Boolean(currentJob && currentJob.extract && currentJob.extract.result);
}

function updateReplaceVisibility() {
  replaceSection.hidden = !hasFinishedConversion();
}

function resetReplace() {
  replaceList = { suggestions: [], rules: [] };
  replaceLoaded = false;
  replacePreview = null;
  replaceChoices.clear();
  replaceLoadSeq++;
  replacing = false;
  replaceSearching = false;
  replaceFindInput.value = "";
  replaceNewInput.value = "";
  replaceSuggestions.replaceChildren();
  replaceRules.replaceChildren();
  replaceRulesSection.hidden = true;
  replaceAllRow.hidden = true;
  replaceAllButton.textContent = "";
  replacePreviewBox.hidden = true;
  replacePreviewText.textContent = "";
  replacePreviewPlaces.replaceChildren();
  clearError(replaceError);
  updateReplaceButtons();
}

function normalizeReplaceList(data) {
  return {
    suggestions: data && Array.isArray(data.suggestions)
      ? data.suggestions.filter(function (item) { return item && Array.isArray(item.spellings) && item.spellings.length > 1; })
      : [],
    rules: data && Array.isArray(data.rules) ? data.rules : [],
  };
}

function replaceJobRunning() {
  return starting || reviewing || isExtractActive() || isReviewActive();
}

function updateReplaceButtons() {
  const busy = replacing || replaceSearching || replaceJobRunning();
  replaceSearchButton.disabled = busy;
  replaceAllButton.disabled = busy;
  const rowButtons = replaceSection.querySelectorAll(".replace-row button");
  for (const button of rowButtons) {
    button.disabled = busy;
  }
  const previewValid = Boolean(
    replacePreview &&
    Number(replacePreview.count) > 0 &&
    replacePreview.find === replaceFindInput.value &&
    String(replaceNewInput.value).trim() !== ""
  );
  replaceManualButton.disabled = busy || !previewValid;
}

function createPlacesDetails(pages, samples) {
  const details = document.createElement("details");
  details.className = "replace-places";
  const summary = document.createElement("summary");
  summary.textContent = t("Yerleri göster");
  details.appendChild(summary);

  const pageList = Array.isArray(pages) ? pages : [];
  if (pageList.length > 0) {
    const pagesEl = document.createElement("p");
    pagesEl.className = "replace-pages";
    pageList.forEach(function (page, index) {
      if (index > 0) {
        pagesEl.appendChild(document.createTextNode(", "));
      }
      const link = document.createElement("a");
      link.href = "/api/page?id=" + encodeURIComponent(currentJobId) + "&page=" + encodeURIComponent(page);
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = t("Sayfa {page}", { page: String(page) });
      pagesEl.appendChild(link);
    });
    details.appendChild(pagesEl);
  }

  const sampleList = Array.isArray(samples) ? samples : [];
  if (sampleList.length > 0) {
    const list = document.createElement("ul");
    list.className = "replace-samples";
    for (const sample of sampleList) {
      const item = document.createElement("li");
      const label = document.createElement("span");
      label.className = "replace-sample-page";
      label.textContent = t("Sayfa {page}", { page: String(sample && sample.page !== undefined && sample.page !== null ? sample.page : "") });
      item.appendChild(label);
      item.appendChild(document.createTextNode(" "));
      if (sample && sample.before) {
        item.appendChild(document.createTextNode(String(sample.before)));
      }
      const mark = document.createElement("mark");
      mark.textContent = sample && sample.match ? String(sample.match) : "";
      item.appendChild(mark);
      if (sample && sample.after) {
        item.appendChild(document.createTextNode(String(sample.after)));
      }
      list.appendChild(item);
    }
    details.appendChild(list);
  }
  return details;
}

function suggestionKey(suggestion) {
  return suggestion.spellings.map(function (spelling) { return spelling.text; }).sort().join("|");
}

function chosenSpelling(suggestion) {
  const chosen = replaceChoices.get(suggestionKey(suggestion));
  return suggestion.spellings.find(function (spelling) { return spelling.text === chosen; }) || suggestion.spellings[0];
}

function suggestionItems(suggestion) {
  const right = chosenSpelling(suggestion).text;
  return suggestion.spellings
    .filter(function (spelling) { return spelling.text !== right; })
    .map(function (spelling) { return { find: spelling.text, replace: right }; });
}

function suggestionPlaces(suggestion) {
  const right = chosenSpelling(suggestion).text;
  return suggestion.spellings.reduce(function (sum, spelling) {
    return spelling.text === right ? sum : sum + Number(spelling.count || 0);
  }, 0);
}

function updateSuggestionButton(button, suggestion) {
  button.textContent = t("{n} yeri “{text}” yap", { n: fmtInt(suggestionPlaces(suggestion)), text: chosenSpelling(suggestion).text });
}

function updateReplaceAllButton() {
  const total = replaceList.suggestions.reduce(function (sum, suggestion) {
    return sum + suggestionPlaces(suggestion);
  }, 0);
  replaceAllButton.textContent = t("Hepsini değiştir ({n} yer)", { n: fmtInt(total) });
}

function createSuggestionRow(suggestion, index) {
  const row = document.createElement("div");
  row.className = "replace-row";
  const rare = suggestion.spellings[suggestion.spellings.length - 1];
  const page = Array.isArray(rare.pages) && rare.pages.length > 0 ? rare.pages[0] : null;

  if (page !== null) {
    const caption = document.createElement("p");
    caption.className = "replace-row-meta";
    const link = document.createElement("a");
    link.href = "/api/page?id=" + encodeURIComponent(currentJobId) + "&page=" + encodeURIComponent(page);
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = t("Sayfa {page}", { page: String(page) });
    caption.appendChild(link);
    caption.appendChild(document.createTextNode(" · " + t("EPUB'da:") + " " + rare.text));
    row.appendChild(caption);

    const crop = document.createElement("img");
    crop.className = "correction-crop";
    crop.src = "/api/replace-crop?id=" + encodeURIComponent(currentJobId) + "&page=" + encodeURIComponent(page) + "&find=" + encodeURIComponent(rare.text);
    crop.alt = t("Sayfa {page}'den kesit", { page: String(page) });
    crop.loading = "lazy";
    row.appendChild(crop);
  }

  const button = document.createElement("button");
  const choices = document.createElement("fieldset");
  choices.className = "replace-choices";
  const legend = document.createElement("legend");
  legend.textContent = t("Doğru yazım hangisi?");
  choices.appendChild(legend);
  for (const spelling of suggestion.spellings) {
    const label = document.createElement("label");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "replace-choice-" + String(index);
    radio.value = spelling.text;
    radio.checked = spelling === chosenSpelling(suggestion);
    radio.addEventListener("change", function () {
      replaceChoices.set(suggestionKey(suggestion), spelling.text);
      updateSuggestionButton(button, suggestion);
      updateReplaceAllButton();
    });
    label.appendChild(radio);
    label.appendChild(document.createTextNode(" " + spelling.text + " (" + t("{n} yer", { n: fmtInt(spelling.count || 0) }) + ")"));
    choices.appendChild(label);
  }
  row.appendChild(choices);
  row.appendChild(createPlacesDetails(rare.pages, rare.samples));

  const actions = document.createElement("div");
  actions.className = "button-row replace-actions";
  button.type = "button";
  button.className = "button small replace-apply-button";
  updateSuggestionButton(button, suggestion);
  button.addEventListener("click", function () {
    void applyReplacements(suggestionItems(suggestion), "/api/replace", button, "suggest");
  });
  actions.appendChild(button);
  row.appendChild(actions);
  return row;
}

function createRuleRow(rule) {
  const row = document.createElement("div");
  row.className = "replace-row";

  const main = document.createElement("p");
  main.className = "replace-row-main";
  main.textContent = String(rule.find || "") + " → " + String(rule.replace || "");
  row.appendChild(main);

  const meta = document.createElement("p");
  meta.className = "hint replace-row-meta";
  meta.textContent = t("{n} yer", { n: fmtInt(rule.count || 0) });
  row.appendChild(meta);

  const actions = document.createElement("div");
  actions.className = "button-row replace-actions";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button small replace-undo-button";
  button.textContent = t("Geri al");
  button.addEventListener("click", function () {
    void applyReplacements([{ find: rule.find, replace: rule.replace }], "/api/replace-undo", button, "undo");
  });
  actions.appendChild(button);
  row.appendChild(actions);
  return row;
}

function renderReplacements() {
  const suggestions = replaceList.suggestions;
  const rules = replaceList.rules;
  replaceSuggestions.replaceChildren();
  if (replaceLoaded && suggestions.length === 0) {
    const empty = document.createElement("p");
    empty.className = "hint";
    empty.textContent = t("Farklı yazılmış isim eki bulunamadı.");
    replaceSuggestions.appendChild(empty);
  }
  for (const suggestion of suggestions) {
    replaceSuggestions.appendChild(createSuggestionRow(suggestion, replaceSuggestions.children.length));
  }
  replaceAllRow.hidden = !(replaceLoaded && suggestions.length >= 2);
  if (!replaceAllRow.hidden) {
    updateReplaceAllButton();
  }
  replaceRules.replaceChildren();
  for (const rule of rules) {
    replaceRules.appendChild(createRuleRow(rule));
  }
  replaceRulesSection.hidden = rules.length === 0;
  updateReplaceButtons();
  updateStepSummaries();
}

function renderReplacePreview() {
  replacePreviewPlaces.replaceChildren();
  if (!replacePreview) {
    replacePreviewBox.hidden = true;
    replacePreviewText.textContent = "";
    updateReplaceButtons();
    return;
  }
  replacePreviewBox.hidden = false;
  if (Number(replacePreview.count) > 0) {
    replacePreviewText.textContent = t("{n} yerde bulundu", { n: fmtInt(replacePreview.count) });
    replacePreviewPlaces.appendChild(createPlacesDetails(replacePreview.pages, replacePreview.samples));
  } else {
    replacePreviewText.textContent = t("Kitapta bulunamadı.");
  }
  updateReplaceButtons();
}

async function loadReplacements() {
  if (!currentJobId || !hasFinishedConversion()) {
    return;
  }
  const jobId = currentJobId;
  const seq = bookSeq;
  const loadSeq = ++replaceLoadSeq;
  try {
    const data = await apiGet("/api/replacements?id=" + encodeURIComponent(jobId));
    if (seq !== bookSeq || jobId !== currentJobId || loadSeq !== replaceLoadSeq) {
      return;
    }
    replaceList = normalizeReplaceList(data);
    replaceLoaded = true;
    clearError(replaceError);
    renderReplacements();
  } catch (err) {
    if (seq !== bookSeq || jobId !== currentJobId || loadSeq !== replaceLoadSeq) {
      return;
    }
    showError(replaceError, err.message);
  }
}

async function searchReplace() {
  if (!currentJobId || replacing || replaceSearching || replaceJobRunning()) {
    return;
  }
  const jobId = currentJobId;
  const seq = bookSeq;
  const findText = replaceFindInput.value;
  replaceSearching = true;
  updateReplaceButtons();
  clearError(replaceError);
  try {
    const data = await apiPostJson("/api/replace-preview", { id: jobId, find: findText });
    if (seq !== bookSeq || jobId !== currentJobId) {
      return;
    }
    replacePreview = {
      find: findText,
      count: Number(data && data.count ? data.count : 0),
      pages: data && Array.isArray(data.pages) ? data.pages : [],
      samples: data && Array.isArray(data.samples) ? data.samples : [],
    };
    renderReplacePreview();
  } catch (err) {
    if (seq !== bookSeq || jobId !== currentJobId) {
      return;
    }
    showError(replaceError, err.message);
  } finally {
    replaceSearching = false;
    if (seq === bookSeq && jobId === currentJobId) {
      updateReplaceButtons();
      if (!document.activeElement || document.activeElement === document.body) {
        replaceSearchButton.focus();
      }
    }
  }
}

function focusAfterReplace(mode) {
  if (mode === "manual") {
    replaceFindInput.focus();
    return;
  }
  if (mode === "undo") {
    const undo = replaceSection.querySelector(".replace-undo-button:not(:disabled)");
    if (undo) {
      undo.focus();
      return;
    }
  }
  if (!replaceAllRow.hidden && !replaceAllButton.disabled) {
    replaceAllButton.focus();
    return;
  }
  const button = replaceSection.querySelector(".replace-row button:not(:disabled)");
  if (button) {
    button.focus();
    return;
  }
  replaceToggle.focus();
}

async function applyReplacements(items, path, trigger, mode) {
  if (replacing || !currentJobId) {
    return;
  }
  replacing = true;
  updateReplaceButtons();
  clearError(replaceError);
  const jobId = currentJobId;
  const seq = bookSeq;
  let succeeded = false;
  try {
    const data = await apiPostJson(path, { id: jobId, items: items });
    if (seq !== bookSeq || jobId !== currentJobId) {
      return;
    }
    succeeded = true;
    if (data && data.job) {
      currentJob = data.job;
      if (data.job.id) {
        currentJobId = data.job.id;
      }
    }
    justRebuilt = false;
    replacing = false;
    if (data) {
      replaceList = normalizeReplaceList(data.list);
      replaceLoaded = true;
    }
    replacePreview = null;
    renderReplacePreview();
    renderReplacements();
    updateReplaceVisibility();
    updateOutdatedBar();
    updateStepSummaries();
    focusAfterReplace(mode);
  } catch (err) {
    if (seq !== bookSeq || jobId !== currentJobId) {
      return;
    }
    showError(replaceError, err.message);
  } finally {
    replacing = false;
    if (seq === bookSeq && jobId === currentJobId) {
      updateReplaceButtons();
      if (!succeeded && (!document.activeElement || document.activeElement === document.body) && trigger && trigger.isConnected && !trigger.disabled) {
        trigger.focus();
      }
    }
  }
}

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer);
    pollTimer = null;
  }
  if (tickTimer !== null) {
    window.clearInterval(tickTimer);
    tickTimer = null;
  }
  pollKind = null;
  pollingJobId = null;
}

function tickElapsed() {
  if (lastElapsedBase === null || pollKind === null) {
    return;
  }
  const extra = (Date.now() - lastPollAt) / 1000;
  const value = fmtDuration(lastElapsedBase + extra);
  if (pollKind === "review") {
    reviewRunEls.elapsed.textContent = value;
  } else {
    extractRunEls.elapsed.textContent = value;
  }
}

function startPolling(kind) {
  stopPolling();
  pollKind = kind;
  pollingJobId = currentJobId;
  lastPollAt = Date.now();
  pollTimer = window.setInterval(function () {
    void pollCurrentJob();
  }, 1500);
  tickTimer = window.setInterval(tickElapsed, 1000);
  void pollCurrentJob();
}

async function pollCurrentJob() {
  if (pollInFlight || !pollingJobId || !pollKind) {
    return;
  }
  pollInFlight = true;
  const kind = pollKind;
  const jobId = pollingJobId;
  const seq = bookSeq;
  try {
    const job = await apiGet("/api/job?id=" + encodeURIComponent(jobId));
    if (jobId !== currentJobId || seq !== bookSeq) {
      return;
    }
    const els = kind === "review" ? reviewRunEls : extractRunEls;
    clearError(els.error);
    currentJob = job;
    if (job && job.id) {
      currentJobId = job.id;
    }
    updateOutdatedBar();
    if (kind === "review" && job.review) {
      renderRun(job.review, reviewRunEls);
    } else if (kind === "extract" && job.extract) {
      renderRun(job.extract, extractRunEls);
    }
    const run = kind === "review" ? job.review : job.extract;
    if (run && isTerminalStatus(run.status)) {
      stopPolling();
      pollKind = null;
      onRunFinished(job, kind);
    }
  } catch (err) {
    if (jobId !== currentJobId || seq !== bookSeq) {
      return;
    }
    const els = kind === "review" ? reviewRunEls : extractRunEls;
    showError(els.error, err.message);
    if (err.status === 403) {
      setStepOpen(kind === "review" ? "review" : "progress", true);
    }
  } finally {
    pollInFlight = false;
  }
}

function onRunFinished(job, kind) {
  if (kind === "review") {
    const run = job.review;
    updateReviewStartState();
    if (run && run.result) {
      populateReviewResult(run.result);
    }
    if (job.extract && job.extract.result) {
      populateResult(job);
    }
    if (run && run.status === "done" && run.result) {
      clearError(reviewProgressError);
      foldReviewForm();
    } else if (run && (run.status === "failed" || run.status === "cancelled")) {
      showError(reviewProgressError, runErrorText(run, t("Denetim başarısız oldu.")));
      if (run.result) {
        foldReviewForm();
      } else {
        expandReviewForm();
      }
    }
  } else {
    const run = job.extract;
    if (run && run.result) {
      populateResult(job);
    }
    if (run && run.status === "done" && run.result) {
      clearError(progressError);
      setStepOpen("progress", false);
      setStepOpen("result", true);
    } else if (run && (run.status === "failed" || run.status === "cancelled")) {
      showError(progressError, runErrorText(run, t("Dönüştürme başarısız oldu.")));
      setStepOpen("progress", true);
    }
    if (job.review && job.review.result) {
      setStepOpen("review", false);
      showReview(job);
      updateReviewFormForJob();
    } else {
      reviewSection.hidden = true;
    }
  }
  typedSinceStop[kind] = false;
  if (currentJob && job && currentJob.id === job.id) {
    updateOutdatedBar();
  }
  updateStepSummaries();
  updateResumeButtons();
  updateStartButton();
  updateReviewStartState();
  updateSettingsInputsDisabled();
  updateReplaceVisibility();
  updateReplaceButtons();
  void loadReplacements();
  scheduleEstimate();
  scheduleReviewEstimate();
  void loadState(false);
}

async function cancelRun(kind) {
  const els = kind === "review" ? reviewRunEls : extractRunEls;
  if (!currentJobId) {
    return;
  }
  els.cancel.disabled = true;
  clearError(els.error);
  const jobId = currentJobId;
  const seq = bookSeq;
  try {
    const job = await apiPostJson("/api/cancel", { id: jobId });
    if (seq !== bookSeq || jobId !== currentJobId) {
      return;
    }
    currentJob = job;
    if (job && job.id) {
      currentJobId = job.id;
    }
    updateOutdatedBar();
    if (kind === "review" && job.review) {
      renderRun(job.review, reviewRunEls);
    } else if (kind === "extract" && job.extract) {
      renderRun(job.extract, extractRunEls);
    }
    const run = kind === "review" ? job.review : job.extract;
    if (run && isTerminalStatus(run.status)) {
      stopPolling();
      onRunFinished(job, kind);
    } else if (run && isActiveStatus(run.status) && pollKind !== kind) {
      startPolling(kind);
    }
  } catch (err) {
    if (seq === bookSeq && jobId === currentJobId) {
      showError(els.error, err.message);
    }
  } finally {
    if (seq === bookSeq && jobId === currentJobId) {
      const run = currentJob ? (kind === "review" ? currentJob.review : currentJob.extract) : null;
      els.cancel.disabled = !(run && run.status === "running");
      els.cancel.hidden = !(run && isActiveStatus(run.status));
    }
  }
}

function applyDefaults(defaults) {
  if (!defaults) {
    return;
  }
  if (defaults.title !== undefined && defaults.title !== null) {
    titleInput.value = String(defaults.title);
  }
  if (defaults.author !== undefined && defaults.author !== null) {
    authorInput.value = String(defaults.author);
  }
  if (defaults.epub_name !== undefined && defaults.epub_name !== null) {
    epubNameInput.value = stripEpubSuffix(defaults.epub_name);
  }
  if (defaults.lang) {
    setBookLang(defaults.lang);
  }
}

function hideUploadReady() {
  pendingUpload = null;
  uploadReady.hidden = true;
}

function showUploadReady(data) {
  pendingUpload = data;
  uploadReadyText.textContent = t("{name} yüklendi. Ayarlarını yapmak için “Aç” düğmesine basın.", { name: String(data.name || "") });
  uploadReady.hidden = false;
}

function handleUploadResponse(data) {
  hideUploadReady();
  bookSeq++;
  stopPolling();
  stopStatePolling();
  if (lastJobs.length > 0) {
    updateRunningOther(lastJobs);
  }
  resetReports();
  resetCorrections();
  resetReplace();
  justRebuilt = false;
  progressSection.hidden = true;
  resultSection.hidden = true;
  reviewSection.hidden = true;
  reviewResult.hidden = true;
  reviewProgressSection.hidden = true;
  replaceSection.hidden = true;
  clearError(progressError);
  clearError(reviewProgressError);
  byId("resume-button").hidden = true;
  byId("resume-text").hidden = true;
  byId("review-resume-button").hidden = true;
  byId("review-resume-text").hidden = true;
  byId("result-kept").hidden = true;
  byId("review-result-kept").hidden = true;
  confirmUploadInput.checked = false;
  pagesInput.value = "";
  maxCostInput.value = "";
  limitChosen = false;
  reviewMaxCostInput.value = "";
  reviewLimitChosen = false;
  resetResumeState();
  advancedDetails.open = false;
  currentJobId = data.id;
  currentJob = null;
  uploadedName = data.name ? String(data.name) : "";
  uploadedPages = Number(data.pages || 0) || 0;
  uploadInfo.textContent = t("{name} · {pages} sayfa", { name: String(data.name || ""), pages: fmtInt(data.pages || 0) });
  uploadInfo.hidden = false;
  applyDefaults(data.defaults);
  settingsSection.hidden = false;
  updateStartButton();
  scheduleEstimate();
  setStepOpen("upload", false);
  setStepOpen("settings", true);
  updatePreviousVisibility();
  updateStepSummaries();
  updateOutdatedBar();
  updateRunningOther(lastJobs);
  updateReviewStartState();
  void loadState(false);
}

function handleFile(file) {
  if (!file || uploading) {
    return;
  }
  const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
  if (!isPdf) {
    showError(uploadError, t("Lütfen bir PDF dosyası seçin."));
    pdfFileInput.value = "";
    return;
  }
  const seq = bookSeq;
  clearError(uploadError);
  uploading = true;
  uploadInfo.hidden = true;
  hideUploadReady();
  pdfFileInput.disabled = true;
  uploadProgress.hidden = false;
  uploadProgress.max = 100;
  uploadProgress.value = 0;

  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/upload?name=" + encodeURIComponent(file.name));
  xhr.setRequestHeader("X-Token", token);

  xhr.upload.addEventListener("progress", function (event) {
    if (event.lengthComputable) {
      uploadProgress.max = 100;
      uploadProgress.value = Math.round((event.loaded / event.total) * 100);
    }
  });

  xhr.addEventListener("load", function () {
    uploading = false;
    pdfFileInput.disabled = false;
    pdfFileInput.value = "";
    let data = null;
    try {
      data = JSON.parse(xhr.responseText);
    } catch (err) {
      data = null;
    }
    if (xhr.status >= 200 && xhr.status < 300 && data) {
      uploadProgress.value = 100;
      uploadProgress.hidden = true;
      if (seq === bookSeq) {
        handleUploadResponse(data);
      } else {
        showUploadReady(data);
        setStepOpen("upload", true);
        void loadState(false);
      }
    } else {
      const message = data && data.error ? String(data.error) : t("Yükleme başarısız oldu.");
      showError(uploadError, message);
    }
  });

  xhr.addEventListener("error", function () {
    uploading = false;
    pdfFileInput.disabled = false;
    pdfFileInput.value = "";
    showError(uploadError, t("Sunucuya ulaşılamıyor"));
  });

  xhr.addEventListener("abort", function () {
    uploading = false;
    pdfFileInput.disabled = false;
    pdfFileInput.value = "";
    showError(uploadError, t("Yükleme durduruldu."));
  });

  xhr.send(file);
}

async function saveKey() {
  const key = apiKeyInput.value;
  if (!key) {
    keyFormForcedOpen = true;
    updateKeyUI();
    showError(keyError, t("API anahtarı girin."));
    return;
  }
  apiKeyInput.value = "";
  clearError(keyError);
  keyMessageKind = null; refreshKeyMessage();
  keySaveButton.disabled = true;
  keyDeleteButton.disabled = true;
  try {
    const data = await apiPostJson("/api/key", { key: key });
    keySaved = Boolean(data && data.key_saved);
    keyFormForcedOpen = false;
    updateKeyUI();
    keyMessageKind = "saved"; refreshKeyMessage();
    updateStartButton();
    updateReviewStartState();
  } catch (err) {
    keyFormForcedOpen = true;
    updateKeyUI();
    showError(keyError, err.message);
  } finally {
    keySaveButton.disabled = false;
    keyDeleteButton.disabled = false;
    updateReviewStartState();
  }
}

async function deleteKey() {
  clearError(keyError);
  keyMessageKind = null; refreshKeyMessage();
  keySaveButton.disabled = true;
  keyDeleteButton.disabled = true;
  try {
    const data = await apiPostJson("/api/key-delete", {});
    keySaved = Boolean(data && data.key_saved);
    keyFormForcedOpen = false;
    apiKeyInput.value = "";
    updateKeyUI();
    keyMessageKind = "deleted"; refreshKeyMessage();
    updateStartButton();
    updateReviewStartState();
  } catch (err) {
    keyFormForcedOpen = true;
    updateKeyUI();
    showError(keyError, err.message);
  } finally {
    keySaveButton.disabled = false;
    keyDeleteButton.disabled = false;
    updateReviewStartState();
  }
}

// resume: {mode, lang, pages, max_cost} of the stopped job, when started by "Devam et"
async function startConversion(resume) {
  if (!currentJobId || starting) {
    return;
  }
  const errorEl = resume ? progressError : settingsError;
  if (!resume && getMode() !== "local" && limitMissing(limitChosen, maxCostInput)) {
    showError(settingsError, t("Tahmin hazır olmadan başlanamaz; birazdan yeniden deneyin veya bir harcama sınırı yazın."));
    return;
  }
  let maxCost = null;
  if (resume) {
    maxCost = resume.max_cost;
  } else if (getMode() !== "local") {
    maxCost = parseOptionalCost(maxCostInput.value);
  }
  if (maxCost !== null && Number.isNaN(maxCost)) {
    showError(errorEl, t("Harcama sınırını kontrol edin."));
    return;
  }
  clearError(errorEl);
  starting = true;
  updateStartButton();
  const requestedId = currentJobId;
  const seq = bookSeq;
  try {
    const job = await apiPostJson("/api/start", {
      id: requestedId,
      mode: resume ? resume.mode : getMode(),
      lang: resume ? resume.lang : langSelect.value,
      title: titleInput.value.trim(),
      author: authorInput.value.trim(),
      epub_name: stripEpubSuffix(epubNameInput.value),
      pages: resume ? resume.pages : pagesInput.value.trim(),
      max_cost: maxCost,
    });
    void loadState(false);
    resumeEstimates.extract = null;
    if (seq !== bookSeq || requestedId !== currentJobId) {
      return;
    }
    if (job && job.id) {
      currentJobId = job.id;
    }
    currentJob = job;
    updateOutdatedBar();
    if (job.epub_name) {
      epubNameInput.value = stripEpubSuffix(job.epub_name);
    }
    resetReports();
    resetCorrections();
    justRebuilt = false;
    reviewSection.hidden = true;
    reviewResult.hidden = true;
    resultSection.hidden = true;
    progressSection.hidden = false;
    updateReplaceVisibility();
    updateReplaceButtons();
    clearError(progressError);
    if (job.extract) {
      renderRun(job.extract, extractRunEls);
    }
    if (job.review) {
      reviewProgressSection.hidden = false;
      renderRun(job.review, reviewRunEls);
    }
    setStepOpen("settings", false);
    setStepOpen("progress", true);
    updateStepSummaries();
    updateResumeButtons();
    startPolling("extract");
    scrollToElement(progressSection);
  } catch (err) {
    if (seq === bookSeq && requestedId === currentJobId) {
      showError(errorEl, err.message);
    }
  } finally {
    starting = false;
    updateStartButton();
  }
}

function updateReviewModeUI(shouldFocus) {
  const mode = getReviewMode();
  reviewEmberPanel.hidden = mode !== "ember";
  reviewOtherPanel.hidden = mode !== "other";
  if (mode === "other") {
    void fetchPrompt();
  } else {
    scheduleReviewEstimate();
  }
  updateReviewStartState();
  if (shouldFocus) {
    scrollToElement(reviewSection);
  }
}

async function fetchPrompt() {
  if (promptLoaded || promptLoading) {
    return;
  }
  promptLoading = true;
  try {
    const data = await apiGet("/api/review-prompt");
    promptRaw = data && data.prompt ? String(data.prompt) : "";
    reviewPromptText.value = tServer(promptRaw);
    promptLoaded = true;
    clearError(promptError);
  } catch (err) {
    showError(promptError, err.message);
  } finally {
    promptLoading = false;
  }
}

async function copyPrompt() {
  copyMessage.hidden = true;
  copyPromptButton.disabled = true;
  const text = reviewPromptText.value;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      reviewPromptText.select();
      document.execCommand("copy");
    }
    copyMessage.textContent = t("Komut istemi kopyalandı.");
    copyMessage.hidden = false;
  } catch (err) {
    showError(promptError, t("Komut istemi kopyalanamadı."));
  } finally {
    copyPromptButton.disabled = false;
  }
}

async function startReview(overrides) {
  if (!currentJobId || reviewing) {
    return;
  }
  const errorEl = overrides ? reviewProgressError : reviewError;
  if (currentJob && currentJob.mode === "local" && !confirmUploadInput.checked) {
    showError(errorEl, t("Devam etmek için onay kutusunu işaretleyin."));
    return;
  }
  const sampleValue = overrides ? overrides.sample : getSample();
  let maxCost;
  if (overrides) {
    maxCost = overrides.max_cost;
  } else {
    if (limitMissing(reviewLimitChosen, reviewMaxCostInput)) {
      showError(errorEl, t("Tahmin hazır olmadan başlanamaz; birazdan yeniden deneyin veya bir harcama sınırı yazın."));
      return;
    }
    maxCost = parseOptionalCost(reviewMaxCostInput.value);
  }
  if (maxCost !== null && Number.isNaN(maxCost)) {
    showError(errorEl, t("Harcama sınırını kontrol edin."));
    return;
  }
  clearError(errorEl);
  const confirmUpload = Boolean(confirmUploadInput.checked);
  confirmUploadInput.checked = false;
  reviewing = true;
  updateReviewStartState();
  const requestedId = currentJobId;
  const seq = bookSeq;
  try {
    const job = await apiPostJson("/api/review", {
      id: requestedId,
      sample: sampleValue,
      max_cost: maxCost,
      confirm_upload: confirmUpload,
    });
    void loadState(false);
    resumeEstimates.review = null;
    if (seq !== bookSeq || requestedId !== currentJobId) {
      return;
    }
    if (job && job.id) {
      currentJobId = job.id;
    }
    currentJob = job;
    confirmUploadInput.checked = false;
    updateOutdatedBar();
    reportState.review.loaded = false;
    reportState.review.raw = null;
    reportEls.review.text.textContent = "";
    reportEls.review.details.open = false;
    clearError(reportEls.review.error);
    reviewResult.hidden = true;
    reviewProgressSection.hidden = false;
    clearError(reviewProgressError);
    if (job.review) {
      renderRun(job.review, reviewRunEls);
    }
    foldReviewForm();
    updateStepSummaries();
    updateResumeButtons();
    startPolling("review");
    scrollToElement(reviewProgressSection);
  } catch (err) {
    if (seq === bookSeq && requestedId === currentJobId) {
      showError(errorEl, err.message);
    }
  } finally {
    reviewing = false;
    updateReviewStartState();
  }
}

// Resuming is the same run: mode, language and pages come from the job. Title, author and
// EPUB name are what the form says.
function resumeConversion() {
  const job = currentJob;
  if (!job) {
    return;
  }
  const limit = limitForResume("extract", progressError);
  if (limit === undefined) {
    return;
  }
  if (job.mode) {
    setMode(job.mode);
  }
  if (job.lang) {
    setBookLang(job.lang);
  }
  maxCostInput.value = limit === null ? "" : String(limit);
  limitChosen = true;
  void startConversion({
    mode: getMode(),
    lang: langSelect.value,
    pages: job.pages !== undefined && job.pages !== null ? String(job.pages) : "",
    max_cost: getMode() === "local" ? null : limit,
  });
}

function resumeReview() {
  const job = currentJob;
  const run = job ? job.review : null;
  if (!job || !run) {
    return;
  }
  const limit = limitForResume("review", reviewProgressError);
  if (limit === undefined) {
    return;
  }
  if (job.mode === "local") {
    confirmUploadInput.checked = false;
    expandReviewForm();
    if (run.sample !== null && run.sample !== undefined) {
      const radios = document.querySelectorAll('input[name="sample"]');
      for (const radio of radios) {
        if (Number(radio.value) === Number(run.sample)) {
          radio.checked = true;
        }
      }
    }
    reviewMaxCostInput.value = limit === null ? "" : String(limit);
    reviewLimitChosen = true;
    updateReviewStartState();
    scheduleReviewEstimate();
    scrollToElement(reviewSection);
    confirmUploadInput.focus();
    return;
  }
  void startReview({ sample: resumeSample(run), max_cost: limit });
}

async function rebuildEpub() {
  if (!currentJobId || rebuilding) {
    return;
  }
  rebuilding = true;
  rebuildButton.disabled = true;
  rebuildButton.textContent = t("Güncelleniyor…");
  clearError(rebuildError);
  const previousJob = currentJob;
  const requestedId = currentJobId;
  let failure = null;
  try {
    const job = await apiPostJson("/api/rebuild", { id: requestedId });
    if (requestedId !== currentJobId) {
      return;
    }
    if (job && job.id) {
      currentJobId = job.id;
    }
    currentJob = job;
    if (!job || !job.review || !job.review.result || !Array.isArray(job.review.result.findings)) {
      currentJob = Object.assign({}, previousJob, job, {
        extract: job && job.extract ? job.extract : previousJob && previousJob.extract,
        review: job && job.review && job.review.result ? job.review : previousJob && previousJob.review,
        epub_outdated: job && job.epub_outdated !== undefined ? job.epub_outdated : false,
      });
    }
    justRebuilt = true;
    if (currentJob && currentJob.extract && currentJob.extract.result) {
      populateResult(currentJob);
    }
    updateOutdatedBar();
    updateStepSummaries();
    updateReplaceVisibility();
    void loadReplacements();
    scheduleEstimate();
    scheduleReviewEstimate();
  } catch (err) {
    failure = err;
  } finally {
    rebuilding = false;
    rebuildButton.disabled = false;
    rebuildButton.textContent = t("EPUB'ı güncelle");
    updateOutdatedBar();
  }
  if (failure && requestedId === currentJobId) {
    showError(rebuildError, failure.message);
  }
}

// The reports use a small part of Markdown: headings, lists, tables and `code`.
// Built from text nodes only, so nothing in a report can become HTML.
function appendBoldText(parent, text) {
  text.split("**").forEach(function (part, index, parts) {
    if (index % 2 === 1 && index < parts.length - 1) {
      const strong = document.createElement("strong");
      strong.textContent = part;
      parent.appendChild(strong);
    } else if (part || index % 2 === 1) {
      parent.appendChild(document.createTextNode((index % 2 === 1 ? "**" : "") + part));
    }
  });
}

function appendReportText(parent, text) {
  text.split("`").forEach(function (part, index, parts) {
    if (index % 2 === 1 && index < parts.length - 1) {
      const code = document.createElement("code");
      code.textContent = part;
      parent.appendChild(code);
    } else {
      appendBoldText(parent, (index % 2 === 1 ? "`" : "") + part);
    }
  });
}

function reportTableCells(line) {
  return line.trim().replace(/^\|/, "").replace(/(^|[^\\])\|$/, "$1").split(/(?<!\\)\|/).map(function (cell) {
    return cell.trim().replace(/\\\|/g, "|");
  });
}

function renderReport(target, text) {
  target.replaceChildren();
  let list = null;
  let body = null;
  let columns = 0;
  function add(parent, tag, content) {
    const element = document.createElement(tag);
    if (content !== undefined) {
      appendReportText(element, content);
    }
    parent.appendChild(element);
    return element;
  }
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("|")) {
      list = null;
      const cells = reportTableCells(line);
      if (!body) {
        const wrap = add(target, "div");
        wrap.className = "table-wrap";
        const table = add(wrap, "table");
        const row = add(add(table, "thead"), "tr");
        for (const cell of cells) {
          add(row, "th", cell).scope = "col";
        }
        columns = cells.length;
        body = add(table, "tbody");
        if (/^\|[\s|:-]+$/.test(lines[i + 1] || "")) {
          i++;
        }
      } else {
        const row = add(body, "tr");
        for (let c = 0; c < columns; c++) {
          add(row, "td", cells[c] || "");
        }
      }
      continue;
    }
    body = null;
    const item = /^(\s*)- (.*)$/.exec(line);
    if (item) {
      if (!list) {
        list = add(target, "ul");
      }
      let parent = list;
      if (item[1].length >= 2 && list.lastElementChild) {
        const last = list.lastElementChild;
        parent = last.lastElementChild && last.lastElementChild.tagName === "UL" ? last.lastElementChild : add(last, "ul");
      }
      add(parent, "li", item[2]);
      continue;
    }
    list = null;
    const heading = /^(#+) (.*)$/.exec(line);
    if (heading) {
      add(target, heading[1].length === 1 ? "h4" : "h5", heading[2]);
    } else if (line.trim()) {
      add(target, "p", line.trim());
    }
  }
}

async function loadReport(kind) {
  const state = reportState[kind];
  const els = reportEls[kind];
  if (state.loaded || state.loading || !currentJobId) {
    return;
  }
  state.loading = true;
  const jobId = currentJobId;
  const seq = bookSeq;
  clearError(els.error);
  els.text.textContent = t("Yükleniyor…");
  try {
    let response;
    try {
      response = await fetch("/api/report?id=" + encodeURIComponent(jobId) + "&kind=" + encodeURIComponent(kind), {
        method: "GET",
        headers: { "X-Token": token },
      });
    } catch (err) {
      throw new Error(t("Sunucuya ulaşılamıyor"));
    }
    const text = await response.text();
    if (jobId !== currentJobId || seq !== bookSeq) {
      return;
    }
    if (!response.ok) {
      let message = t("Rapor alınamadı.");
      try {
        const data = JSON.parse(text);
        if (data && data.error) {
          message = String(data.error);
        }
      } catch (err) {
        message = t("Rapor alınamadı.");
      }
      throw new Error(message);
    }
    state.raw = text;
    renderReport(els.text, reportTextFor(text));
    state.loaded = true;
  } catch (err) {
    if (jobId !== currentJobId || seq !== bookSeq) {
      return;
    }
    els.text.textContent = "";
    showError(els.error, err.message);
  } finally {
    state.loading = false;
  }
}

keyChangeButton.addEventListener("click", function () {
  openKeyForm();
});

startKeyButton.addEventListener("click", function () {
  openKeyForm();
});

reviewKeyButton.addEventListener("click", function () {
  openKeyForm();
});

runningOtherOpen.addEventListener("click", function () {
  if (runningOtherJob) {
    void openJobById(runningOtherJob, runningOtherFallback);
  }
});

keySaveButton.addEventListener("click", function () {
  void saveKey();
});

keyDeleteButton.addEventListener("click", function () {
  void deleteKey();
});

apiKeyInput.addEventListener("keydown", function (event) {
  if (event.key === "Enter") {
    event.preventDefault();
    void saveKey();
  }
});

uploadReadyButton.addEventListener("click", function () {
  if (pendingUpload) {
    handleUploadResponse(pendingUpload);
  }
});

pdfFileInput.addEventListener("change", function () {
  const file = pdfFileInput.files && pdfFileInput.files[0] ? pdfFileInput.files[0] : null;
  handleFile(file);
});

dropArea.addEventListener("click", function (event) {
  if (event.target === dropArea) {
    pdfFileInput.click();
  }
});

dropArea.addEventListener("keydown", function (event) {
  if (event.target !== dropArea) {
    return;
  }
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    pdfFileInput.click();
  }
});

dropArea.addEventListener("dragover", function (event) {
  event.preventDefault();
  dropArea.classList.add("drag-over");
});

dropArea.addEventListener("dragleave", function () {
  dropArea.classList.remove("drag-over");
});

dropArea.addEventListener("drop", function (event) {
  event.preventDefault();
  dropArea.classList.remove("drag-over");
  const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0] ? event.dataTransfer.files[0] : null;
  handleFile(file);
});

for (const stepName of Object.keys(stepEls)) {
  const step = stepEls[stepName];
  step.toggle.addEventListener("click", function () {
    setStepOpen(stepName, !isStepOpen(stepName));
  });
}

replaceToggle.addEventListener("click", function () {
  if (isStepOpen("replace")) {
    void loadReplacements();
  }
});

replaceAllButton.addEventListener("click", function () {
  const items = replaceList.suggestions.flatMap(suggestionItems);
  void applyReplacements(items, "/api/replace", replaceAllButton, "suggest");
});

replaceSearchButton.addEventListener("click", function () {
  void searchReplace();
});

replaceFindInput.addEventListener("keydown", function (event) {
  if (event.key === "Enter") {
    event.preventDefault();
    void searchReplace();
  }
});

replaceFindInput.addEventListener("input", function () {
  updateReplaceButtons();
});

replaceNewInput.addEventListener("input", function () {
  updateReplaceButtons();
});

replaceManualButton.addEventListener("click", function () {
  if (!replacePreview) {
    return;
  }
  void applyReplacements(
    [{ find: replacePreview.find, replace: replaceNewInput.value }],
    "/api/replace",
    replaceManualButton,
    "manual"
  );
});

const modeRadios = document.querySelectorAll('input[name="mode"]');
for (const radio of modeRadios) {
  radio.addEventListener("change", function () {
    updateStartButton();
    updateStepSummaries();
    suggestLimitAgain();
    scheduleEstimate();
  });
}

langSelect.addEventListener("change", function () {
  updateStepSummaries();
  suggestLimitAgain();
  scheduleEstimate();
});

pagesInput.addEventListener("input", function () {
  suggestLimitAgain();
  scheduleEstimate();
});

startButton.addEventListener("click", function () {
  void startConversion();
});

extractRunEls.cancel.addEventListener("click", function () {
  void cancelRun("extract");
});

byId("resume-button").addEventListener("click", function () {
  resumeConversion();
});

reviewRunEls.cancel.addEventListener("click", function () {
  void cancelRun("review");
});

byId("review-resume-button").addEventListener("click", function () {
  resumeReview();
});

reviewOpenButton.addEventListener("click", function () {
  setStepOpen("result", false);
  setStepOpen("review", true);
  updateReviewModeUI(false);
  updateReviewFormForJob();
  scrollToElement(reviewSection);
});

reviewAgainButton.addEventListener("click", function () {
  expandReviewForm();
  scheduleReviewEstimate();
  scheduleEstimate();
});

const reviewModeRadios = document.querySelectorAll('input[name="review-mode"]');
for (const radio of reviewModeRadios) {
  radio.addEventListener("change", function () {
    updateReviewModeUI(false);
  });
}

const sampleRadios = document.querySelectorAll('input[name="sample"]');
for (const radio of sampleRadios) {
  radio.addEventListener("change", function () {
    scheduleReviewEstimate();
  });
}

confirmUploadInput.addEventListener("change", function () {
  updateReviewStartState();
});

reviewStartButton.addEventListener("click", function () {
  void startReview();
});

rebuildButton.addEventListener("click", function () {
  void rebuildEpub();
});

copyPromptButton.addEventListener("click", function () {
  void copyPrompt();
});

reportEls.extract.details.addEventListener("toggle", function () {
  if (reportEls.extract.details.open) {
    void loadReport("extract");
  }
});

reportEls.review.details.addEventListener("toggle", function () {
  if (reportEls.review.details.open) {
    void loadReport("review");
  }
});

correctionMarksDetails.addEventListener("toggle", function () {
  if (correctionMarksDetails.open) {
    renderMarksCards();
  }
});

correctionMarksSummary.addEventListener("click", function () {
  renderMarksCards();
});

for (const container of [correctionCards, correctionWeakCards, correctionMarksCards]) {
  container.addEventListener("click", function (event) {
    const button = event.target.closest ? event.target.closest("button[data-action]") : null;
    if (!button) {
      return;
    }
    const card = button.closest(".correction-card");
    if (!card) {
      return;
    }
    if (button.dataset.action === "fix") {
      handleFixCard(card);
    } else if (button.dataset.action === "skip") {
      handleSkipCard(card);
    } else if (button.dataset.action === "undo") {
      handleUndoCard(card);
    }
  });

  container.addEventListener("keydown", function (event) {
    const card = event.target.closest ? event.target.closest(".correction-card") : null;
    if (!card) {
      return;
    }
    const target = event.target;
    const tag = target && target.tagName ? target.tagName : "";
    const inInput = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
    if (inInput) {
      if (event.key === "Enter") {
        event.preventDefault();
        handleFixCard(card);
      }
      return;
    }
    if (event.metaKey || event.ctrlKey || event.altKey) {
      return;
    }
    const key = String(event.key || "").toLowerCase();
    if (key === "d") {
      event.preventDefault();
      handleFixCard(card);
    } else if (key === "g") {
      event.preventDefault();
      handleSkipCard(card);
    }
  });
}

function refreshEstimateDisplay(els, data, isLocal) {
  if (!els.loading.hidden) {
    els.loading.textContent = t("Hesaplanıyor…");
    return;
  }
  if (errorOriginals.has(els.error)) {
    return;
  }
  if (data) {
    renderEstimate(data, els, { local: isLocal });
  }
}

function refreshLocalizedTexts() {
  translatePage(document);
  const rebuildOriginal = errorOriginals.get(rebuildError);
  updateKeyUI();
  ollamaStatus.textContent = ollamaReady ? t("Ollama hazır") : t("Ollama hazır değil");
  refreshKeyMessage();
  if (!copyMessage.hidden) {
    copyMessage.textContent = t("Komut istemi kopyalandı.");
  }
  if (promptLoaded) {
    reviewPromptText.value = tServer(promptRaw);
  }
  if (!uploadInfo.hidden) {
    uploadInfo.textContent = t("{name} · {pages} sayfa", { name: uploadedName, pages: fmtInt(uploadedPages) });
  }
  if (pendingUpload) {
    showUploadReady(pendingUpload);
  }
  updateStartButton();
  updateReviewStartState();
  updateStepSummaries();
  renderJobs(lastJobs);
  updateRunningOther(lastJobs);
  refreshEstimateDisplay(estimateEls, lastEstimateData, lastEstimateLocal);
  refreshEstimateDisplay(reviewEstimateEls, lastReviewEstimateData, false);
  if (currentJob && currentJob.extract) {
    renderRun(currentJob.extract, extractRunEls);
  }
  if (currentJob && currentJob.review) {
    renderRun(currentJob.review, reviewRunEls);
  }
  if (currentJob && currentJob.extract && currentJob.extract.result) {
    populateResult(currentJob);
  }
  refreshCorrectionSummaries();
  refreshReviewResultTexts();
  updateCorrectionCounter();
  if (!reviewFormSummary.hidden) {
    reviewFormSummaryText.textContent = reviewFormSummaryLabel();
  }
  updateOutdatedBar();
  renderReplacements();
  renderReplacePreview();
  updateReplaceButtons();
  if (rebuildOriginal) {
    showError(rebuildError, rebuildOriginal);
  }
  for (const kind of ["extract", "review"]) {
    const state = reportState[kind];
    const els = reportEls[kind];
    if (state.loaded && state.raw !== null) {
      renderReport(els.text, reportTextFor(state.raw));
    } else if (state.loading) {
      els.text.textContent = t("Yükleniyor…");
    }
  }
  updateResumeButtons();
  refreshErrors();
}

// A limit that only came with an opened job gives way to the suggestion when the settings change.
function suggestLimitAgain() {
  if (!limitTyped) {
    limitChosen = false;
  }
}

maxCostInput.addEventListener("input", function () {
  limitChosen = true;
  limitTyped = true;
  typedSinceStop.extract = true;
  updateResumeButtons();
});

reviewMaxCostInput.addEventListener("input", function () {
  reviewLimitChosen = true;
  typedSinceStop.review = true;
  updateResumeButtons();
});

byId("lang-tr").addEventListener("click", function () {
  setLang("tr");
});

byId("lang-en").addEventListener("click", function () {
  setLang("en");
});

byId("theme-light").addEventListener("click", function () {
  setTheme("light");
});

byId("theme-dark").addEventListener("click", function () {
  setTheme("dark");
});

document.addEventListener("i18n:change", function () {
  refreshLocalizedTexts();
});

translatePage(document);
updateKeyUI();
updatePreviousVisibility();
updateReplaceVisibility();
updateStepSummaries();
updateStartButton();
updateReviewStartState();
updateOutdatedBar();
updateResumeButtons();
updateSettingsInputsDisabled();
void loadState(true);
