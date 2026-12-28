"use strict";

const $ = id => document.getElementById(id);
const examples = [...document.querySelectorAll(".examples button")];
const reviewLabels = {evidence:"Review sources", pending: "Awaiting review", approved: "Approved", rejected: "Rejected"};
const method = {extractive: "Extractive draft", ollama: "Local model", insufficient: "No match"};
let skills = [];
const question = $("question");
// Retain unsent edits while switching between runs in this tab.
const edits = new Map();
$("edit").addEventListener("input", () => {
  if (current?.status === "pending") edits.set(current.id, $("edit").value);
});
let current = null;
let busy = false;
let runs = [];
let announceTimer;
let revision = 0;

async function request(path, data) {
  const options = data ? {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data)
  } : {};
  const response = await fetch("/api/" + path, {cache: "no-store", ...options});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed. Try again.");
  return result;
}

function node(tag, text, className) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (className) el.className = className;
  return el;
}

function announce(text) {
  clearTimeout(announceTimer);
  $("notice").textContent = text;
  announceTimer = setTimeout(() => { $("notice").textContent = ""; }, 3600);
}

function error(message) {
  $("banner").hidden = !message;
  $("banner").textContent = message || "";
  if (message) $("banner").scrollIntoView({block: "nearest"});
}

function lock(value) {
  busy = value;
  for (const button of document.querySelectorAll("button")) button.disabled = busy;
  question.readOnly = busy;
  $("edit").readOnly = busy;
  $("model-select").disabled = $("skill").disabled = busy;
  $("results").setAttribute("aria-busy", String(value));
}

function dateText(value) {
  const date = new Date(value);
  return isNaN(date) ? "" : date.toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit"
  });
}

function reviewLabel(item) {
  return item.mode === "insufficient" ? "No match" : reviewLabels[item.status];
}

function focusDraft() {
  $("heading").focus({preventScroll: true});
  $("results").scrollIntoView({block: "start"});
}

function renderHistory() {
  const history = $("history");
  history.replaceChildren();
  if (!runs.length) {
    history.append(node("p", "Your saved drafts will appear here.", "hint"));
  }
  for (const item of runs) {
    const button = node("button", item.question);
    button.append(node("small", dateText(item.created_at) + " – " + reviewLabel(item)));
    button.disabled = busy;
    if (item.id === current?.id) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => {
      error("");
      question.value = item.question;
      render(item);
      focusDraft();
    });
    history.append(button);
  }
}

async function reloadHistory() {
  const ticket = ++revision;
  try {
    const data = await request("history");
    if (ticket !== revision) return;
    runs = data.items;
    const latest = runs.find(item => item.id === current?.id);
    if (latest && !busy && latest.status !== current.status) render(latest);
    else renderHistory();
  } catch (e) {
    if (ticket === revision) error("Could not load past runs. " + e.message);
  }
}

function showEvidence(item) {
  const sources = $("sources");
  const answer = $("answer");
  const refs = new Map();
  sources.replaceChildren();
  answer.replaceChildren();
  $("count").textContent = String(item.sources.length);
  if (!item.sources.length) {
    sources.append(node("p", "No relevant passage found. Try a service name or specific symptom.", "hint"));
  }
  for (const source of item.sources) {
    const details = document.createElement("details");
    const summary = node("summary", [source.id, source.title, source.section].join(" / "));
    details.open = item.status === "evidence";
    details.append(summary, node("p", source.text));
    sources.append(details);
    if (!refs.has(source.id)) refs.set(source.id, []);
    refs.get(source.id).push(details);
  }
  // Only make references interactive if the API returned that evidence.
  for (const part of item.answer.split(/(\[RB-\d+\])/g)) {
    const id = part.slice(1, -1);
    if (!part.startsWith("[") || !refs.has(id)) {
      answer.append(document.createTextNode(part));
      continue;
    }
    const cite = node("button", part, "cite");
    cite.setAttribute("aria-label", "Show source " + id);
    cite.addEventListener("click", () => {
      const passages = refs.get(id);
      for (const entry of passages) entry.open = true;
      passages[0].querySelector("summary").focus({preventScroll: true});
      passages[0].scrollIntoView({block: "center"});
    });
    answer.append(cite);
  }
}

function render(item) {
  current = item;
  $("empty").hidden = Boolean(item);
  $("loading").hidden = true;
  $("result").hidden = !item;
  $("badge").hidden = !item;
  renderHistory();
  $("heading").textContent = !item || item.status === "evidence" ? "Source review" : "Response draft";
  if (!item) return;
  const insufficient = item.mode === "insufficient" || item.sources.length === 0;
  $("subject").textContent = item.question;
  $("badge").textContent = reviewLabel(item);
  $("badge").className = "badge " + item.status;
  $("warning").hidden = !item.warning;
  $("warning").textContent = item.warning || "";
  const evidence = item.status === "evidence" && !insufficient;
  const draft = item.status === "pending" && !insufficient;
  const skill = skills.find(entry => entry.id === item.skill);
  $("meta").textContent = ["Run " + item.id, dateText(item.created_at), skill?.title || item.skill, item.model, evidence ? null : method[item.mode]].filter(Boolean).join(" / ");
  $("copy").hidden = evidence || insufficient;
  $("answer").hidden = draft;
  $("editor").hidden = !draft;
  $("edit").value = draft ? (edits.get(item.id) ?? item.answer) : "";
  if (!draft) edits.delete(item.id);
  $("reject").querySelector("span").textContent = evidence ? "Reject sources" : "Reject";
  $("approve").querySelector("span").textContent = evidence ? "Generate draft" : "Approve";
  const sourcePanel = document.querySelector(".sources");
  if (evidence) $("answer").after(sourcePanel);
  else $("review-note").after(sourcePanel);
  $("decisions").hidden = !(evidence || draft);
  $("review-note").textContent = insufficient
    ? "Review is unavailable without supporting evidence."
    : evidence ? "Generate a draft only if the selected passages support the incident."
      : item.status === "pending"
      ? "Check the sources before approval. Review decisions are final and do not run any commands."
      : "Review complete. Your decision is saved locally.";
  showEvidence(item);
}

function save(item) {
  ++revision;
  runs = [item, ...runs.filter(run => run.id !== item.id)].sort((a,b) => b.id - a.id);
  render(item);
}

$("form").addEventListener("submit", async event => {
  event.preventDefault();
  if (busy) return;
  const input = question.value.trim();
  if (!input) {
    question.focus();
    error("Enter an incident or choose an example.");
    return;
  }
  error("");
  lock(true);
  $("submit-label").textContent = "Finding sources…";
  $("loading").lastChild.textContent = "Searching local runbooks…";
  $("empty").hidden = $("result").hidden = $("badge").hidden = true;
  $("loading").hidden = false;
  try {
    const item = await request("ask", {question: input, model: $("model-select").value, skill: $("skill").value});
    save(item);
    focusDraft();
    announce(item.mode === "insufficient" ? "No supporting evidence found" : "Sources ready for review");
    reloadHistory();
  } catch (e) {
    render(current);
    error(e.message);
  } finally {
    $("submit-label").textContent = "Find sources";
    lock(false);
  }
});

async function review(decision) {
  if (busy || !current || current.mode === "insufficient" || !current.sources.length || !["pending", "evidence"].includes(current.status)) return;
  const evidence = current.status === "evidence";
  const generate = evidence && decision === "approved";
  const answer = $("edit").value.trim();
  if (!evidence && !answer && decision === "approved") {
    $("edit").focus();
    announce("Enter the draft before approving.");
    return;
  }
  lock(true);
  error("");
  try {
    if (generate) $("approve").querySelector("span").textContent = "Generating…";
    const updated = generate
      ? await request("generate", {id: current.id})
      : await request("review", {id: current.id, decision, ...(!evidence && {answer})});
    save(updated);
    announce(generate ? "Draft ready. Edit and review before approval." : "Review saved. " + reviewLabel(updated) + ".");
    focusDraft();
  } catch (e) {
    error(e.message);
  } finally {
    if (generate && current.status === "evidence") $("approve").querySelector("span").textContent = "Generate draft";
    lock(false);
    reloadHistory();
  }
}

$("approve").addEventListener("click", () => review("approved"));
$("reject").addEventListener("click", () => review("rejected"));
$("refresh").addEventListener("click", () => { error(""); reloadHistory(); });
$("new").addEventListener("click", () => {
  question.value = "";
  error("");
  render(null);
  question.focus();
});
$("copy").addEventListener("click", async () => {
  if (!current) return;
  try {
    await navigator.clipboard.writeText(current.status === "pending" ? $("edit").value : current.answer);
    announce("Draft copied");
  } catch {
    const selection = window.getSelection();
    if (current.status === "pending") $("edit").select();
    else selection.selectAllChildren($("answer"));
    announce("Draft selected. Use your device’s copy command.");
  }
});
for (const example of examples) {
  example.addEventListener("click", () => {
    error("");
    question.value = example.textContent.trim();
    render(null);
    question.focus();
  });
}
question.addEventListener("keydown", event => {
  if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && !busy) {
    event.preventDefault();
    $("form").requestSubmit();
  }
});
if (/Mac|iPhone|iPad/.test(navigator.platform)) $("key").textContent = "⌘ ↵";
request("status").then(status => {
  $("library").textContent = status.documents + " runbooks / " + status.passages + " passages";
  skills = status.skills || [];
  for (const skill of skills) $("skill").add(new Option(skill.title, skill.id));
  const help = () => { $("skill-help").textContent = skills.find(skill => skill.id === $("skill").value)?.description || ""; };
  $("skill").addEventListener("change", help);
  help();
  const models = status.models || [];
  for (const name of models) $("model-select").add(new Option(name, name));
  if (models.includes(status.model)) $("model-select").value = status.model;
  $("model").textContent = models.length ? models.length + " local model" + (models.length === 1 ? "" : "s") : "Offline extractive";
  $("model").hidden = false;
}).catch(() => {
  $("library").textContent = "Library unavailable";
  error("Unable to read the local library. Check the server and refresh.");
});
reloadHistory();
