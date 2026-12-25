// Phone page for the challan checker. The server keeps nothing, so this page holds the case.
const $ = (id) => document.getElementById(id);
// Everything between these marks, and every data-t text in index.html, is translated by translate_ui.py.
// TEXT START
const TYPES = ["scooter", "motorcycle", "car", "auto rickshaw", "van", "bus", "truck", "tractor", "unknown"];
const COLOURS = ["black", "white", "grey", "red", "blue", "green", "yellow", "orange", "brown", "unknown"];
const DETAILS = { plate: "Vehicle number on the challan", number: "Challan number", offence: "Offence", place: "Place", issue_date: "Date of issue", amount: "Amount in rupees" };
const VERDICTS = {
  likely_wrong: ["This looks wrong", "bad"], can_contest: ["You can object to this", "bad"], look_closer: ["Look closer", "wait"],
  need_proof: ["You need proof", "wait"], unclear: ["Not clear yet", "wait"], looks_correct: ["This looks correct", "good"],
};
const RESULTS = { match: "Same", mismatch: "Different", close: "Almost the same", unknown: "Cannot tell" };
const CHECKS = { challan_plate: "Number on the challan", photo_plate: "Number in the photo", type: "Vehicle type", colour: "Colour" };
const SAY = {
  photo: "Offence photo", mine: "Your vehicle", plate: "Number plate", type: "Vehicle type", colour: "Colour",
  start: "Start speaking", stop: "Stop and check", answer: "Answer the question", ask: "Tell me what is wrong",
  reading: "Reading the photos. This can take a minute.", checking: "Checking", translating: "Translating",
  heard: "You said:", listen: "Listen", close: "Close", typeIt: "Type the number", copy: "Copy the letter", copied: "Copied",
  offline: "No connection. Check your internet and try again.", failed: "Something went wrong. Please try again.",
  badPhoto: "This photo could not be opened. Try a JPG or PNG.", noMic: "The microphone is blocked. Allow it in your browser, or type instead.",
};
// TEXT END
const MARKS = { match: "\u2713", mismatch: "\u2715", close: "\u2248", unknown: "?" };
const files = {};
let words = {}, facts = null, answer = null, pending = {}, recorder = null;

const t = (english) => words[$("language").value]?.[english] || english;

function showLanguage() {
  document.documentElement.lang = $("language").value.slice(0, 2).replace("od", "or");
  document.querySelectorAll("[data-t]").forEach((el) => {
    el.dataset.t ||= el.textContent;
    el.textContent = t(el.dataset.t);
  });
  $("record").lastElementChild.textContent = t(recorder ? SAY.stop : SAY.start);
  $("typed").setAttribute("aria-label", t(SAY.ask));
  $("listen").setAttribute("aria-label", t(SAY.listen));
  $("offence-photo").alt = t(SAY.photo);
  document.querySelectorAll("[data-close]").forEach((button) => button.setAttribute("aria-label", t(SAY.close)));
  if (facts) drawFacts();
  if (answer) drawAnswer();
}

function setText(el, english) {
  el.dataset.t = english;
  el.textContent = t(english);
}

// Go to a step and remember it, so the phone's back button goes one step back instead of leaving.
function show(...steps) {
  if (document.body.dataset.step === steps[0]) history.replaceState(steps, "");
  else history.pushState(steps, "");
  display(steps);
}

// The answer and the next question can share the screen.
function display(steps) {
  document.body.dataset.step = steps[0];
  for (const step of ["photos", "facts", "answer", "speak"]) $(`step-${step}`).hidden = !steps.includes(step);
  $("again").hidden = steps[0] !== "answer";
  closeSheets();
}

function closeSheets() {
  document.querySelectorAll("dialog[open]").forEach((sheet) => sheet.close());
}

function fail(english) {
  setText($("error"), english);
  $("error").showPopover();
}

function busy(text) {
  setText($("status"), text || "");
  $("status").togglePopover(Boolean(text));
  document.querySelectorAll("button").forEach((b) => (b.disabled = Boolean(text)));
  $("read").disabled = Boolean(text) || !(files.challan && files.mine);
}

async function post(url, fields, message) {
  $("error").hidePopover();
  busy(message);
  try {
    const body = new FormData();
    for (const [key, value] of Object.entries(fields)) if (value) body.append(key, value);
    const response = await fetch(url, { method: "POST", body });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : SAY.failed);
    return data;
  } catch (error) {
    fail(error instanceof TypeError ? SAY.offline : error.message);
    return null;
  } finally {
    busy("");
  }
}

// Shrink photos before upload. This also turns iPhone HEIC photos into JPEG.
async function shrink(file) {
  if (file.type === "application/pdf") return file;
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 1800 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.9));
  return new File([blob], "photo.jpg", { type: "image/jpeg" });
}

async function setFile(slot, file) {
  $("error").hidePopover();
  const box = $(slot).closest(".picker"), image = box.querySelector("img");
  delete files[slot];
  image.hidden = true;
  box.classList.remove("filled");
  if (file) {
    try {
      files[slot] = await shrink(file);
      box.classList.add("filled");
      if (file.type !== "application/pdf") {
        image.src = URL.createObjectURL(files[slot]);
        image.hidden = false;
      }
    } catch {
      fail(SAY.badPhoto);
    }
  }
  busy("");
}

function field(label, value, options, onChange) {
  const wrap = document.createElement("label");
  wrap.className = "field";
  wrap.textContent = label;
  const input = document.createElement(options ? "select" : "input");
  if (options) for (const option of options) input.add(new Option(t(option), option));
  input.value = value;
  input.addEventListener("input", () => onChange(input.value));
  wrap.append(input);
  return wrap;
}

// The photo above makes these values clear, so their names are only for screen readers.
function bare(name, ...rest) {
  const input = field("", ...rest);
  input.lastChild.setAttribute("aria-label", t(name));
  return input;
}

function drawFacts() {
  const change = (part, key) => (value) => { facts[part][key] = value; facts.zoomed_in = false; };
  $("several").hidden = !facts.photo.several;
  $("vehicles").replaceChildren(...[["photo", files.offence || files.challan], ["mine", files.mine]].map(([part, file]) => {
    const column = document.createElement("div"), heading = document.createElement("h3"), image = new Image();
    heading.textContent = image.alt = t(SAY[part]);
    image.src = URL.createObjectURL(file);
    image.addEventListener("click", () => window.open(image.src));
    const plate = bare(SAY.plate, facts[part].plate, null, change(part, "plate"));
    plate.lastChild.placeholder = t(SAY.typeIt); // Seen when the plate could not be read for certain.
    column.append(heading, image, plate,
      bare(SAY.type, facts[part].type, TYPES, change(part, "type")), bare(SAY.colour, facts[part].colour, COLOURS, change(part, "colour")));
    return column;
  }));
  $("details").replaceChildren(...Object.entries(DETAILS).map(([key, label]) => {
    const row = field(t(label), facts.challan[key], null, change("challan", key));
    if (key === "issue_date") { row.lastChild.type = "date"; row.lastChild.value = facts.challan[key]; }
    return row;
  }));
}

function askFirst() {
  pending = {};
  setText($("ask"), SAY.ask);
  $("ask-hint").hidden = $("silent").hidden = false;
}

function plateRow(label, plate, other) {
  const row = document.createElement("div"), name = document.createElement("small"), view = document.createElement("div");
  row.className = "plate-row";
  view.className = "plate";
  name.textContent = label;
  [...plate].forEach((letter, i) => {
    const cell = document.createElement("i");
    cell.textContent = letter;
    if (letter !== other[i]) cell.className = "diff";
    view.append(cell);
  });
  row.append(name, view);
  return row;
}

// Draw the answer in the chosen language. Runs again when the language changes.
function drawAnswer() {
  const [title, tone] = VERDICTS[answer.verdict];
  const heading = document.createElement("h2");
  heading.className = `verdict ${tone}`;
  heading.textContent = t(title);
  $("verdict").replaceChildren(heading);

  const wrong = answer.checks.find((c) => c.id.endsWith("plate") && ["mismatch", "close"].includes(c.result));
  if (wrong) {
    $("verdict").append(plateRow(t(CHECKS[wrong.id]), wrong.theirs, wrong.mine),
      plateRow(t(SAY.mine), wrong.mine, wrong.theirs));
  }
  $("checks").replaceChildren(...answer.checks.map((check) => {
    const item = document.createElement("li"), result = document.createElement("span");
    result.className = check.result;
    result.textContent = MARKS[check.result];
    result.role = "img";
    result.ariaLabel = result.title = t(RESULTS[check.result]);
    item.append(result, t(CHECKS[check.id]));
    return item;
  }));
  $("reply").replaceChildren(...answer.shown.map((sentence) => {
    const line = document.createElement("p");
    line.textContent = t(sentence).replace("{days}", answer.days);
    return line;
  }));
  $("heard").textContent = answer.heard ? `${t(SAY.heard)} ${answer.heard}` : "";
  $("letter-local").hidden = true; // It was in the language before.
  $("letter").hidden = false;
  $("translate").hidden = $("language").value === "en-IN";
  sayReply();
}

// The voice comes after the text, so the rider never waits for it. Without it the text still says everything.
async function sayReply() {
  const spoken = answer, language = $("language").value;
  $("voice").pause();
  $("listen").hidden = true;
  const body = new FormData();
  for (const sentence of spoken.reply) body.append("reply", sentence);
  body.append("language", language);
  body.append("days", spoken.days ?? 0);
  const response = await fetch("/api/speak", { method: "POST", body }).catch(() => null);
  if (!response?.ok) return;
  const { audio } = await response.json();
  if (answer !== spoken || $("language").value !== language || recorder) return; // Too late: things moved on.
  $("voice").src = `data:audio/mpeg;base64,${audio}`;
  $("listen").hidden = false;
  $("voice").play().catch(() => {}); // Some phones block autoplay. The button still works.
}

function showAnswer() {
  drawAnswer();
  $("choose").hidden = $("offence-photo").hidden = answer.verdict !== "look_closer";
  $("offence-photo").src = URL.createObjectURL(files.offence || files.challan);
  $("open-letter").hidden = !answer.letter;
  $("letter").value = answer.letter;

  askFirst();
  $("silent").hidden = !answer.heard; // Already done if the rider said nothing.
  $("typed").value = "";
  if (answer.verdict === "need_proof") {
    pending = { reason: answer.reason, statement: answer.statement };
    setText($("ask"), SAY.answer);
    $("ask-hint").hidden = $("silent").hidden = true;
  }
  if (["need_proof", "unclear"].includes(answer.verdict)) show("answer", "speak");
  else show("answer");
}

async function decide(said = {}) {
  $("voice").pause();
  const result = await post("/api/decide", { facts: JSON.stringify(facts), language: $("language").value, ...pending, ...said }, SAY.checking);
  if (result) { answer = result; showAnswer(); }
}

async function record() {
  if (recorder) return recorder.stop();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    return fail(SAY.noMic);
  }
  $("voice").pause();
  const chunks = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (event) => chunks.push(event.data);
  const limit = setTimeout(() => recorder.stop(), 28000); // Saaras takes up to 30 seconds.
  recorder.onstop = () => {
    clearTimeout(limit);
    stream.getTracks().forEach((track) => track.stop());
    const audio = new Blob(chunks, { type: recorder.mimeType });
    recorder = null;
    $("record").lastElementChild.textContent = t(SAY.start);
    $("record").classList.remove("recording");
    decide({ audio });
  };
  recorder.start();
  $("record").lastElementChild.textContent = t(SAY.stop);
  $("record").classList.add("recording");
}

document.querySelectorAll("[data-open]").forEach((button) => button.addEventListener("click", () => $(button.dataset.open).showModal()));
document.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", closeSheets));
document.querySelectorAll("dialog").forEach((sheet) => sheet.addEventListener("click", (event) => event.target === sheet && sheet.close()));
$("error").addEventListener("click", () => $("error").hidePopover());

for (const slot of ["challan", "offence", "mine"]) $(slot).addEventListener("change", (event) => setFile(slot, event.target.files[0]));

document.querySelectorAll("[data-sample]").forEach((button) => button.addEventListener("click", async () => {
  closeSheets();
  for (const [slot, name] of [["challan", "challan"], ["offence", button.dataset.sample], ["mine", "mine"]]) {
    const blob = await (await fetch(`samples/${name}.png`)).blob();
    await setFile(slot, new File([blob], `${name}.png`, { type: "image/png" }));
  }
  $("read").click();
}));

$("read").addEventListener("click", async () => {
  const result = await post("/api/read", files, SAY.reading);
  if (!result) return;
  answer = null;
  facts = result.facts;
  askFirst();
  drawFacts();
  show("facts");
  if (!facts.challan.plate || !facts.challan.issue_date) $("more").showModal(); // These could not be read.
});
$("offence-photo").addEventListener("click", () => window.open($("offence-photo").src));
$("listen").addEventListener("click", () => ($("voice").paused ? $("voice").play() : $("voice").pause()));
$("record").addEventListener("click", record);
$("silent").addEventListener("click", () => decide());
$("send-text").addEventListener("click", () => $("typed").value.trim() && decide({ text: $("typed").value }));
$("zoomed").addEventListener("click", () => { facts.zoomed_in = true; decide(); });
$("same").addEventListener("click", () => {
  // Our reading was wrong, so use the rider's own number for whichever plate nearly matched.
  const close = answer.checks.filter((check) => check.result === "close").map((check) => check.id);
  if (close.includes("challan_plate")) facts.challan.plate = facts.mine.plate;
  if (close.includes("photo_plate")) facts.photo.plate = facts.mine.plate;
  decide();
});
$("copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("letter").value);
  setText($("copy"), SAY.copied);
  setTimeout(() => setText($("copy"), SAY.copy), 2000);
});
$("translate").addEventListener("click", async () => {
  const language = $("language").value;
  const result = await post("/api/letter-in", { letter: $("letter").value, language }, SAY.translating);
  if (result && $("language").value === language) {
    $("letter-local").textContent = result.letter;
    $("letter-local").hidden = false;
    $("letter").hidden = $("translate").hidden = true; // Copying still copies the English letter.
  }
});
$("facts-ok").addEventListener("click", () => show("speak"));
$("back").addEventListener("click", () => show("photos"));
window.addEventListener("popstate", ({ state }) => {
  $("voice").pause();
  $("error").hidePopover();
  const steps = facts && state ? state : ["photos"];
  if (steps[0] === "speak") askFirst();
  display(steps[0] === "answer" && !answer ? ["facts"] : steps);
});
$("again").addEventListener("click", async () => {
  $("voice").pause();
  for (const slot of ["challan", "offence", "mine"]) { $(slot).value = ""; await setFile(slot, null); }
  facts = answer = null;
  show("photos");
});
$("language").addEventListener("change", () => { localStorage.setItem("language", $("language").value); showLanguage(); });

history.replaceState(null, ""); // A reloaded page starts again at the photos.
$("hero-plates").append(plateRow("", "TN00A81234", "TN00AB1234"), plateRow("", "TN00AB1234", "TN00AB1234"));
const phone = [...$("language").options].find((option) => navigator.language.startsWith(option.value.slice(0, 2)));
$("language").value = localStorage.getItem("language") || phone?.value || "en-IN";
fetch("i18n.json").then((r) => r.json()).then((table) => { words = table; }).finally(showLanguage);
