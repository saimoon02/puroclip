(() => {
  "use strict";

  const initialPlatform = document.body.dataset.initialPlatform || null;
  const initialTool = document.body.dataset.initialTool || null;
  const initialTarget = document.body.dataset.initialTarget || null;
  const antiAdblockEnabled = document.body.dataset.antiAdblock === "1";

  function detectAdblock() {
    try {
      const bait = document.createElement("div");
      bait.className = "adsbox ad-banner pub_300x250 textads banner-ad";
      bait.style.cssText = "position:absolute;left:-9999px;top:-9999px;width:1px;height:1px;pointer-events:none;";
      bait.innerHTML = "&nbsp;";
      document.body.appendChild(bait);
      const style = window.getComputedStyle(bait);
      const blocked =
        bait.offsetHeight === 0 ||
        bait.clientHeight === 0 ||
        style.display === "none" ||
        style.visibility === "hidden";
      bait.remove();
      return blocked;
    } catch {
      return false;
    }
  }

  function ensureNoAdblock() {
    if (!antiAdblockEnabled) return true;
    if (detectAdblock()) {
      openModal("adblock-modal");
      return false;
    }
    return true;
  }

  const state = {
    currentVideo: null,
    activePlatform: initialPlatform,
    trackedTasks: new Map(),
    analysisId: 0,
    filesRequest: 0,
    tasksRequest: 0,
    expiryTimer: null,
    subtitleRequest: 0,
    downloads: [],
    selectedConvertFile: null,
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  async function safeJson(res) {
    let data;
    try {
      data = await res.json();
    } catch {
      throw new Error("Respuesta del servidor no válida. Vuelve a intentarlo.");
    }
    if (!data || typeof data !== "object" || Array.isArray(data)) {
      throw new Error("Respuesta del servidor incompleta.");
    }
    if (Array.isArray(data.detail)) {
      throw new Error("Revisa el enlace y los datos introducidos.");
    }
    return data;
  }

  function showToast(message, type = "info") {
    const container = $("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${type === "error" ? "toast-error" : type === "success" ? "toast-success" : ""}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3400);
  }

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "";
    const units = ["B", "KB", "MB", "GB"];
    let val = bytes;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
  }

  function setFormError(message) {
    const banner = $("form-error-banner");
    const wrap = $("input-wrap");
    if (!message) {
      banner.classList.add("hidden");
      banner.textContent = "";
      wrap.classList.remove("invalid");
    } else {
      banner.classList.remove("hidden");
      banner.textContent = message;
      wrap.classList.add("invalid");
    }
  }

  // Health & Tool Discovery
  async function loadHealth() {
    try {
      const res = await fetch("/api/health");
      if (!res.ok) return;
      const data = await res.json();
      const extEl = $("extractors-count");
      if (extEl && Number.isInteger(data.extractors_count) && data.extractors_count > 0) {
        extEl.textContent = `Extractores instalados: ${data.extractors_count.toLocaleString("es-ES")}.`;
      }
    } catch {
      // Leave the count empty if health information is unavailable.
    }
  }

  // Removed client-side selectPlatform override: platform pages use real crawlable SEO URLs.

  // URL Input Paste & Clear
  function syncClearBtn() {
    const hasVal = $("sf_url").value.trim().length > 0;
    $("clear-url-btn").classList.toggle("hidden", !hasVal);
  }

  function resetAnalysis() {
    state.analysisId++;
    state.currentVideo = null;
    $("result-section").classList.add("hidden");
    $("sf_submit").disabled = false;
    $("submit-btn-text").textContent = "Descargar";
    syncClearBtn();
    setFormError("");
  }

  $("sf_url").addEventListener("input", resetAnalysis);

  $("clear-url-btn").addEventListener("click", () => {
    $("sf_url").value = "";
    resetAnalysis();
    $("sf_url").focus();
  });

  $("paste-url-btn").addEventListener("click", async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        $("sf_url").value = text.trim();
        syncClearBtn();
        setFormError("");
        analyzeCurrentUrl(false);
      } else {
        showToast("El portapapeles está vacío.", "error");
      }
    } catch {
      showToast("Permiso de portapapeles denegado; pega con Ctrl+V.", "error");
      $("sf_url").focus();
    }
  });

  // Analyze URL
  async function analyzeCurrentUrl(allowPlaylist = false) {
    if (!ensureNoAdblock()) return;
    const rawUrl = $("sf_url").value.trim();
    if (!rawUrl) {
      setFormError("Por favor, pegue el enlace de un video público.");
      $("sf_url").focus();
      return;
    }

    const analysisId = ++state.analysisId;
    state.currentVideo = null;
    setFormError("");
    $("result-section").classList.remove("hidden");
    $("result-loading").classList.remove("hidden");
    $("video-result-card").classList.add("hidden");
    $("playlist-result-card").classList.add("hidden");
    $("sf_submit").disabled = true;
    $("submit-btn-text").textContent = "Analizando...";

    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: rawUrl, allow_playlist: allowPlaylist }),
      });
      const data = await safeJson(res);
      if (analysisId !== state.analysisId) return;
      if (!res.ok) {
        throw new Error(data.detail || "No se pudo analizar el enlace.");
      }

      if (data.type === "playlist" && Array.isArray(data.entries) && data.entries.length) {
        renderPlaylistResult(data);
      } else if (data.type === "video" && data.webpage_url) {
        renderVideoResult(data);
      } else {
        throw new Error("No se encontraron videos para este enlace.");
      }
    } catch (err) {
      if (analysisId !== state.analysisId) return;
      $("result-section").classList.add("hidden");
      setFormError(err.message || "Error al analizar el enlace.");
    } finally {
      if (analysisId === state.analysisId) {
        $("result-loading").classList.add("hidden");
        $("sf_submit").disabled = false;
        $("submit-btn-text").textContent = "Descargar";
      }
    }
  }

  $("analyze-form").addEventListener("submit", (e) => {
    e.preventDefault();
    analyzeCurrentUrl(false);
  });

  function renderVideoResult(video) {
    state.currentVideo = video;
    $("video-result-card").classList.remove("hidden");
    $("playlist-result-card").classList.add("hidden");

    const img = $("res-thumb");
    const fallback = $("res-thumb-fallback");
    if (video.thumbnail) {
      img.src = video.thumbnail;
      img.classList.remove("hidden");
      fallback.classList.add("hidden");
      img.onerror = () => {
        img.classList.add("hidden");
        fallback.classList.remove("hidden");
      };
    } else {
      img.classList.add("hidden");
      fallback.classList.remove("hidden");
    }

    $("res-platform").textContent = video.platform || "Web";
    if (video.duration_string) {
      $("res-duration").textContent = video.duration_string;
      $("res-duration").classList.remove("hidden");
    } else {
      $("res-duration").classList.add("hidden");
    }

    $("res-title").textContent = video.title || "Video sin título";
    const metaParts = [];
    if (video.uploader) metaParts.push(video.uploader);
    if (video.view_count) metaParts.push(`${Number(video.view_count).toLocaleString("es-ES")} vistas`);
    $("res-meta").textContent = metaParts.join(" · ");

    $("playlist-hint-box").classList.toggle("hidden", !video.has_playlist_param);

    // Populate quality select
    const select = $("preset-select");
    select.innerHTML = "";
    $("primary-download-btn").disabled = !video.presets?.length;
    $("toggle-more-formats-btn").disabled = !video.raw_formats?.length;
    if (!video.presets?.length) {
      const opt = document.createElement("option");
      opt.textContent = video.raw_formats?.length ? "Usa Más formatos" : "Sin formatos disponibles";
      select.appendChild(opt);
    }
    select.disabled = !video.presets?.length;
    (video.presets || []).forEach((preset) => {
      const opt = document.createElement("option");
      opt.value = preset.id;
      const sizeStr = preset.filesize_approx ? ` (~${formatBytes(preset.filesize_approx)})` : "";
      opt.textContent = `${preset.label}${sizeStr}`;
      select.appendChild(opt);
    });

    // Reset expandable panels
    $("more-formats-panel").classList.add("hidden");
    $("subtitles-panel").classList.add("hidden");
    $("inline-sub-result").classList.add("hidden");
    $("result-task-box").classList.add("hidden");
    delete $("result-task-box").dataset.taskId;
    delete $("res-task-actions").dataset.file;

    // Populate technical raw formats table
    const tbody = $("raw-formats-tbody");
    tbody.innerHTML = "";
    (video.raw_formats || []).forEach((fmt) => {
      const tr = document.createElement("tr");

      const tdExt = document.createElement("td");
      tdExt.textContent = fmt.ext.toUpperCase();

      const tdRes = document.createElement("td");
      tdRes.textContent = fmt.resolution || "-";

      const tdFps = document.createElement("td");
      tdFps.textContent = fmt.fps ? `${fmt.fps}` : "-";

      const tdCodec = document.createElement("td");
      const codecs = [];
      if (fmt.has_video) codecs.push(fmt.vcodec.split(".")[0]);
      if (fmt.has_audio) codecs.push(fmt.acodec.split(".")[0]);
      else codecs.push("sin audio");
      tdCodec.textContent = codecs.join(" + ");

      const tdSize = document.createElement("td");
      tdSize.textContent = fmt.filesize ? formatBytes(fmt.filesize) : "-";

      const tdAction = document.createElement("td");
      const dlBtn = document.createElement("button");
      dlBtn.type = "button";
      dlBtn.className = "btn-small-green";
      dlBtn.textContent = "Descargar";
      dlBtn.addEventListener("click", () => {
        const mergeAudio = $("merge-audio-checkbox").checked && fmt.has_video && !fmt.has_audio;
        startDownload({
          url: video.webpage_url,
          format_id: fmt.format_id,
          include_audio: mergeAudio,
          title_hint: video.title,
        });
      });
      tdAction.appendChild(dlBtn);

      tr.append(tdExt, tdRes, tdFps, tdCodec, tdSize, tdAction);
      tbody.appendChild(tr);
    });

    // Subtitles toggle visibility
    const subs = video.subtitles || [];
    const subBtn = $("toggle-subtitles-btn");
    const subSelect = $("inline-sub-lang");
    subSelect.innerHTML = "";
    if (subs.length > 0) {
      subBtn.classList.remove("hidden");
      subs.forEach((s) => {
        const opt = document.createElement("option");
        opt.value = JSON.stringify({ lang: s.lang, auto: s.auto });
        opt.textContent = `${s.name} (${s.lang})${s.auto ? " [Auto]" : ""}`;
        subSelect.appendChild(opt);
      });
    } else {
      subBtn.classList.add("hidden");
    }
  }

  function renderPlaylistResult(playlist) {
    state.currentVideo = null;
    $("video-result-card").classList.add("hidden");
    $("playlist-result-card").classList.remove("hidden");

    $("pl-platform").textContent = playlist.platform || "Lista";
    $("pl-title").textContent = playlist.title || "Lista de reproducción";
    const count = playlist.entry_count || playlist.entries.length;
    $("pl-meta").textContent = count > playlist.entries.length
      ? `Se muestran ${playlist.entries.length} de ${count} videos`
      : `${count} videos encontrados`;

    const list = $("playlist-entries-list");
    list.innerHTML = "";
    (playlist.entries || []).forEach((entry) => {
      const row = document.createElement("div");
      row.className = "playlist-entry";

      const left = document.createElement("div");
      left.className = "playlist-entry__left";

      const idx = document.createElement("span");
      idx.className = "playlist-entry__idx";
      idx.textContent = String(entry.index);

      const img = document.createElement("img");
      img.className = "playlist-entry__thumb";
      img.alt = "";
      if (entry.thumbnail) img.src = entry.thumbnail;

      const textWrap = document.createElement("div");
      textWrap.style.minWidth = "0";
      const title = document.createElement("div");
      title.className = "playlist-entry__title";
      title.textContent = entry.title;
      const dur = document.createElement("div");
      dur.className = "playlist-entry__dur";
      dur.textContent = entry.duration_string || "";
      textWrap.append(title, dur);

      left.append(idx, img, textWrap);

      const actions = document.createElement("div");
      actions.style.display = "flex";
      actions.style.gap = "6px";

      const analyzeBtn = document.createElement("button");
      analyzeBtn.type = "button";
      analyzeBtn.className = "btn-small-outline";
      analyzeBtn.textContent = "Opciones";
      analyzeBtn.addEventListener("click", () => {
        $("sf_url").value = entry.url;
        syncClearBtn();
        analyzeCurrentUrl(false);
      });

      const quickBtn = document.createElement("button");
      quickBtn.type = "button";
      quickBtn.className = "btn-small-green";
      quickBtn.textContent = "Descargar MP4";
      quickBtn.addEventListener("click", () => {
        startDownload({
          url: entry.url,
          preset_id: "mp4_720",
          include_audio: true,
          title_hint: entry.title,
        });
      });

      actions.append(analyzeBtn, quickBtn);
      row.append(left, actions);
      list.appendChild(row);
    });
  }

  $("analyze-playlist-btn").addEventListener("click", () => analyzeCurrentUrl(true));
  $("toggle-more-formats-btn").addEventListener("click", () => {
    $("more-formats-panel").classList.toggle("hidden");
  });
  $("toggle-subtitles-btn").addEventListener("click", () => {
    $("subtitles-panel").classList.toggle("hidden");
  });

  $("primary-download-btn").addEventListener("click", () => {
    if (!state.currentVideo) return;
    const presetId = $("preset-select").value;
    if (!presetId || $("preset-select").disabled) return;
    startDownload({
      url: state.currentVideo.webpage_url,
      preset_id: presetId,
      include_audio: true,
      title_hint: state.currentVideo.title,
    });
  });

  // Start Download & Track via SSE
  async function startDownload(payload) {
    if (!ensureNoAdblock()) return;
    const analysisId = state.analysisId;
    try {
      const res = await fetch("/api/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const task = await safeJson(res);
      if (!res.ok || !task.task_id) throw new Error(task.detail || "No se pudo iniciar la descarga.");

      showToast("Descarga iniciada en segundo plano.", "info");
      subscribeToTask(task, "result", analysisId === state.analysisId && !!state.currentVideo);
      refreshActiveTasks();
    } catch (err) {
      showToast(err.message || "Error al iniciar la descarga.", "error");
    }
  }

  function renderTaskIntoBox(task, ids) {
    const box = $(ids.box);
    box.classList.remove("hidden", "is-error", "is-done");

    if (task.status === "error" || task.status === "cancelled") {
      box.classList.add("is-error");
    } else if (task.status === "completed") {
      box.classList.add("is-done");
    }

    $(ids.stage).textContent = task.error ? task.error : task.stage || task.status;
    $(ids.pct).textContent = `${Math.round(task.percent || 0)}%`;
    $(ids.bar).style.width = `${Math.max(0, Math.min(100, task.percent || 0))}%`;

    const stats = [];
    if (task.speed) stats.push(task.speed);
    if (task.eta) stats.push(`ETA ${task.eta}`);
    if (task.downloaded_bytes && task.total_bytes) {
      stats.push(`${formatBytes(task.downloaded_bytes)} / ${formatBytes(task.total_bytes)}`);
    } else if (task.total_bytes && task.status === "completed") {
      stats.push(formatBytes(task.total_bytes));
    }
    $(ids.stats).textContent = stats.join(" · ");

    const actions = $(ids.actions);
    actions.innerHTML = "";
    delete actions.dataset.file;

    if (task.status === "queued" || task.status === "running" || task.status === "processing") {
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn-small-danger";
      cancelBtn.textContent = "Cancelar";
      cancelBtn.addEventListener("click", () => cancelTask(task.task_id));
      actions.appendChild(cancelBtn);
    } else if (task.status === "completed" && task.download_url) {
      actions.dataset.file = task.filename;
      const saveLink = document.createElement("a");
      saveLink.href = task.download_url;
      saveLink.download = task.filename || "";
      saveLink.className = "btn-small-green";
      saveLink.textContent = "Guardar archivo";

      const playBtn = document.createElement("button");
      playBtn.type = "button";
      playBtn.className = "btn-small-outline";
      playBtn.textContent = "Reproducir";
      playBtn.addEventListener("click", () => openPreviewModal(task.filename, `${task.download_url}?inline=1`));

      actions.append(saveLink, playBtn);
    }
  }

  function subscribeToTask(initial, target, visible = true) {
    const taskId = initial.task_id;
    const ids =
      target === "converter"
        ? {
            box: "converter-progress-box",
            stage: "conv-stage",
            pct: "conv-pct",
            bar: "conv-bar",
            stats: "conv-stats",
            actions: "conv-actions",
          }
        : {
            box: "result-task-box",
            stage: "res-task-stage",
            pct: "res-task-pct",
            bar: "res-task-bar",
            stats: "res-task-stats",
            actions: "res-task-actions",
          };

    const tracked = { ids, es: null };
    state.trackedTasks.set(taskId, tracked);
    if (visible) $(ids.box).dataset.taskId = taskId;
    updateTrackedTask(initial);
    if (!state.trackedTasks.has(taskId) || typeof EventSource === "undefined") return;

    // The regular task list also delivers progress if the stream is lost.
    let es;
    try {
      es = new EventSource(`/api/tasks/${encodeURIComponent(taskId)}/events`);
    } catch {
      return; // Polling is already scheduled.
    }
    tracked.es = es;
    es.onmessage = (event) => {
      try {
        const task = JSON.parse(event.data);
        if (task.task_id === taskId) {
          updateTrackedTask(task);
          if (!state.trackedTasks.has(taskId)) refreshActiveTasks();
        }
      } catch {
        es.close();
        tracked.es = null;
      }
    };
    es.onerror = () => {
      es.close();
      tracked.es = null;
    };
  }

  function updateTrackedTask(task) {
    const tracked = state.trackedTasks.get(task.task_id);
    if (!tracked) return;
    const { ids, es } = tracked;
    if (ids && $(ids.box).dataset.taskId === task.task_id) renderTaskIntoBox(task, ids);
    if (!["completed", "error", "cancelled"].includes(task.status)) return;
    es?.close();
    state.trackedTasks.delete(task.task_id);
    if (task.status === "completed") {
      showToast(`Listo: ${task.filename}`, "success");
      loadDownloads();
    } else if (task.status === "error") {
      showToast(task.error || "Ocurrió un error en la tarea.", "error");
    }
  }

  async function cancelTask(taskId) {
    try {
      const res = await fetch(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, { method: "POST" });
      const task = await safeJson(res);
      if (!res.ok || task.task_id !== taskId || !["cancelled", "completed", "error"].includes(task.status)) {
        throw new Error(task.detail || "No se pudo cancelar la tarea.");
      }
      updateTrackedTask(task);
      showToast(task.status === "cancelled" ? "Tarea cancelada." : "La tarea ya finalizó.", "info");
    } catch (err) {
      showToast(err.message || "No se pudo cancelar la tarea.", "error");
    } finally {
      refreshActiveTasks();
    }
  }

  async function refreshActiveTasks() {
    const request = ++state.tasksRequest;
    const tracking = [...state.trackedTasks.keys()];
    try {
      const res = await fetch("/api/tasks");
      if (!res.ok) return;
      const data = await res.json();
      if (request !== state.tasksRequest || !Array.isArray(data.tasks)) return;
      for (const id of tracking) {
        const current = data.tasks.find(t => t.task_id === id);
        if (!current) {
          updateTrackedTask({ task_id: id, status: "error", error: "La tarea ya no está disponible en esta sesión." });
        } else if (!state.trackedTasks.get(id)?.es || ["completed", "error", "cancelled"].includes(current.status)) {
          updateTrackedTask(current);
        }
      }
      const active = data.tasks.filter((t) =>
        ["queued", "running", "processing"].includes(t.status)
      );
      for (const task of active) {
        if (!state.trackedTasks.has(task.task_id)) state.trackedTasks.set(task.task_id, {});
      }
      const container = $("active-tasks-list");
      container.innerHTML = "";
      if (active.length === 0) {
        container.classList.add("hidden");
        return;
      }
      container.classList.remove("hidden");
      active.forEach((task) => {
        const card = document.createElement("div");
        card.className = "active-task-box";
        card.style.marginTop = "0";

        const top = document.createElement("div");
        top.className = "task-row-top";
        const title = document.createElement("span");
        title.className = "task-stage";
        title.textContent = `${task.title} (${task.preset_label}) — ${task.stage}`;
        const pct = document.createElement("span");
        pct.className = "task-pct";
        pct.textContent = `${Math.round(task.percent || 0)}%`;
        top.append(title, pct);

        const track = document.createElement("div");
        track.className = "progress-track";
        const fill = document.createElement("div");
        fill.className = "progress-fill";
        fill.style.width = `${Math.max(0, Math.min(100, task.percent || 0))}%`;
        track.appendChild(fill);

        const bottom = document.createElement("div");
        bottom.className = "task-row-bottom";
        const stats = document.createElement("span");
        stats.className = "task-stats";
        stats.textContent = [task.speed, task.eta ? `ETA ${task.eta}` : ""].filter(Boolean).join(" · ");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn-small-danger";
        btn.textContent = "Cancelar";
        btn.addEventListener("click", () => cancelTask(task.task_id));
        bottom.append(stats, btn);

        card.append(top, track, bottom);
        container.appendChild(card);
      });
    } catch {
      // Ignore transient errors
    }
  }

  // Downloads Manager
  async function loadDownloads(manual = false) {
    const request = ++state.filesRequest;
    try {
      const res = await fetch("/api/downloads");
      const data = await safeJson(res);
      if (request !== state.filesRequest) return;
      if (!res.ok || !Array.isArray(data.files)) throw new Error("No se pudo actualizar la lista.");
      const available = new Set(data.files.map(f => f.filename));
      for (const [id, stage] of [["res-task-actions", "res-task-stage"], ["conv-actions", "conv-stage"]]) {
        const actions = $(id);
        const file = actions.dataset.file;
        if (file && !available.has(file)) {
          actions.innerHTML = "";
          delete actions.dataset.file;
          $(stage).textContent = "Archivo eliminado o caducado.";
        }
      }
      for (const id of ["modal-sub-download-link", "inline-download-sub-link"]) {
        const link = $(id);
        if (link.download && !available.has(link.download)) link.classList.add("hidden");
      }
      clearTimeout(state.expiryTimer);
      const nextExpiry = data.files.reduce((next, file) =>
        Number.isFinite(file.expires_in) ? Math.min(next, file.expires_in) : next, Infinity);
      if (Number.isFinite(nextExpiry)) {
        const wait = Math.max(1, Math.min(86400, nextExpiry)) * 1000;
        state.expiryTimer = setTimeout(() => loadDownloads(), wait);
      }
      state.downloads = data.files;
      $("nav-downloads-count").textContent = String(state.downloads.length);
      renderDownloadsList();
    } catch {
      if (manual && request === state.filesRequest) showToast("No se pudo actualizar la lista.", "error");
    }
  }

  function renderDownloadsList() {
    const query = ($("downloads-search").value || "").trim().toLowerCase();
    const list = $("downloads-list");
    list.innerHTML = "";

    const filtered = state.downloads.filter((f) => f.filename.toLowerCase().includes(query));
    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.className = "downloads-empty";
      empty.textContent =
        state.downloads.length === 0
          ? "Aún no hay archivos descargados. Pega un enlace arriba para comenzar."
          : "No hay archivos que coincidan con tu búsqueda.";
      list.appendChild(empty);
      return;
    }

    filtered.forEach((file) => {
      const row = document.createElement("div");
      row.className = "download-file-row";

      const info = document.createElement("div");
      info.className = "download-file-row__info";

      const kindPill = document.createElement("span");
      kindPill.className = "file-kind-pill";
      kindPill.textContent = file.ext || file.kind;

      const textWrap = document.createElement("div");
      textWrap.style.minWidth = "0";
      const nameEl = document.createElement("div");
      nameEl.className = "download-file-row__name";
      nameEl.textContent = file.filename;
      const metaEl = document.createElement("div");
      metaEl.className = "download-file-row__meta";
      metaEl.textContent = `${formatBytes(file.size)} · ${file.modified_at.replace("T", " ")}`;
      if (Number.isFinite(file.expires_in)) {
        const expires = new Date(Date.now() + file.expires_in * 1000);
        metaEl.textContent += ` · Caduca el ${expires.toLocaleString("es-ES")}`;
      }
      textWrap.append(nameEl, metaEl);
      info.append(kindPill, textWrap);

      const actions = document.createElement("div");
      actions.className = "download-file-row__actions";

      if (["video", "audio", "image"].includes(file.kind)) {
        const playBtn = document.createElement("button");
        playBtn.type = "button";
        playBtn.className = "btn-small-outline";
        playBtn.textContent = file.kind === "image" ? "Ver" : "Reproducir";
        playBtn.addEventListener("click", () => openPreviewModal(file.filename, file.preview_url, file.kind));
        actions.appendChild(playBtn);
      }

      const dlLink = document.createElement("a");
      dlLink.href = file.download_url;
      dlLink.download = file.filename;
      dlLink.className = "btn-small-green";
      dlLink.textContent = "Descargar";

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-small-danger";
      delBtn.textContent = "Eliminar";
      delBtn.addEventListener("click", () => deleteFile(file.filename));

      actions.append(dlLink, delBtn);
      row.append(info, actions);
      list.appendChild(row);
    });
  }

  $("downloads-search").addEventListener("input", renderDownloadsList);
  $("refresh-downloads-btn").addEventListener("click", () => loadDownloads(true));

  async function deleteFile(filename) {
    try {
      const res = await fetch(`/api/downloads/${encodeURIComponent(filename)}`, { method: "DELETE" });
      if (res.status === 404) {
        loadDownloads();
        throw new Error("Archivo eliminado o caducado.");
      }
      if (!res.ok) throw new Error("No se pudo eliminar.");
      showToast("Archivo eliminado.", "info");
      loadDownloads();
    } catch (err) {
      showToast(err.message || "Error al eliminar archivo.", "error");
    }
  }

  // Inline Subtitles Extraction
  for (const id of ["inline-sub-lang", "inline-sub-format"]) {
    $(id).addEventListener("change", () => {
      $("inline-sub-result").classList.add("hidden");
    });
  }

  $("inline-extract-sub-btn").addEventListener("click", async () => {
    if (!ensureNoAdblock()) return;
    if (!state.currentVideo) return;
    let parsed;
    try {
      parsed = JSON.parse($("inline-sub-lang").value);
    } catch {
      return;
    }
    const fmt = $("inline-sub-format").value || "txt";
    const video = state.currentVideo;
    $("inline-sub-result").classList.add("hidden");
    $("inline-sub-lang").disabled = true;
    $("inline-sub-format").disabled = true;
    $("inline-extract-sub-btn").disabled = true;
    $("inline-extract-sub-btn").textContent = "Extrayendo...";

    try {
      const res = await fetch("/api/subtitles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: state.currentVideo.webpage_url,
          lang: parsed.lang,
          auto: Boolean(parsed.auto),
          format: fmt,
        }),
      });
      const data = await safeJson(res);
      if (video !== state.currentVideo) return;
      if (!res.ok || !data.filename || !data.download_url) {
        throw new Error(data.detail || "No se pudieron extraer los subtítulos.");
      }
      $("inline-download-sub-link").classList.remove("hidden");
      $("inline-sub-result").classList.remove("hidden");
      $("inline-sub-status").textContent = `Guardado: ${data.filename}`;
      $("inline-sub-text").value = data.text || "";
      $("inline-download-sub-link").href = data.download_url;
      $("inline-download-sub-link").download = data.filename;
      loadDownloads();
      showToast("Subtítulos extraídos correctamente.", "success");
    } catch (err) {
      if (video === state.currentVideo) showToast(err.message || "Error al extraer subtítulos.", "error");
    } finally {
      $("inline-sub-lang").disabled = false;
      $("inline-sub-format").disabled = false;
      $("inline-extract-sub-btn").disabled = false;
      $("inline-extract-sub-btn").textContent = "Extraer";
    }
  });

  $("inline-copy-sub-btn").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("inline-sub-text").value);
      showToast("Transcripción copiada al portapapeles.", "success");
    } catch {
      showToast("No se pudo copiar automáticamente.", "error");
    }
  });

  // Modals Helpers
  function openModal(id) {
    $(id).classList.remove("hidden");
  }

  function closeModal(id) {
    $(id).classList.add("hidden");
    if (id === "preview-modal") {
      $("preview-media-container").innerHTML = "";
    }
  }

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModal(backdrop.id);
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    document.querySelectorAll(".modal-backdrop:not(.hidden)").forEach((backdrop) => {
      closeModal(backdrop.id);
    });
  });

  function openPreviewModal(filename, previewUrl, kindHint) {
    const ext = (filename.split(".").pop() || "").toLowerCase();
    const kind =
      kindHint ||
      (["mp3", "m4a", "wav", "ogg", "flac", "aac"].includes(ext)
        ? "audio"
        : ["gif", "png", "jpg", "jpeg", "webp"].includes(ext)
          ? "image"
          : "video");

    $("preview-modal-title").textContent = filename;
    const container = $("preview-media-container");
    container.innerHTML = "";

    if (kind === "audio") {
      const audio = document.createElement("audio");
      audio.controls = true;
      audio.autoplay = true;
      audio.src = previewUrl;
      container.appendChild(audio);
    } else if (kind === "image") {
      const img = document.createElement("img");
      img.src = previewUrl;
      img.alt = filename;
      container.appendChild(img);
    } else {
      const video = document.createElement("video");
      video.controls = true;
      video.autoplay = true;
      video.src = previewUrl;
      container.appendChild(video);
    }

    openModal("preview-modal");
  }

  // Converter Modal Logic
  function openConverterModal(defaultTarget = "mp3") {
    $("converter-target-format").value = defaultTarget;
    syncConverterGifFields();
    openModal("converter-modal");
  }

  function syncConverterGifFields() {
    const isGif = $("converter-target-format").value === "gif";
    $("converter-gif-fields").classList.toggle("hidden", !isGif);
    $("converter-gif-fps").disabled = !isGif;
    $("converter-gif-width").disabled = !isGif;
  }

  $("converter-target-format").addEventListener("change", syncConverterGifFields);
  if ($("open-converter-inline-btn")) {
    $("open-converter-inline-btn").addEventListener("click", () => {
      openConverterModal(initialTool === "convert" && initialTarget ? initialTarget : "mp3");
    });
  }
  if ($("hero-tool-launch-btn")) {
    $("hero-tool-launch-btn").addEventListener("click", () => {
      const btn = $("hero-tool-launch-btn");
      if (btn.dataset.tool === "convert") {
        openConverterModal(btn.dataset.target || "mp3");
      } else if (btn.dataset.tool === "subtitles") {
        openSubtitlesModal(btn.dataset.target || "txt");
      }
    });
  }

  const dropZone = $("converter-drop-zone");
  const fileInput = $("converter-file-input");

  dropZone.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setSelectedConvertFile(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) {
      setSelectedConvertFile(fileInput.files[0]);
    }
  });

  function setSelectedConvertFile(file) {
    if (!file.size || file.size > 2 * 1024 ** 3) {
      state.selectedConvertFile = null;
      fileInput.value = "";
      $("converter-file-label").textContent = "Selecciona otro archivo";
      showToast(!file.size ? "El archivo está vacío." : "El archivo supera el límite de 2 GB.", "error");
      return;
    }
    state.selectedConvertFile = file;
    $("converter-file-label").textContent = `${file.name} (${formatBytes(file.size)})`;
  }

  $("converter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!ensureNoAdblock()) return;
    if (!state.selectedConvertFile) {
      showToast("Selecciona primero un archivo multimedia.", "error");
      return;
    }

    const fd = new FormData();
    fd.append("file", state.selectedConvertFile);
    fd.append("target_format", $("converter-target-format").value);
    fd.append("quality", $("converter-quality").value);
    if ($("converter-target-format").value === "gif") {
      fd.append("gif_fps", $("converter-gif-fps").value || "12");
      fd.append("gif_width", $("converter-gif-width").value || "480");
    }
    if ($("converter-start").value) fd.append("start_time", $("converter-start").value);
    if ($("converter-duration").value) fd.append("duration", $("converter-duration").value);

    $("converter-submit-btn").disabled = true;
    $("converter-submit-btn").textContent = "Subiendo...";

    try {
      const res = await fetch("/api/convert", { method: "POST", body: fd });
      const data = await safeJson(res);
      if (!res.ok || !data.task_id) throw new Error(data.detail || "No se pudo iniciar la conversión.");

      subscribeToTask(data, "converter");
      refreshActiveTasks();
    } catch (err) {
      showToast(err.message || "Error en la conversión.", "error");
    } finally {
      $("converter-submit-btn").disabled = false;
      $("converter-submit-btn").textContent = "Iniciar conversión";
    }
  });

  // Subtitles Modal Logic
  const initialLanguages = $("modal-sub-lang").innerHTML;

  function resetSubtitles(resetLanguages = false) {
    state.subtitleRequest++;
    if (resetLanguages) $("modal-sub-lang").innerHTML = initialLanguages;
    $("modal-sub-error").classList.add("hidden");
    $("modal-sub-textarea").value = "";
    for (const id of ["modal-sub-textarea", "modal-sub-copy-btn", "modal-sub-download-link"]) {
      $(id).classList.add("hidden");
    }
  }

  $("modal-sub-url").addEventListener("input", () => resetSubtitles(true));
  $("modal-sub-lang").addEventListener("change", () => resetSubtitles());
  $("modal-sub-format").addEventListener("change", () => resetSubtitles());

  function openSubtitlesModal(defaultFmt = "txt") {
    $("modal-sub-format").value = defaultFmt;
    const url = $("sf_url").value.trim();
    if (url && url !== $("modal-sub-url").value.trim()) {
      $("modal-sub-url").value = url;
      resetSubtitles(true);
    }
    $("modal-sub-error").classList.add("hidden");
    openModal("subtitles-modal");
  }

  $("modal-sub-detect-btn").addEventListener("click", async () => {
    if (!ensureNoAdblock()) return;
    const url = $("modal-sub-url").value.trim();
    resetSubtitles(true);
    if (!url) {
      $("modal-sub-error").textContent = "Introduce un enlace válido.";
      $("modal-sub-error").classList.remove("hidden");
      return;
    }
    $("modal-sub-detect-btn").disabled = true;
    const request = state.subtitleRequest;
    $("modal-sub-detect-btn").textContent = "Buscando...";

    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url, allow_playlist: false }),
      });
      const data = await safeJson(res);
      if (request !== state.subtitleRequest) return;
      if (!res.ok) throw new Error(data.detail || "Error al detectar idiomas.");

      const subs = data.subtitles || [];
      if (subs.length === 0) {
        throw new Error("Este video no tiene subtítulos ni transcripciones disponibles.");
      }
      const sel = $("modal-sub-lang");
      sel.innerHTML = "";
      subs.forEach((s) => {
        const opt = document.createElement("option");
        opt.value = JSON.stringify({ lang: s.lang, auto: s.auto });
        opt.textContent = `${s.name} (${s.lang})${s.auto ? " [Auto]" : ""}`;
        sel.appendChild(opt);
      });
      showToast(`${subs.length} idiomas detectados.`, "success");
    } catch (err) {
      if (request !== state.subtitleRequest) return;
      $("modal-sub-error").textContent = err.message;
      $("modal-sub-error").classList.remove("hidden");
    } finally {
      $("modal-sub-detect-btn").disabled = false;
      $("modal-sub-detect-btn").textContent = "Detectar idiomas";
    }
  });

  $("modal-sub-extract-btn").addEventListener("click", async () => {
    if (!ensureNoAdblock()) return;
    resetSubtitles();
    const url = $("modal-sub-url").value.trim();
    if (!url) {
      $("modal-sub-error").textContent = "Introduce un enlace válido.";
      $("modal-sub-error").classList.remove("hidden");
      return;
    }
    $("modal-sub-error").classList.add("hidden");

    let lang = $("modal-sub-lang").value;
    let auto = false;
    try {
      const parsed = JSON.parse(lang);
      lang = parsed.lang;
      auto = Boolean(parsed.auto);
    } catch {
      // Plain fallback option value like "es"
    }

    $("modal-sub-extract-btn").disabled = true;
    const request = state.subtitleRequest;
    $("modal-sub-extract-btn").textContent = "Extrayendo...";

    try {
      const res = await fetch("/api/subtitles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url,
          lang,
          auto,
          format: $("modal-sub-format").value || "txt",
        }),
      });
      const data = await safeJson(res);
      if (request !== state.subtitleRequest) return;
      if (!res.ok || !data.filename || !data.download_url) {
        throw new Error(data.detail || "No se pudieron extraer los subtítulos.");
      }

      $("modal-sub-textarea").value = data.text || "";
      $("modal-sub-textarea").classList.remove("hidden");
      $("modal-sub-copy-btn").classList.remove("hidden");
      $("modal-sub-download-link").classList.remove("hidden");
      $("modal-sub-download-link").href = data.download_url;
      $("modal-sub-download-link").download = data.filename;
      loadDownloads();
      showToast("Subtítulos guardados correctamente.", "success");
    } catch (err) {
      if (request !== state.subtitleRequest) return;
      $("modal-sub-error").textContent = err.message;
      $("modal-sub-error").classList.remove("hidden");
    } finally {
      $("modal-sub-extract-btn").disabled = false;
      $("modal-sub-extract-btn").textContent = "Extraer subtítulos";
    }
  });

  $("modal-sub-copy-btn").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("modal-sub-textarea").value);
      showToast("Texto copiado al portapapeles.", "success");
    } catch {
      showToast("No se pudo copiar.", "error");
    }
  });

  if ($("adblock-reload-btn")) {
    $("adblock-reload-btn").addEventListener("click", () => window.location.reload());
  }

  // FAQ Accordion
  document.querySelectorAll(".faq_item_title").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".faq_item");
      const isOpen = item.classList.toggle("open");
      btn.setAttribute("aria-expanded", String(isOpen));
    });
  });

  // Initial Load
  loadHealth();
  loadDownloads();
  refreshActiveTasks();
  setInterval(refreshActiveTasks, 4000);
})();
