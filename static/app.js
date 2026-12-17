(() => {
  "use strict";

  const initialPlatform = document.body.dataset.initialPlatform || null;
  const initialTool = document.body.dataset.initialTool || null;
  const initialTarget = document.body.dataset.initialTarget || null;

  const state = {
    currentVideo: null,
    activePlatform: initialPlatform,
    activeEventSources: new Map(),
    downloads: [],
    selectedConvertFile: null,
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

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
      if (!res.ok) throw new Error("offline");
      const data = await res.json();
      $("extractors-count").textContent = Number(data.extractors_count || 1700).toLocaleString("es-ES");
      $("downloads-dir-path").textContent = data.downloads_dir || "downloads/";
      const ffmpegStatus = data.ffmpeg_available ? "FFmpeg listo" : "FFmpeg no detectado";
      $("engine-status-text").textContent = `Motor local activo · yt-dlp ${data.yt_dlp_version} · ${ffmpegStatus}`;
      $("footer-versions").textContent = `yt-dlp ${data.yt_dlp_version} · ${Number(data.extractors_count).toLocaleString("es-ES")} extractores · ${ffmpegStatus}`;
    } catch {
      const dot = document.querySelector(".status-dot");
      if (dot) dot.classList.add("offline");
      $("engine-status-text").textContent = "No se pudo conectar con el servidor local.";
    }
  }

  // Removed client-side selectPlatform override: platform pages use real crawlable SEO URLs.

  // URL Input Paste & Clear
  function syncClearBtn() {
    const hasVal = $("sf_url").value.trim().length > 0;
    $("clear-url-btn").classList.toggle("hidden", !hasVal);
  }

  $("sf_url").addEventListener("input", () => {
    syncClearBtn();
    setFormError("");
  });

  $("clear-url-btn").addEventListener("click", () => {
    $("sf_url").value = "";
    syncClearBtn();
    setFormError("");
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
    const rawUrl = $("sf_url").value.trim();
    if (!rawUrl) {
      setFormError("Por favor, pegue el enlace de un video público.");
      $("sf_url").focus();
      return;
    }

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
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "No se pudo analizar el enlace.");
      }

      if (data.type === "playlist") {
        renderPlaylistResult(data);
      } else {
        renderVideoResult(data);
      }
    } catch (err) {
      $("result-section").classList.add("hidden");
      setFormError(err.message || "Error al analizar el enlace.");
    } finally {
      $("result-loading").classList.add("hidden");
      $("sf_submit").disabled = false;
      $("submit-btn-text").textContent = "Descargar";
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
    $("pl-meta").textContent = `${playlist.entry_count || playlist.entries.length} videos encontrados`;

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
    const presetId = $("preset-select").value || "best_mp4";
    startDownload({
      url: state.currentVideo.webpage_url,
      preset_id: presetId,
      include_audio: true,
      title_hint: state.currentVideo.title,
    });
  });

  // Start Download & Track via SSE
  async function startDownload(payload) {
    try {
      const res = await fetch("/api/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const task = await res.json();
      if (!res.ok) throw new Error(task.detail || "No se pudo iniciar la descarga.");

      showToast("Descarga iniciada en segundo plano.", "info");
      subscribeToTask(task.task_id, "result");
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

    if (task.status === "queued" || task.status === "running" || task.status === "processing") {
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn-small-danger";
      cancelBtn.textContent = "Cancelar";
      cancelBtn.addEventListener("click", () => cancelTask(task.task_id));
      actions.appendChild(cancelBtn);
    } else if (task.status === "completed" && task.download_url) {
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

      const revealBtn = document.createElement("button");
      revealBtn.type = "button";
      revealBtn.className = "btn-small-outline";
      revealBtn.textContent = "Ver en carpeta";
      revealBtn.addEventListener("click", () => revealFile(task.filename));

      actions.append(saveLink, playBtn, revealBtn);
    }
  }

  function subscribeToTask(taskId, target = "result") {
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

    if (state.activeEventSources.has(taskId)) {
      state.activeEventSources.get(taskId).close();
    }

    const es = new EventSource(`/api/tasks/${encodeURIComponent(taskId)}/events`);
    state.activeEventSources.set(taskId, es);

    es.onmessage = (event) => {
      try {
        const task = JSON.parse(event.data);
        renderTaskIntoBox(task, ids);
        refreshActiveTasks();
        if (["completed", "error", "cancelled"].includes(task.status)) {
          es.close();
          state.activeEventSources.delete(taskId);
          if (task.status === "completed") {
            showToast(`Listo: ${task.filename}`, "success");
            loadDownloads();
          } else if (task.status === "error") {
            showToast(task.error || "Ocurrió un error en la tarea.", "error");
          }
        }
      } catch {
        // Ignore parse errors on keepalive
      }
    };

    es.onerror = () => {
      es.close();
      state.activeEventSources.delete(taskId);
    };
  }

  async function cancelTask(taskId) {
    try {
      await fetch(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, { method: "POST" });
      showToast("Tarea cancelada.", "info");
      refreshActiveTasks();
    } catch {
      showToast("No se pudo cancelar la tarea.", "error");
    }
  }

  async function refreshActiveTasks() {
    try {
      const res = await fetch("/api/tasks");
      if (!res.ok) return;
      const data = await res.json();
      const active = (data.tasks || []).filter((t) =>
        ["queued", "running", "processing"].includes(t.status)
      );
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
  async function loadDownloads() {
    try {
      const res = await fetch("/api/downloads");
      if (!res.ok) return;
      const data = await res.json();
      state.downloads = data.files || [];
      $("nav-downloads-count").textContent = String(state.downloads.length);
      renderDownloadsList();
    } catch {
      // Ignore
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

      const folderBtn = document.createElement("button");
      folderBtn.type = "button";
      folderBtn.className = "btn-small-outline";
      folderBtn.textContent = "Carpeta";
      folderBtn.addEventListener("click", () => revealFile(file.filename));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-small-danger";
      delBtn.textContent = "Eliminar";
      delBtn.addEventListener("click", () => deleteFile(file.filename));

      actions.append(dlLink, folderBtn, delBtn);
      row.append(info, actions);
      list.appendChild(row);
    });
  }

  $("downloads-search").addEventListener("input", renderDownloadsList);
  $("refresh-downloads-btn").addEventListener("click", loadDownloads);

  async function openDownloadsFolder() {
    try {
      await fetch("/api/downloads/open-folder", { method: "POST" });
    } catch {
      showToast("No se pudo abrir la carpeta.", "error");
    }
  }

  async function revealFile(filename) {
    try {
      await fetch(`/api/downloads/${encodeURIComponent(filename)}/reveal`, { method: "POST" });
    } catch {
      showToast("No se pudo mostrar el archivo.", "error");
    }
  }

  async function deleteFile(filename) {
    try {
      const res = await fetch(`/api/downloads/${encodeURIComponent(filename)}`, { method: "DELETE" });
      if (!res.ok) throw new Error("No se pudo eliminar.");
      showToast("Archivo eliminado.", "info");
      loadDownloads();
    } catch (err) {
      showToast(err.message || "Error al eliminar archivo.", "error");
    }
  }

  $("open-folder-hero-btn").addEventListener("click", openDownloadsFolder);
  $("open-downloads-folder-btn").addEventListener("click", openDownloadsFolder);
  $("guide-open-folder-btn").addEventListener("click", openDownloadsFolder);

  // Inline Subtitles Extraction
  $("inline-extract-sub-btn").addEventListener("click", async () => {
    if (!state.currentVideo) return;
    let parsed;
    try {
      parsed = JSON.parse($("inline-sub-lang").value);
    } catch {
      return;
    }
    const fmt = $("inline-sub-format").value || "txt";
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
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "No se pudieron extraer los subtítulos.");

      $("inline-sub-result").classList.remove("hidden");
      $("inline-sub-status").textContent = `Guardado: ${data.filename}`;
      $("inline-sub-text").value = data.text || "";
      $("inline-download-sub-link").href = data.download_url;
      $("inline-download-sub-link").download = data.filename;
      loadDownloads();
      showToast("Subtítulos extraídos correctamente.", "success");
    } catch (err) {
      showToast(err.message || "Error al extraer subtítulos.", "error");
    } finally {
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
    $("converter-progress-box").classList.add("hidden");
    openModal("converter-modal");
  }

  function syncConverterGifFields() {
    const isGif = $("converter-target-format").value === "gif";
    $("converter-gif-fields").classList.toggle("hidden", !isGif);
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
    state.selectedConvertFile = file;
    $("converter-file-label").textContent = `${file.name} (${formatBytes(file.size)})`;
  }

  $("converter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedConvertFile) {
      showToast("Selecciona primero un archivo multimedia.", "error");
      return;
    }

    const fd = new FormData();
    fd.append("file", state.selectedConvertFile);
    fd.append("target_format", $("converter-target-format").value);
    fd.append("quality", $("converter-quality").value);
    fd.append("gif_fps", $("converter-gif-fps").value || "12");
    fd.append("gif_width", $("converter-gif-width").value || "480");
    if ($("converter-start").value) fd.append("start_time", $("converter-start").value);
    if ($("converter-duration").value) fd.append("duration", $("converter-duration").value);

    $("converter-submit-btn").disabled = true;
    $("converter-submit-btn").textContent = "Subiendo...";

    try {
      const res = await fetch("/api/convert", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "No se pudo iniciar la conversión.");

      subscribeToTask(data.task_id, "converter");
      refreshActiveTasks();
    } catch (err) {
      showToast(err.message || "Error en la conversión.", "error");
    } finally {
      $("converter-submit-btn").disabled = false;
      $("converter-submit-btn").textContent = "Iniciar conversión";
    }
  });

  // Subtitles Modal Logic
  function openSubtitlesModal(defaultFmt = "txt") {
    $("modal-sub-format").value = defaultFmt;
    if ($("sf_url").value.trim()) {
      $("modal-sub-url").value = $("sf_url").value.trim();
    }
    $("modal-sub-error").classList.add("hidden");
    openModal("subtitles-modal");
  }

  $("modal-sub-detect-btn").addEventListener("click", async () => {
    const url = $("modal-sub-url").value.trim();
    if (!url) return;
    $("modal-sub-error").classList.add("hidden");
    $("modal-sub-detect-btn").disabled = true;
    $("modal-sub-detect-btn").textContent = "Buscando...";

    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url, allow_playlist: false }),
      });
      const data = await res.json();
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
      $("modal-sub-error").textContent = err.message;
      $("modal-sub-error").classList.remove("hidden");
    } finally {
      $("modal-sub-detect-btn").disabled = false;
      $("modal-sub-detect-btn").textContent = "Detectar idiomas";
    }
  });

  $("modal-sub-extract-btn").addEventListener("click", async () => {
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
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "No se pudieron extraer los subtítulos.");

      $("modal-sub-textarea").value = data.text || "";
      $("modal-sub-textarea").classList.remove("hidden");
      $("modal-sub-copy-btn").classList.remove("hidden");
      $("modal-sub-download-link").classList.remove("hidden");
      $("modal-sub-download-link").href = data.download_url;
      $("modal-sub-download-link").download = data.filename;
      loadDownloads();
      showToast("Subtítulos guardados correctamente.", "success");
    } catch (err) {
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
