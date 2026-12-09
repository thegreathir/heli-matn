"use strict";

const ui = Object.fromEntries([...document.querySelectorAll("[id]")].map(node => [node.id, node]));
const canvas = ui.ink;
const ink = canvas.getContext("2d");
const records = new Map();
const storageFailures = new Set();
const imagePrefix = "data:image/png;base64,";
const DATASET_PREF_KEY = "persian-handwriting-dataset-id";

let datasetsInfo, dataset, db, cursor = 0, activeIndices = [], activeCategory = "";
let activeStroke, generation, resetChannel, uploadRequest, localRefreshNeeded = false;
let acceptedCount = 0, busy = false, uploading = false;
let queuedDraft, savingDrafts = false, lastPenEnd = -Infinity;
const fingersDown = new Set();
let undoTap;

for (const type of ["selectstart", "contextmenu"]) {
  document.addEventListener(type, event => {
    if (event.target?.tagName === "INPUT") return;
    event.preventDefault();
  });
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
const newToken = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
  byte => byte.toString(16).padStart(2, "0")).join("");
const currentPrompt = () => dataset.prompts[cursor];
const currentId = () => currentPrompt().id;
const currentRecord = () => records.get(currentId()) || {};
const queuePosition = () => {
  const pos = activeIndices.indexOf(cursor);
  return pos >= 0 ? pos : 0;
};
const visibleStrokes = () => {
  const record = currentRecord();
  return record.draft ?? record.accepted?.strokes ?? [];
};
const isAccepted = record => !!record?.accepted?.png?.startsWith(imagePrefix)
  && record.accepted.png.length > imagePrefix.length && record.accepted.strokes?.length > 0;

async function writeStorage(operation) {
  let stale = false;
  const result = await storage("readwrite", store => {
    const request = store.get("generation");
    let writeResult;
    request.onsuccess = () => {
      stale = request.result !== generation;
      if (!stale) writeResult = operation(store);
    };
    return () => typeof writeResult === "function" ? writeResult() : writeResult?.result;
  });
  if (stale) {
    localRefreshNeeded = true;
    throw Error("Local handwriting was cleared in another tab.");
  }
  return result;
}

function persistWord(record) {
  return writeStorage(store => {
    store.put(record, wordKey(record.id));
    store.delete("submission");
  });
}

function recomputeActiveIndices() {
  if (!dataset) return;
  const serverIds = Array.isArray(dataset.activeIds) ? new Set(dataset.activeIds) : null;
  activeIndices = [];
  dataset.prompts.forEach((prompt, index) => {
    if (serverIds && !serverIds.has(prompt.id)) return;
    if (activeCategory && prompt.category !== activeCategory) return;
    activeIndices.push(index);
  });
  if (!activeIndices.length) {
    activeIndices = dataset.prompts.map((_, i) => i);
  }
}

function controls() {
  if (localRefreshNeeded && !ui.work.hidden && !editingInProgress()) {
    localRefreshNeeded = false;
    void run(refreshAfterClear)();
    return;
  }
  const record = currentRecord();
  const pos = queuePosition();
  ui.previous.disabled = pos <= 0;
  ui.retry.disabled = !visibleStrokes().length;
  ui.save.disabled = !visibleStrokes().length || (!record.draft && pos >= activeIndices.length - 1);
  ui.submit.disabled = storageFailures.size > 0;
  ui["dataset-select"].disabled = editingInProgress();

  const isFiltered = activeIndices.length < dataset.prompts.length;
  if (isFiltered) {
    const label = activeCategory ? ` (${activeCategory})` : " (subset)";
    ui.position.textContent = `Word ${pos + 1} of ${activeIndices.length}${label} · #${currentId()}`;
  } else {
    ui.position.textContent = `Word ${cursor + 1} of ${dataset.prompts.length}`;
  }
  ui["word-state"].textContent = record.draft !== undefined ? "Draft"
    : isAccepted(record) ? "Accepted" : "Unfinished";
  ui["accepted-count"].textContent = `${acceptedCount.toLocaleString()} / ${dataset.prompts.length.toLocaleString()} accepted`;
  ui["collection-progress"].value = acceptedCount;
}

function editingInProgress() {
  return busy || uploading || !!activeStroke || savingDrafts;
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
  const text = currentPrompt().text;
  const visLen = text.replace(/\u200c/g, "").length;
  ui.word.textContent = text;
  ui.word.classList.toggle("prompt-medium", visLen > 12 && visLen <= 18);
  ui.word.classList.toggle("prompt-long", visLen > 18);
  ink.clearRect(0, 0, canvas.width, canvas.height);
  paint(ink, visibleStrokes());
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
  if (ui.work.hidden || busy || uploading || ui["word-list"].open || ui["pen-log"].open) return false;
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
  while (queuedDraft) {
    const record = queuedDraft;
    queuedDraft = undefined;
    try {
      await persistWord(record);
      if (!queuedDraft) storageFailures.delete(record.id);
    } catch {
      if (!queuedDraft && !localRefreshNeeded && !storageFailures.has(record.id)) {
        storageFailures.add(record.id);
        window.alert("Couldn't save this draft in the browser. Add a stroke to retry autosave or use Save & Next.");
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
  return !ui.work.hidden && !busy && !uploading && !activeStroke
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
    if (editingInProgress()) return;
    ui["pen-log-entries"].textContent = entries.join("\n") || "No Pencil events recorded.";
    ui["pen-log"].showModal();
    ui["pen-log-entries"].scrollTop = ui["pen-log-entries"].scrollHeight;
  };
}

async function navigate(index) {
  await writeStorage(store => store.put(index, "cursor"));
  cursor = index;
  showWord();
}

function run(action) {
  return async () => {
    if (editingInProgress()) return;
    busy = true;
    try {
      await action();
    } catch (error) {
      window.alert(error.message || "The browser could not save this change.");
    } finally {
      busy = false;
      controls();
    }
  };
}

ui.previous.onclick = run(async () => {
  const pos = queuePosition();
  if (pos > 0) await navigate(activeIndices[pos - 1]);
});
ui.retry.onclick = run(async () => {
  const record = { ...currentRecord(), id: currentId(), draft: [] };
  await persistWord(record);
  records.set(record.id, record);
  storageFailures.delete(record.id);
  showWord();
});
ui.save.onclick = run(async () => {
  const old = currentRecord();
  if (old.draft !== undefined) {
    const record = { id: currentId(), accepted: { strokes: old.draft, png: makeImage(old.draft) } };
    await persistWord(record);
    if (!isAccepted(old)) acceptedCount++;
    records.set(record.id, record);
    storageFailures.delete(record.id);
    showWord();
  }
  const pos = queuePosition();
  if (pos + 1 < activeIndices.length) await navigate(activeIndices[pos + 1]);
});

function populateList() {
  const query = ui["word-search"].value.trim();
  const fragment = document.createDocumentFragment();
  for (const index of activeIndices) {
    const prompt = dataset.prompts[index];
    const record = records.get(prompt.id);
    if (ui.unfinished.checked && isAccepted(record)) continue;
    if (query && !prompt.text.includes(query) && !String(prompt.id).includes(query)) continue;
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
  }
  if (!fragment.childElementCount) {
    fragment.append(query ? "No matching prompts." : "All words in this view are accepted.");
  }
  ui.rows.replaceChildren(fragment);
}
ui["open-list"].onclick = () => {
  if (editingInProgress()) return;
  populateList();
  ui["word-list"].showModal();
  ui.rows.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
};
ui.unfinished.onchange = populateList;
ui["word-search"].oninput = populateList;
ui["category-filter"].onchange = run(async () => {
  activeCategory = ui["category-filter"].value;
  recomputeActiveIndices();
  if (!activeIndices.includes(cursor)) {
    await navigate(activeIndices[0]);
  } else {
    controls();
  }
  populateList();
});

async function request(token, action, payload = {}) {
  if (localRefreshNeeded) throw Error("Local handwriting was cleared in another tab.");
  const controller = new AbortController();
  uploadRequest = controller;
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(`/api/upload/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version: dataset.version, token, ...payload }),
      signal: controller.signal,
    });
    const result = await response.json();
    if (!response.ok) {
      const error = Error(result.error || `Host responded HTTP ${response.status}.`);
      error.code = result.code;
      throw error;
    }
    return result;
  } catch (error) {
    if (error.name === "AbortError" || error instanceof TypeError) {
      throw Error("Connection to the host was interrupted.");
    }
    throw error;
  } finally {
    clearTimeout(timer);
    uploadRequest = undefined;
  }
}

function prepareSnapshot(emptyConfirmed = false) {
  return writeStorage(store => {
    const all = store.getAll();
    const status = store.get("submission");
    let snapshot;
    status.onsuccess = () => {
      const saved = new Map(all.result.filter(item => item?.id !== undefined).map(item => [item.id, item]));
      const samples = new Map();
      for (const prompt of dataset.prompts) {
        const record = saved.get(prompt.id);
        if (record?.draft?.length) {
          samples.set(prompt.id, { strokes: record.draft });
        } else if (isAccepted(record)) {
          samples.set(prompt.id, record.accepted);
        }
      }
      if ((!samples.size && !emptyConfirmed) || (samples.size && emptyConfirmed)) return;
      const pending = status.result;
      const marker = pending?.count === samples.size && !pending.completedAt
        ? pending : { token: newToken(), count: samples.size };
      store.put(marker, "submission");
      snapshot = { marker, samples };
    };
    return () => snapshot;
  });
}

function updateUploadMarker(token, receipt) {
  return writeStorage(store => {
    const request = store.get("submission");
    request.onsuccess = () => {
      if (request.result?.token !== token) return;
      if (receipt) store.put(receipt, "submission");
      else store.delete("submission");
    };
  });
}

async function submit() {
  if (editingInProgress() || ui.submit.disabled) return;
  uploading = true;
  let token;
  try {
    let snapshot = await prepareSnapshot();
    if (!snapshot) {
      if (!window.confirm("This browser has no handwriting for this dataset. Erase all words from the host collection?")) return;
      snapshot = await prepareSnapshot(true);
      if (!snapshot) throw Error("Local handwriting changed. Tap Submit again.");
    }
    const { marker, samples } = snapshot;
    token = marker.token;
    const { received } = await request(token, "start", { ids: [...samples.keys()] });
    const receivedIds = new Set(received);
    for (const { id, text } of dataset.prompts) {
      const sample = samples.get(id);
      if (!sample || receivedIds.has(id)) continue;
      const png = (sample.png ?? makeImage(sample.strokes)).slice(imagePrefix.length);
      await request(token, "sample", { id, text, png, strokes: sample.strokes });
    }
    const result = await request(token, "finish");
    if (result.count !== samples.size || !result.completedAt) {
      throw Error("The host did not confirm the submitted collection.");
    }
    await updateUploadMarker(token, { ...marker, completedAt: result.completedAt });
    const words = result.count === 1 ? "word" : "words";
    window.alert(`Host saved and verified ${result.count.toLocaleString()} ${words}.`);
  } catch (error) {
    if (error.code === "superseded") {
      try {
        await updateUploadMarker(token);
        window.alert(`${error.message} Tap Submit to try again.`);
      } catch (storageError) {
        window.alert(storageError.message);
      }
    } else {
      const retry = token && !localRefreshNeeded ? " Tap Submit to try again." : "";
      const message = localRefreshNeeded ? "Local handwriting was cleared in another tab." : error.message;
      window.alert(`${message}${retry}`);
    }
  } finally {
    uploading = false;
    controls();
  }
}
ui.submit.onclick = submit;

async function loadLocal() {
  const state = await storage("readonly", store => {
    const all = store.getAll();
    const position = store.get("cursor");
    const reset = store.get("generation");
    return () => ({ values: all.result, position: position.result, generation: reset.result });
  });
  records.clear();
  storageFailures.clear();
  for (const record of state.values) {
    if (record?.id !== undefined) records.set(record.id, record);
  }
  acceptedCount = dataset.prompts.filter(prompt => isAccepted(records.get(prompt.id))).length;
  const savedCursor = Number.isInteger(state.position) && dataset.prompts[state.position] ? state.position : activeIndices[0];
  cursor = activeIndices.includes(savedCursor) ? savedCursor : activeIndices[0];
  generation = state.generation;
  showWord();
}

async function refreshAfterClear() {
  ui["word-list"].close();
  ui.unfinished.checked = false;
  ui["word-search"].value = "";
  undoTap = undefined;
  fingersDown.clear();
  await loadLocal();
}

ui["clear-all"].onclick = run(async () => {
  if (!window.confirm("Clear all handwriting, drafts, and progress for this dataset in this browser?")) return;
  await writeStorage(store => {
    store.clear();
    store.put(newToken(), "generation");
  });
  resetChannel?.postMessage("clear");
  await refreshAfterClear();
  window.alert("Local handwriting cleared.");
});

function populateCategoryFilter() {
  const cats = dataset.categories || [];
  if (!cats.length || Array.isArray(dataset.activeIds)) {
    ui["category-filter"].hidden = true;
    ui["category-filter"].replaceChildren();
    activeCategory = "";
    return;
  }
  const options = [new Option(`All categories (${dataset.prompts.length})`, "")];
  const counts = new Map();
  for (const p of dataset.prompts) {
    if (p.category) counts.set(p.category, (counts.get(p.category) || 0) + 1);
  }
  for (const cat of cats) {
    options.push(new Option(`${cat} (${counts.get(cat) || 0})`, cat));
  }
  ui["category-filter"].replaceChildren(...options);
  ui["category-filter"].value = "";
  ui["category-filter"].hidden = false;
  activeCategory = "";
}

async function loadDataset(datasetId) {
  resetChannel?.close();
  resetChannel = undefined;
  db?.close();
  db = undefined;
  localRefreshNeeded = false;
  ui["word-list"].close();
  ui.unfinished.checked = false;
  ui["word-search"].value = "";

  const url = datasetId ? `/api/dataset?id=${encodeURIComponent(datasetId)}` : "/api/dataset";
  const response = await fetch(url);
  if (!response.ok) throw Error("Couldn't load prompts from the host.");
  dataset = await response.json();
  if (!datasetsInfo?.pinned && dataset.id) {
    try { localStorage.setItem(DATASET_PREF_KEY, dataset.id); } catch {}
  }
  if (!ui["dataset-select"].hidden) {
    ui["dataset-select"].value = dataset.id;
  }
  canvas.width = dataset.width;
  canvas.height = dataset.height;
  const writingArea = canvas.parentElement;
  writingArea.style.setProperty("--canvas-ratio", dataset.width / dataset.height);
  writingArea.style.setProperty("--baseline-position", `${dataset.baselineY / dataset.height * 100}%`);
  populateCategoryFilter();
  recomputeActiveIndices();

  db = await openStorage(dataset.version);
  if (typeof BroadcastChannel === "function") {
    resetChannel = new BroadcastChannel(db.name);
    resetChannel.onmessage = event => {
      if (event.data !== "clear") return;
      localRefreshNeeded = true;
      uploadRequest?.abort();
      if (!ui.work.hidden) controls();
    };
  }
  ui["collection-progress"].max = dataset.prompts.length;
  await loadLocal();
  ui.work.hidden = false;
  ui["open-list"].disabled = false;
  controls();
}

ui["dataset-select"].onchange = run(async () => {
  await loadDataset(ui["dataset-select"].value);
});

async function load() {
  const response = await fetch("/api/datasets");
  if (response.ok) {
    datasetsInfo = await response.json();
    const list = datasetsInfo.datasets || [];
    if (list.length > 1) {
      ui["dataset-select"].replaceChildren(
        ...list.map(item => new Option(`${item.id}: ${item.count.toLocaleString()} prompts`, item.id))
      );
      ui["dataset-select"].hidden = false;
    } else {
      ui["dataset-select"].hidden = true;
    }
    const queryId = new URLSearchParams(location.search).get("dataset");
    let savedId = null;
    try { savedId = localStorage.getItem(DATASET_PREF_KEY); } catch {}
    const validIds = new Set(list.map(item => item.id));
    const initialId = (queryId && validIds.has(queryId)) ? queryId
      : (!datasetsInfo.pinned && savedId && validIds.has(savedId)) ? savedId
      : datasetsInfo.default;
    await loadDataset(initialId);
  } else {
    await loadDataset(null);
  }
}

load().catch(error => {
  ui["accepted-count"].textContent = "";
  window.alert(`${error.message || "Unable to open browser storage."} Check the host and reload.`);
});
