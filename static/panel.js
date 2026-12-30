(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  async function safeJson(res) {
    try {
      return await res.json();
    } catch {
      return {};
    }
  }

  const state = {
    overview: null,
    revenueMode: "current", // "current" | "target"
  };

  function toast(msg, type = "ok") {
    const box = $("panel-toast-container");
    const el = document.createElement("div");
    el.className = `panel-toast ${type}`;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  function money(val) {
    return `$${Number(val || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  // Tab Switching
  const TAB_TITLES = {
    visitas: "Visitas",
    fabrica: "Fábrica SEO Automatizada",
    ingresos: "Ingresos y Simulador de Monetización",
    config: "Configuración e Integraciones",
  };

  document.querySelectorAll(".sidebar-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll(".sidebar-tab").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".panel-view").forEach((v) => v.classList.toggle("hidden", v.id !== `tab-${tab}`));
      $("panel-page-title").textContent = TAB_TITLES[tab] || tab;
    });
  });

  async function loadOverview() {
    try {
      const res = await fetch("/api/admin/overview");
      if (!res.ok) throw new Error("No se pudieron cargar las métricas.");
      state.overview = await res.json();
      renderAll();
    } catch (err) {
      toast(err.message || "Error al cargar el panel.", "err");
    }
  }

  function renderAll() {
    const d = state.overview;
    if (!d) return;
    $("sidebar-pages-count").textContent = String(d.total_pages_count || 0);
    renderVisitas(d);
    renderFabrica(d);
    renderIngresos(d);
    renderConfig(d);
  }

  function renderStatBars(containerId, rows, labelKey, countKey, total) {
    const container = $(containerId);
    container.innerHTML = "";
    if (!rows || rows.length === 0) {
      const empty = document.createElement("p");
      empty.className = "muted-text";
      empty.textContent = "Aún no hay datos registrados.";
      container.appendChild(empty);
      return;
    }
    const denom = Math.max(1, total || rows.reduce((a, r) => a + (r[countKey] || 0), 0));
    rows.forEach((row) => {
      const wrap = document.createElement("div");
      wrap.className = "stat-row";

      const top = document.createElement("div");
      top.className = "stat-row-top";
      const lbl = document.createElement("span");
      lbl.textContent = String(row[labelKey] || "-");
      const val = document.createElement("strong");
      const cnt = Number(row[countKey] || 0);
      const pct = Math.round((cnt / denom) * 100);
      val.textContent = `${cnt.toLocaleString("es-ES")} (${pct}%)`;
      top.append(lbl, val);

      const track = document.createElement("div");
      track.className = "stat-row-track";
      const fill = document.createElement("div");
      fill.className = "stat-row-fill";
      fill.style.width = `${Math.max(4, pct)}%`;
      track.appendChild(fill);

      wrap.append(top, track);
      container.appendChild(wrap);
    });
  }

  function renderVisitas(d) {
    const a = d.analytics;
    $("kpi-total-pages").textContent = String(d.total_pages_count);
    $("kpi-pages-breakdown").textContent = `${d.core_pages_count} base + ${d.factory.dynamic_pages_count} fábrica`;
    $("kpi-total-views").textContent = a.total_views.toLocaleString("es-ES");
    $("kpi-today-views").textContent = `${a.today_views.toLocaleString("es-ES")} hoy`;
    $("kpi-google-views").textContent = a.google_views.toLocaleString("es-ES");
    const share = a.total_views > 0 ? Math.round((a.google_views / a.total_views) * 100) : 0;
    $("kpi-google-share").textContent = `${share}% del tráfico`;
    $("kpi-tool-events").textContent = a.total_tool_events.toLocaleString("es-ES");

    // Daily bar chart
    const chart = $("daily-views-chart");
    chart.innerHTML = "";
    const maxV = Math.max(1, ...a.daily_series.map((s) => s.views));
    a.daily_series.forEach((day) => {
      const col = document.createElement("div");
      col.className = "bar-col";
      col.title = `${day.date}: ${day.views} visitas (${day.google_views} Google)`;

      const stack = document.createElement("div");
      stack.className = "bar-stack";
      const fill = document.createElement("div");
      fill.className = "bar-fill";
      const hPct = day.views > 0 ? Math.max(6, Math.round((day.views / maxV) * 100)) : 2;
      fill.style.height = `${hPct}%`;
      stack.appendChild(fill);

      const lbl = document.createElement("span");
      lbl.className = "bar-label";
      lbl.textContent = day.label;

      col.append(stack, lbl);
      chart.appendChild(col);
    });

    const SOURCE_NAMES = {
      google: "Google",
      ai: "IA (ChatGPT / Perplexity / Gemini)",
      youtube: "YouTube",
      social: "Redes Sociales (TikTok / IG / X)",
      other_search: "Otros buscadores",
      direct: "Directo / Local",
    };
    const mappedSources = a.by_source.map((r) => ({
      label: SOURCE_NAMES[r.source] || r.source,
      cnt: r.cnt,
    }));

    renderStatBars("top-pages-list", a.top_pages, "path", "views", a.total_views);
    renderStatBars("countries-list", a.by_country, "country", "cnt", a.total_views);
    renderStatBars("sources-list", mappedSources, "label", "cnt", a.total_views);
  }

  function renderFabrica(d) {
    const f = d.factory;
    $("fac-published-count").textContent = String(f.dynamic_pages_count);
    $("fac-remaining-count").textContent = String(f.remaining_count);
    $("fac-catalog-count").textContent = String(f.total_blueprint_catalog);
    $("fac-table-badge").textContent = `${f.dynamic_pages_count} activas`;

    const tbody = $("factory-pages-tbody");
    tbody.innerHTML = "";
    if (!f.dynamic_pages.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 3;
      td.textContent = "No hay páginas generadas aún. Pulsa Ejecutar Fábrica arriba.";
      tr.appendChild(td);
      tbody.appendChild(tr);
    } else {
      f.dynamic_pages.forEach((p) => {
        const tr = document.createElement("tr");
        const tdPath = document.createElement("td");
        const link = document.createElement("a");
        link.href = p.path;
        link.target = "_blank";
        link.textContent = p.path;
        tdPath.appendChild(link);

        const tdCluster = document.createElement("td");
        tdCluster.textContent = p.cluster || "-";

        const tdAct = document.createElement("td");
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn-dark-danger";
        delBtn.textContent = "Quitar";
        delBtn.addEventListener("click", () => deleteFactoryPage(p.path));
        tdAct.appendChild(delBtn);

        tr.append(tdPath, tdCluster, tdAct);
        tbody.appendChild(tr);
      });
    }

    const runsList = $("factory-runs-list");
    runsList.innerHTML = "";
    if (!f.recent_runs.length) {
      const empty = document.createElement("p");
      empty.className = "muted-text";
      empty.textContent = "Sin ejecuciones registradas.";
      runsList.appendChild(empty);
    } else {
      f.recent_runs.forEach((run) => {
        const row = document.createElement("div");
        row.className = "stat-row-top";
        const left = document.createElement("span");
        left.textContent = `+${run.pages_created} págs (${run.cluster}) · IndexNow: ${run.indexnow_status}`;
        const right = document.createElement("span");
        right.className = "muted-text";
        right.textContent = (run.created_at || "").replace("T", " ");
        row.append(left, right);
        runsList.appendChild(row);
      });
    }
  }

  function renderIngresos(d) {
    const rev = d.revenue;
    const isTarget = state.revenueMode === "target";
    const block = isTarget ? rev.target_simulation : rev.current;

    $("mode-current-btn").classList.toggle("active", !isTarget);
    $("mode-target-btn").classList.toggle("active", isTarget);
    $("mode-target-btn").textContent = `Simulador Meta (${money(rev.target_simulation.daily_usd)}/día)`;

    $("rev-daily").textContent = money(block.daily_usd);
    $("rev-monthly").textContent = money(block.monthly_usd);
    $("rev-annual").textContent = money(block.annual_usd);
    $("rev-daily-sub").textContent = isTarget
      ? `Con ${rev.target_simulation.visits_per_day_needed.toLocaleString("es-ES")} visitas/día objetivo`
      : `Con ${rev.today_views.toLocaleString("es-ES")} visitas registradas hoy`;

    $("rev-ads-daily").textContent = `${money(block.ads_daily_usd)} / día`;
    $("rev-ads-formula").textContent = `$${rev.rpm_usd.toFixed(2)} por cada 1,000 visitas`;
    $("rev-aff-daily").textContent = `${money(block.affiliates_daily_usd)} / día`;
    $("rev-aff-formula").textContent = `${rev.affiliate_ctr_pct.toFixed(1)}% CTR × $${rev.affiliate_epc_usd.toFixed(2)} por clic`;
    $("rev-real-clicks").textContent = `${rev.total_clicks.toLocaleString("es-ES")} clics`;
    $("rev-real-clicks-usd").textContent = `${money(rev.tracked_clicks_est_usd)} est. por clics reales`;

    // Sync simulator sliders with current config defaults on first load
    if (!$("sim-visits-slider").dataset.touched) {
      $("sim-visits-slider").value = String(Math.max(500, rev.target_simulation.visits_per_day_needed || 44750));
      $("sim-rpm-slider").value = String(rev.rpm_usd);
      $("sim-ctr-slider").value = String(rev.affiliate_ctr_pct);
      $("sim-epc-slider").value = String(rev.affiliate_epc_usd);
      updateSimulator();
    }

    renderStatBars("partner-clicks-list", rev.clicks_by_partner, "partner_name", "clicks", rev.total_clicks);
  }

  function updateSimulator() {
    const visits = Number($("sim-visits-slider").value);
    const rpm = Number($("sim-rpm-slider").value);
    const ctr = Number($("sim-ctr-slider").value);
    const epc = Number($("sim-epc-slider").value);

    $("sim-visits-val").textContent = visits.toLocaleString("es-ES");
    $("sim-rpm-val").textContent = money(rpm);
    $("sim-ctr-val").textContent = `${ctr.toFixed(1)}%`;
    $("sim-epc-val").textContent = money(epc);

    const adsDay = visits * (rpm / 1000);
    const affDay = visits * (ctr / 100) * epc;
    const totalDay = adsDay + affDay;
    $("sim-result-text").textContent =
      `Con ${visits.toLocaleString("es-ES")} visitas/día → ${money(totalDay)}/día (${money(totalDay * 30)}/mes · ${money(totalDay * 365)}/año): ${money(adsDay)} AdSense + ${money(affDay)} Afiliados.`;
  }

  ["sim-visits-slider", "sim-rpm-slider", "sim-ctr-slider", "sim-epc-slider"].forEach((id) => {
    $(id).addEventListener("input", () => {
      $(id).dataset.touched = "1";
      updateSimulator();
    });
  });

  $("mode-current-btn").addEventListener("click", () => {
    state.revenueMode = "current";
    if (state.overview) renderIngresos(state.overview);
  });
  $("mode-target-btn").addEventListener("click", () => {
    state.revenueMode = "target";
    if (state.overview) renderIngresos(state.overview);
  });

  function renderConfig(d) {
    const s = d.settings;
    $("cfg-adsense-enabled").checked = s.adsense_enabled === "true";
    $("cfg-adsense-client").value = s.adsense_client_id || "";
    $("cfg-adsense-slot-top").value = s.adsense_slot_top || "";
    $("cfg-ga4-id").value = s.ga4_measurement_id || "";
    $("cfg-gsc-code").value = s.gsc_verification_code || "";
    $("cfg-affiliates-enabled").checked = s.affiliates_enabled !== "false";
    $("cfg-rpm").value = s.rpm_usd || "3.00";
    $("cfg-target-usd").value = s.target_daily_usd || "179.0";
    $("cfg-ctr").value = s.affiliate_ctr_pct || "1.0";
    $("cfg-epc").value = s.affiliate_epc_usd || "0.10";
    $("cfg-block-us").checked = s.block_us_enabled !== "false";
    $("cfg-blocked-countries").value = s.blocked_countries || "US";
    $("cfg-block-vpn").checked = s.block_vpn_enabled !== "false";
    $("cfg-proxycheck-key").value = s.proxycheck_api_key || "";
    $("cfg-anti-adblock").checked = s.anti_adblock_enabled !== "false";

    const key = s.indexnow_key || "";
    $("cfg-indexnow-key").textContent = key;
    $("cfg-indexnow-link").href = `/${key}.txt`;

    const offersBox = $("offers-editor-list");
    offersBox.innerHTML = "";
    d.offers.forEach((offer) => {
      const card = document.createElement("div");
      card.className = "offer-edit-card";

      const top = document.createElement("div");
      top.className = "offer-edit-top";
      const title = document.createElement("strong");
      title.textContent = `${offer.partner_name} (${offer.category})`;
      const chkLabel = document.createElement("label");
      chkLabel.className = "dark-check";
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.checked = Boolean(offer.active);
      chkLabel.append(chk, document.createTextNode("Activo"));
      top.append(title, chkLabel);

      const urlInput = document.createElement("input");
      urlInput.type = "url";
      urlInput.className = "dark-input";
      urlInput.value = offer.target_url;
      urlInput.placeholder = "https://tu-link-afiliado...";

      const bottom = document.createElement("div");
      bottom.className = "indexnow-key-box";
      const epcInput = document.createElement("input");
      epcInput.type = "number";
      epcInput.step = "0.01";
      epcInput.className = "dark-input";
      epcInput.style.width = "100px";
      epcInput.value = String(offer.est_epc_usd);
      epcInput.title = "EPC estimado (USD)";

      const saveBtn = document.createElement("button");
      saveBtn.type = "button";
      saveBtn.className = "btn-dark-outline";
      saveBtn.textContent = "Guardar link";
      saveBtn.addEventListener("click", async () => {
        try {
          const res = await fetch(`/api/admin/offers/${encodeURIComponent(offer.slug)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              target_url: urlInput.value.trim(),
              est_epc_usd: Number(epcInput.value),
              active: chk.checked,
            }),
          });
          const data = await safeJson(res);
          if (!res.ok) throw new Error(data.detail || "Error al guardar socio.");
          toast(`Socio ${offer.partner_name} actualizado.`, "ok");
          loadOverview();
        } catch (err) {
          toast(err.message, "err");
        }
      });

      bottom.append(document.createTextNode("EPC USD:"), epcInput, saveBtn);
      card.append(top, urlInput, bottom);
      offersBox.appendChild(card);
    });
  }

  // Factory Actions
  $("run-factory-btn").addEventListener("click", async () => {
    $("run-factory-btn").disabled = true;
    try {
      const res = await fetch("/api/admin/factory/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          count: Number($("factory-count-select").value),
          cluster: $("factory-cluster-select").value,
          notify_indexnow: $("factory-indexnow-check").checked,
        }),
      });
      const data = await safeJson(res);
      if (!res.ok) throw new Error(data.detail || "Error en Fábrica SEO.");
      toast(`Fábrica ejecutada: +${data.created_count} páginas creadas.`, "ok");
      loadOverview();
    } catch (err) {
      toast(err.message, "err");
    } finally {
      $("run-factory-btn").disabled = false;
    }
  });

  $("ping-indexnow-btn").addEventListener("click", async () => {
    try {
      const res = await fetch("/api/admin/indexnow/ping", { method: "POST" });
      const data = await res.json();
      if (data.status === "skipped_local") {
        toast("IndexNow omitido en localhost (se enviará automáticamente al publicar en dominio HTTPS).", "ok");
      } else {
        toast(`IndexNow (${data.urls_count} URLs): ${data.status}`, "ok");
      }
    } catch {
      toast("Error al enviar ping IndexNow.", "err");
    }
  });

  async function deleteFactoryPage(path) {
    try {
      const res = await fetch(`/api/admin/factory/page?path=${encodeURIComponent(path)}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("No se pudo eliminar.");
      toast(`Página ${path} retirada.`, "ok");
      loadOverview();
    } catch (err) {
      toast(err.message, "err");
    }
  }

  $("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await fetch("/api/admin/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          adsense_enabled: $("cfg-adsense-enabled").checked,
          adsense_client_id: $("cfg-adsense-client").value.trim(),
          adsense_slot_top: $("cfg-adsense-slot-top").value.trim(),
          ga4_measurement_id: $("cfg-ga4-id").value.trim(),
          gsc_verification_code: $("cfg-gsc-code").value.trim(),
          affiliates_enabled: $("cfg-affiliates-enabled").checked,
          rpm_usd: $("cfg-rpm").value,
          target_daily_usd: $("cfg-target-usd").value,
          affiliate_ctr_pct: $("cfg-ctr").value,
          affiliate_epc_usd: $("cfg-epc").value,
          block_us_enabled: $("cfg-block-us").checked,
          blocked_countries: $("cfg-blocked-countries").value.trim(),
          block_vpn_enabled: $("cfg-block-vpn").checked,
          proxycheck_api_key: $("cfg-proxycheck-key").value.trim(),
          anti_adblock_enabled: $("cfg-anti-adblock").checked,
        }),
      });
      const data = await safeJson(res);
      if (!res.ok) throw new Error(data.detail || "Error al guardar.");
      toast("Configuración guardada correctamente.", "ok");
      loadOverview();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  $("panel-refresh-btn").addEventListener("click", loadOverview);

  loadOverview();
})();
