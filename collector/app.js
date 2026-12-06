"use strict";

const ui = Object.fromEntries([...document.querySelectorAll("[id]")].map(node => [node.id, node]));
const canvas = ui.ink;
const ink = canvas.getContext("2d");
const records = new Map();
const storageFailures = new Set();
const submittedImages = new Map();
const imagePrefix = "data:image/png;base64,";
let dataset, db, cursor = 0, submission, activeStroke;
let acceptedCount = 0, busy = false, uploading = false;
let queuedDraft, savingDrafts = false, controlsScheduled = false, lastPenEnd = -Infinity;
const fingersDown = new Set();
let undoTap;

for (const type of ["selectstart", "contextmenu"]) {
  document.addEventListener(type, event => event.preventDefault());
}

// iPadOS Scribble can swallow rapid Pencil contacts unless the drawing surface handles touchmove.
canvas.addEventListener("touchmove", event => {
  if (event.cancelable) event.preventDefault();
}, { capture: true, passive: false });

function openStorage(version) {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(`persian-handwriting-${version}`, 1);
    request.onupgradeneeded = () => request.result.createObjectStore("collector");
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function storage(mode, operation) {
  return new Promise((resolve, reject) => {
    // Resolve after the transaction commits, including when a write was queued by a read.
    const transaction = db.transaction("collector", mode);
    const result = operation(transaction.objectStore("collector"));
    transaction.oncomplete = () => resolve(typeof result === "function" ? result() : result?.result);
    transaction.onabort = () => reject(transaction.error || Error("Browser storage transaction was canceled."));
  });
}

const wordKey = id => `word:${id}`;
const currentId = () => dataset.prompts[cursor].id;
const currentRecord = () => records.get(currentId()) || {};
const visibleStrokes = () => {
  const record = currentRecord();
  return (!submission ? record.draft : undefined) ?? record.accepted?.strokes ?? [];
};
const isAccepted = record => !!record?.accepted?.png?.startsWith(imagePrefix)
  && record.accepted.png.length > imagePrefix.length && record.accepted.strokes?.length > 0;
const say = message => { ui.notice.textContent = message; };
const uploadStatus = message => { ui["upload-status"].textContent = message; };

async function readRecords(storeMode = "readonly", startToken) {
  const result = await storage(storeMode, store => {
    const all = store.getAll();
    const marker = store.get("submission");
    all.onsuccess = marker.onsuccess = () => {
      if (!startToken || all.readyState !== "done" || marker.readyState !== "done") return;
      const saved = new Map(all.result.filter(item => item?.id !== undefined)
        .map(item => [item.id, item]));
      if (!marker.result && dataset.prompts.every(prompt => isAccepted(saved.get(prompt.id)))) {
        store.put(startToken, "submission");
      }
    };
    return () => ({ values: all.result, marker: marker.result });
  });
  return result;
}

function persistWord(record) {
  let locked = false;
  return storage("readwrite", store => {
    const request = store.get("submission");
    request.onsuccess = () => {
      locked = !!request.result;
      if (!locked) store.put(record, wordKey(record.id));
    };
  }).then(() => {
    if (locked) throw Error("Submission started in another tab. Reload this page.");
  });
}

function controls() {
  const record = currentRecord();
  const locked = !!submission;
  const editingBlocked = editingInProgress();
  const keepButtonColor = !busy && !uploading && editingBlocked;
  function setUnavailable(button, unavailable = false) {
    button.disabled = unavailable || editingBlocked;
    button.classList.toggle("keep-color", keepButtonColor && !unavailable);
  }
  setUnavailable(ui["open-list"]);
  setUnavailable(ui.previous, cursor === 0);
  setUnavailable(ui.retry, locked || !visibleStrokes().length);
  ui.cancel.hidden = locked || record.draft === undefined;
  setUnavailable(ui.cancel, locked);
  setUnavailable(ui.save, locked ? cursor === dataset.prompts.length - 1
    : !visibleStrokes().length || (!record.draft && cursor === dataset.prompts.length - 1));
  ui.save.textContent = locked ? "Next" : "Save & Next";
  setUnavailable(ui.submit, acceptedCount !== dataset.prompts.length
    || !!submission?.completedAt || storageFailures.size > 0);
  ui.submit.textContent = submission?.completedAt ? "Collection submitted"
    : submission ? "Resume submission" : "Submit collection";
  ui.position.textContent = `Word ${cursor + 1} of ${dataset.prompts.length}`;
  ui["word-state"].textContent = !locked && record.draft !== undefined ? "Draft"
    : isAccepted(record) ? "Accepted" : "Unfinished";
  ui["accepted-count"].textContent = `${acceptedCount.toLocaleString()} / ${dataset.prompts.length.toLocaleString()} accepted`;
  ui["collection-progress"].value = acceptedCount;
}

function editingInProgress() {
  return busy || uploading || !!activeStroke || savingDrafts;
}

function scheduleControls() {
  if (controlsScheduled) return;
  controlsScheduled = true;
  requestAnimationFrame(() => {
    controlsScheduled = false;
    controls();
  });
}

function paintSegment(context, from, to) {
  if (from.x === to.x && from.y === to.y) {
    context.beginPath();
    context.arc(to.x, to.y, 2.75, 0, Math.PI * 2);
    context.fill();
    return;
  }
  context.beginPath();
  context.moveTo(from.x, from.y);
  context.lineTo(to.x, to.y);
  context.stroke();
}

function configureInk(context) {
  context.lineWidth = 5.5;
  context.lineCap = "round";
  context.lineJoin = "round";
  context.fillStyle = context.strokeStyle = "#171c19";
}

function paint(context, strokes) {
  configureInk(context);
  for (const stroke of strokes) {
    paintSegment(context, stroke[0], stroke[0]);
    for (let index = 1; index < stroke.length; index++) {
      paintSegment(context, stroke[index - 1], stroke[index]);
    }
  }
}

function showWord() {
  ui.word.textContent = dataset.prompts[cursor].text;
  ink.clearRect(0, 0, canvas.width, canvas.height);
  paint(ink, visibleStrokes());
  if (storageFailures.has(currentId())) {
    say("Draft storage failed. Add a stroke to retry autosave or use Save & Next.");
  } else if (submission) {
    say(submission.completedAt ? "Accepted handwriting" : "Accepted handwriting · submission pending");
  } else if (currentRecord().draft !== undefined) {
    say("");
  } else {
    say(isAccepted(currentRecord()) ? "Use Retry to write a replacement." : "Use Apple Pencil to write the word.");
  }
  controls();
}

function makeImage(strokes) {
  const image = document.createElement("canvas");
  image.width = canvas.width;
  image.height = canvas.height;
  const context = image.getContext("2d", { alpha: false });
  context.fillStyle = "#fff";
  context.fillRect(0, 0, image.width, image.height);
  paint(context, strokes);
  const pixels = context.getImageData(0, 0, image.width, image.height).data;
  for (let index = 0; index < pixels.length; index += 4) {
    if (pixels[index] < 255) return image.toDataURL("image/png");
  }
  throw Error("Write something before saving.");
}

function appendPoint(event, bounds) {
  const previous = activeStroke.points.at(-1);
  const time = event.timeStamp > 1e12 ? event.timeStamp : performance.timeOrigin + event.timeStamp;
  const point = {
    x: Math.min(canvas.width, Math.max(0, (event.clientX - bounds.left) * canvas.width / bounds.width)),
    y: Math.min(canvas.height, Math.max(0, (event.clientY - bounds.top) * canvas.height / bounds.height)),
    t: Math.max(previous?.t ?? 0, time),
  };
  for (const key of ["pressure", "tiltX", "tiltY", "altitudeAngle", "azimuthAngle"]) {
    if (Number.isFinite(event[key])) point[key] = event[key];
  }
  activeStroke.points.push(point);
  paintSegment(ink, previous ?? point, point);
}

function tipIsDown(event) {
  return (event.buttons & 1) !== 0 || (event.buttons === 0 && event.pressure > 0);
}

function startStroke(event, point = event) {
  if (ui.work.hidden || busy || uploading || submission || ui["word-list"].open || ui["pen-log"].open) return false;
  if (activeStroke && point.timeStamp < activeStroke.startedAt) return false;
  const record = currentRecord();
  if (isAccepted(record) && record.draft === undefined) return false;
  const bounds = canvas.getBoundingClientRect();
  if (point.clientX < bounds.left || point.clientX >= bounds.right
      || point.clientY < bounds.top || point.clientY >= bounds.bottom) return false;
  // The iPad has one Pencil. A fresh tip contact supersedes a stale contact.
  if (activeStroke) finishStroke(point.timeStamp);
  undoTap = undefined;
  activeStroke = {
    pointerId: event.pointerId, startedAt: point.timeStamp, bounds, points: [],
  };
  scheduleControls();
  return true;
}

canvas.addEventListener("pointerdown", event => {
  if (event.pointerType !== "pen" || event.timeStamp < lastPenEnd
      || (event.button !== 0 && !tipIsDown(event)) || !startStroke(event)) return;
  event.preventDefault();
  appendPoint(event, activeStroke.bounds);
});

// Follow the contact anywhere in the page, including when capture is missing or lost.
window.addEventListener("pointermove", event => {
  if (event.pointerType !== "pen" || event.timeStamp < lastPenEnd) return;
  if (!tipIsDown(event)) {
    if (event.pointerId === activeStroke?.pointerId && event.timeStamp >= activeStroke.startedAt) {
      finishStroke(event.timeStamp);
    }
    return;
  }
  const coalesced = event.getCoalescedEvents?.();
  const points = coalesced?.length ? coalesced : [event];
  let appended = false;
  for (const point of points) {
    if (point.timeStamp < lastPenEnd || !tipIsDown(point)) continue;
    if (event.pointerId !== activeStroke?.pointerId && !startStroke(event, point)) continue;
    if (point.timeStamp < activeStroke.startedAt) continue;
    appendPoint(point, activeStroke.bounds);
    appended = true;
  }
  // Some browsers omit contact metadata on coalesced samples.
  if (appended) return;
  if (event.pointerId !== activeStroke?.pointerId && !startStroke(event)) return;
  if (event.timeStamp >= activeStroke.startedAt) {
    appendPoint(event, activeStroke.bounds);
  }
}, { capture: true });

function endStroke(event) {
  if (event.pointerType !== "pen" || event.pointerId !== activeStroke?.pointerId
      || event.timeStamp < activeStroke.startedAt) return;
  if (event.type === "pointerup") appendPoint(event, activeStroke.bounds);
  finishStroke(event.timeStamp);
}

function finishStroke(endedAt) {
  lastPenEnd = endedAt;
  const id = currentId();
  const record = { ...currentRecord(), id, draft: [...visibleStrokes(), activeStroke.points] };
  activeStroke = undefined;
  queueDraft(record);
}

function queueDraft(record) {
  records.set(record.id, record);
  queuedDraft = record;
  if (!savingDrafts) {
    savingDrafts = true;
    setTimeout(saveDrafts, 0);
  }
}

async function saveDrafts() {
  controls();
  if (!storageFailures.has(currentId())) say("");
  while (queuedDraft) {
    const record = queuedDraft;
    queuedDraft = undefined;
    try {
      await persistWord(record);
      if (!queuedDraft) {
        if (storageFailures.delete(record.id)) say("");
      }
    } catch (error) {
      if (!queuedDraft) {
        storageFailures.add(record.id);
        say(error.message || "Couldn't save this draft on the iPad.");
      }
    }
  }
  savingDrafts = false;
  controls();
}

for (const type of ["pointerup", "pointercancel"]) {
  window.addEventListener(type, endStroke, { capture: true });
}
window.addEventListener("blur", event => {
  if (activeStroke) finishStroke(event.timeStamp);
  fingersDown.clear();
  undoTap = undefined;
});

function canUndoStroke() {
  return !ui.work.hidden && !busy && !uploading && !submission && !activeStroke
    && !!currentRecord().draft?.length;
}

function tapMoved(event) {
  const start = undoTap?.contacts.get(event.pointerId);
  return start && Math.hypot(event.clientX - start.clientX, event.clientY - start.clientY) > 14;
}

window.addEventListener("pointerdown", event => {
  if (event.pointerType !== "touch") return;
  fingersDown.add(event.pointerId);
  const point = { clientX: event.clientX, clientY: event.clientY };
  if (event.target !== canvas || !canUndoStroke()) {
    undoTap = undefined;
  } else if (fingersDown.size === 1) {
    undoTap = { id: currentId(), startedAt: event.timeStamp, contacts: new Map([[event.pointerId, point]]) };
  } else if (fingersDown.size === 2 && undoTap?.contacts.size === 1 && event.timeStamp - undoTap.startedAt <= 120) {
    undoTap.contacts.set(event.pointerId, point);
  } else {
    undoTap = undefined;
  }
}, { capture: true });

window.addEventListener("pointermove", event => {
  if (event.pointerType === "touch" && tapMoved(event)) undoTap = undefined;
}, { capture: true });

for (const type of ["pointerup", "pointercancel"]) {
  window.addEventListener(type, event => {
    if (event.pointerType !== "touch" || !fingersDown.delete(event.pointerId)) return;
    if (event.type === "pointercancel" || tapMoved(event)) undoTap = undefined;
    if (fingersDown.size) return;
    const tap = undoTap;
    undoTap = undefined;
    if (tap?.contacts.size !== 2 || event.timeStamp - tap.startedAt > 300
        || !canUndoStroke() || tap.id !== currentId()) return;
    const record = currentRecord();
    const draft = record.draft.slice(0, -1);
    queueDraft({ ...record, draft });
    ink.clearRect(0, 0, canvas.width, canvas.height);
    paint(ink, draft);
  }, { capture: true });
}

if (new URLSearchParams(location.search).get("penDebug") === "1") {
  const entries = [];
  function logEvent(event) {
    const isPenPointer = event.pointerType === "pen";
    const isStylusTouch = event.changedTouches
      && Array.from(event.changedTouches).some(touch => touch.touchType === "stylus");
    if (!isPenPointer && !isStylusTouch) return;
    const target = event.target === canvas ? "canvas" : "outside";
    const contact = isPenPointer ? ` #${event.pointerId} buttons=${event.buttons} pressure=${event.pressure}` : "";
    entries.push(`${event.timeStamp.toFixed(1)} ${event.type} ${target}${contact}`);
    if (entries.length > 160) entries.shift();
  }
  for (const type of ["pointerdown", "pointermove", "pointerup", "pointercancel", "gotpointercapture",
    "lostpointercapture", "touchstart", "touchmove", "touchend", "touchcancel"]) {
    window.addEventListener(type, logEvent, { capture: true, passive: true });
  }
  ui["open-pen-log"].hidden = false;
  ui["open-pen-log"].onclick = () => {
    ui["pen-log-entries"].textContent = entries.join("\n") || "No Pencil events recorded.";
    ui["pen-log"].showModal();
    ui["pen-log-entries"].scrollTop = ui["pen-log-entries"].scrollHeight;
  };
}

async function navigate(index) {
  await storage("readwrite", store => store.put(index, "cursor"));
  cursor = index;
  showWord();
}

function run(action) {
  return async () => {
    if (editingInProgress()) return;
    busy = true;
    controls();
    try {
      await action();
    } catch (error) {
      say(error.message || "The iPad could not save this change.");
    } finally {
      busy = false;
      controls();
    }
  };
}

ui.previous.onclick = run(() => navigate(cursor - 1));
ui.retry.onclick = run(async () => {
  const record = { ...currentRecord(), id: currentId(), draft: [] };
  await persistWord(record);
  records.set(record.id, record);
  storageFailures.delete(record.id);
  showWord();
});
ui.cancel.onclick = run(async () => {
  const { accepted } = currentRecord();
  const record = { id: currentId(), accepted };
  await persistWord(record);
  records.set(record.id, record);
  storageFailures.delete(record.id);
  showWord();
});
ui.save.onclick = run(async () => {
  const old = currentRecord();
  if (!submission && old.draft !== undefined) {
    const record = { id: currentId(), accepted: { strokes: old.draft, png: makeImage(old.draft) } };
    await persistWord(record);
    if (!isAccepted(old)) acceptedCount++;
    records.set(record.id, record);
    storageFailures.delete(record.id);
    showWord();
  }
  if (cursor + 1 < dataset.prompts.length) await navigate(cursor + 1);
  if (acceptedCount === dataset.prompts.length && !submission) {
    uploadStatus("All words accepted. Ready to submit.");
  }
});

function populateList() {
  const fragment = document.createDocumentFragment();
  dataset.prompts.forEach((prompt, index) => {
    const record = records.get(prompt.id);
    if (ui.unfinished.checked && isAccepted(record)) return;
    const row = document.createElement("button");
    row.type = "button";
    if (cursor === index) row.setAttribute("aria-current", "true");
    const id = document.createElement("span");
    id.textContent = `#${prompt.id}`;
    const word = document.createElement("bdi");
    word.lang = "fa";
    word.dir = "rtl";
    word.textContent = prompt.text;
    const status = document.createElement("span");
    status.textContent = isAccepted(record) ? "Accepted" : record?.draft?.length ? "Draft" : "Unfinished";
    row.append(id, word, status);
    row.onclick = run(async () => {
      await navigate(index);
      ui["word-list"].close();
    });
    fragment.append(row);
  });
  if (!fragment.childElementCount) fragment.append("All words are accepted.");
  ui.rows.replaceChildren(fragment);
}
ui["open-list"].onclick = () => {
  if (editingInProgress()) return;
  populateList();
  ui["word-list"].showModal();
  ui.rows.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
};
ui.unfinished.onchange = populateList;

async function request(action, payload = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(`/api/upload/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version: dataset.version, token: submission.token, ...payload }),
      signal: controller.signal,
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || `Host responded HTTP ${response.status}.`);
    return result;
  } catch (error) {
    if (error.name === "AbortError" || error instanceof TypeError) {
      throw Error("Connection to the host was interrupted.");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function showUploadProgress(count) {
  ui["upload-progress"].hidden = false;
  ui["upload-progress"].value = count;
  uploadStatus(`Uploaded ${count.toLocaleString()} / ${dataset.prompts.length.toLocaleString()}`);
}

async function submit() {
  if (editingInProgress() || ui.submit.disabled) return;
  uploading = true;
  controls();
  try {
    const candidate = { token: Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("") };
    const { values, marker } = await readRecords("readwrite", candidate);
    submittedImages.clear();
    for (const record of values) {
      if (record?.id !== undefined && isAccepted(record)) submittedImages.set(record.id, record.accepted);
    }
    if (!dataset.prompts.every(prompt => submittedImages.has(prompt.id))) {
      throw Error("The iPad needs an accepted image for every word. Reload to refresh progress.");
    }
    submission = marker || candidate;
    showWord();
    uploadStatus("Checking saved uploads on the host…");
    const { received } = await request("start");
    const receivedIds = new Set(received);
    showUploadProgress(receivedIds.size);
    for (const prompt of dataset.prompts) {
      if (receivedIds.has(prompt.id)) continue;
      const accepted = submittedImages.get(prompt.id);
      await request("sample", { ...prompt, png: accepted.png.slice(imagePrefix.length), strokes: accepted.strokes });
      receivedIds.add(prompt.id);
      showUploadProgress(receivedIds.size);
    }
    uploadStatus("Verifying the complete collection on the host…");
    const result = await request("finish");
    if (result.count !== dataset.prompts.length || !result.completedAt) {
      throw Error("The host did not confirm the complete collection.");
    }
    const receipt = { ...submission, completedAt: result.completedAt };
    await storage("readwrite", store => store.put(receipt, "submission"));
    submission = receipt;
    uploadStatus(`Host saved and verified all ${result.count.toLocaleString()} words.`);
    showWord();
  } catch (error) {
    uploadStatus(`${error.message} ${submission ? "Choose Resume submission to try again." : ""}`.trim());
  } finally {
    submittedImages.clear();
    uploading = false;
    controls();
  }
}
ui.submit.onclick = submit;

async function load() {
  const response = await fetch("/api/dataset");
  if (!response.ok) throw Error("Couldn't load prompts from the host.");
  dataset = await response.json();
  canvas.width = dataset.width;
  canvas.height = dataset.height;
  const writingArea = canvas.parentElement;
  writingArea.style.setProperty("--canvas-ratio", dataset.width / dataset.height);
  writingArea.style.setProperty("--baseline-position", `${dataset.baselineY / dataset.height * 100}%`);
  db = await openStorage(dataset.version);
  const { values, marker } = await readRecords();
  for (const record of values) {
    if (record?.id !== undefined) records.set(record.id, record);
  }
  acceptedCount = dataset.prompts.filter(prompt => isAccepted(records.get(prompt.id))).length;
  const savedCursor = await storage("readonly", store => store.get("cursor"));
  if (Number.isInteger(savedCursor) && dataset.prompts[savedCursor]) cursor = savedCursor;
  submission = marker;
  ui["collection-progress"].max = ui["upload-progress"].max = dataset.prompts.length;
  if (submission?.completedAt) {
    showUploadProgress(dataset.prompts.length);
    uploadStatus(`Host saved and verified all ${dataset.prompts.length.toLocaleString()} words.`);
  } else if (submission) {
    uploadStatus("Submission pending. Choose Resume submission to continue.");
  } else if (acceptedCount === dataset.prompts.length) {
    uploadStatus("All words accepted. Ready to submit.");
  }
  showWord();
  ui.work.hidden = false;
}

load().catch(error => {
  ui["accepted-count"].textContent = `${error.message || "Unable to open iPad storage."} Check the host and reload.`;
});
