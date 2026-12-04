(function () {
  "use strict";

  const CTX = window.SOLEOS_PORTAL_CTX || {};
  const state = {
    deals: [],
    selectedDealName: CTX.initial_deal || "",
    detail: null,
    activeTab: "process",
    search: "",
    selectedCustomer: CTX.initial_customer || "",
  };

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtMoney(amount, currency) {
    const num = Number(amount || 0);
    const cur = currency || "INR";
    return `${cur} ${num.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
  }

  function stageLabel(stateKey) {
    if (stateKey === "done") return "Done";
    if (stateKey === "in_process") return "In Process";
    return "Pending";
  }

  function dealBadgeClass(status) {
    if (status === "Completed") return "scp-badge scp-badge-done";
    if (status === "Cancelled") return "scp-badge scp-badge-warn";
    return "scp-badge scp-badge-in_process";
  }

  async function apiCall(method, args = {}, httpMethod = "GET") {
    let url = `/api/method/${method}`;
    const opts = {
      method: httpMethod,
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "X-Frappe-CSRF-Token": CTX.csrf_token || "",
      },
    };
    if (httpMethod === "GET") {
      const qs = new URLSearchParams();
      Object.entries(args).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "") qs.set(k, v);
      });
      const qStr = qs.toString();
      if (qStr) url += `?${qStr}`;
    } else {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(args);
    }
    const resp = await fetch(url, opts);
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.exception || data._server_messages || `HTTP ${resp.status}`);
    }
    return data.message;
  }

  function renderKpis(kpis) {
    const el = document.getElementById("scp-kpi-grid");
    const cards = [
      { label: "Total Open Deals", value: kpis.total_deals, sub: `${kpis.in_process_deals} in process · ${kpis.completed_deals} completed` },
      { label: "Total Deal Value", value: fmtMoney(kpis.total_selling, "INR"), sub: "Agreed client commercial value" },
      { label: "Client Paid / Received", value: fmtMoney(kpis.total_client_received, "INR"), sub: `Outstanding: ${fmtMoney(kpis.client_outstanding, "INR")}` },
      { label: "Vendor Paid / Settled", value: fmtMoney(kpis.total_vendor_paid, "INR"), sub: `Vendor Outst: ${fmtMoney(kpis.vendor_outstanding, "INR")}` },
    ];
    el.innerHTML = cards
      .map(
        (c) => `<div class="scp-kpi-card">
          <div class="scp-kpi-label">${esc(c.label)}</div>
          <div class="scp-kpi-value">${esc(c.value)}</div>
          <div class="scp-kpi-sub">${esc(c.sub)}</div>
        </div>`
      )
      .join("");
  }

  function renderDealList() {
    const q = state.search.trim().toLowerCase();
    const filtered = state.deals.filter((d) => {
      if (!q) return true;
      return (
        (d.name || "").toLowerCase().includes(q) ||
        (d.deal_title || "").toLowerCase().includes(q) ||
        (d.customer_name || "").toLowerCase().includes(q) ||
        (d.selected_supplier_name || "").toLowerCase().includes(q) ||
        (d.status || "").toLowerCase().includes(q)
      );
    });
    document.getElementById("scp-deal-count").textContent = String(filtered.length);
    const listEl = document.getElementById("scp-deal-list");
    if (!filtered.length) {
      listEl.innerHTML = `<div class="scp-empty">No Open Deals found for this account.</div>`;
      return;
    }
    listEl.innerHTML = filtered
      .map(
        (d) => `<div class="scp-deal-item ${d.name === state.selectedDealName ? "active" : ""}" data-deal="${esc(d.name)}">
          <div class="scp-deal-item-top">
            <span class="scp-deal-id">${esc(d.name)}</span>
            <span class="${dealBadgeClass(d.status)}">${esc(d.status)}</span>
          </div>
          <div class="scp-deal-title">${esc(d.deal_title)}</div>
          <div class="scp-deal-meta">
            ${esc(d.customer_name || d.customer)}<br/>
            Vendor: ${esc(d.selected_supplier_name || d.selected_supplier || "Awaiting Selection")} · ${fmtMoney(d.selling_amount, d.currency)}
          </div>
        </div>`
      )
      .join("");

    listEl.querySelectorAll(".scp-deal-item").forEach((node) => {
      node.addEventListener("click", () => loadDealDetail(node.getAttribute("data-deal")));
    });
  }

  function renderProcessTab(data) {
    const d = data.deal;
    const stagesHtml = data.process_stages
      .map(
        (s) => `<div class="scp-stage-card">
          <div class="scp-stage-head">
            <span class="scp-deal-id">Step ${s.step}</span>
            <span class="scp-badge scp-badge-${s.state}">${stageLabel(s.state)}</span>
          </div>
          <div class="scp-stage-title">${esc(s.title)}</div>
          <div class="scp-stage-detail">${esc(s.detail)}</div>
        </div>`
      )
      .join("");

    return `
      <h3 style="margin:0 0 10px; font-size:15px;">Step-by-Step Deal Progress (Done vs In Process)</h3>
      <div class="scp-stages-grid">${stagesHtml}</div>
      <div class="scp-kpi-grid" style="margin-bottom:0;">
        <div class="scp-kpi-card">
          <div class="scp-kpi-label">Vendor Cost (Buying)</div>
          <div class="scp-kpi-value">${fmtMoney(d.vendor_material_cost, d.currency)}</div>
          <div class="scp-kpi-sub">Selected Vendor: ${esc(d.selected_supplier_name || "Pending")}</div>
        </div>
        <div class="scp-kpi-card">
          <div class="scp-kpi-label">Margin &amp; Charges</div>
          <div class="scp-kpi-value">${fmtMoney(d.company_margin_amount + d.dsc_charges + d.other_charges, d.currency)}</div>
          <div class="scp-kpi-sub">Margin + DSC (${fmtMoney(d.dsc_charges, d.currency)}) + Other</div>
        </div>
        <div class="scp-kpi-card">
          <div class="scp-kpi-label">Client Selling Value</div>
          <div class="scp-kpi-value">${fmtMoney(d.selling_amount, d.currency)}</div>
          <div class="scp-kpi-sub">Paid: ${fmtMoney(d.total_client_received, d.currency)} · Outst: ${fmtMoney(d.client_outstanding, d.currency)}</div>
        </div>
        <div class="scp-kpi-card">
          <div class="scp-kpi-label">Vendor Settlement</div>
          <div class="scp-kpi-value">${fmtMoney(d.total_vendor_paid, d.currency)}</div>
          <div class="scp-kpi-sub">Pending to Vendor: ${fmtMoney(d.vendor_outstanding, d.currency)}</div>
        </div>
      </div>
    `;
  }

  function renderProposalsTab(data) {
    const proposals = data.vendor_proposals || [];
    if (!proposals.length) {
      return `<div class="scp-empty">No vendor proposals uploaded yet.</div>`;
    }
    const rows = proposals
      .map((p) => {
        const actionCell = p.is_selected
          ? `<span class="scp-badge scp-badge-done">Selected by Client</span>`
          : data.can_select_vendor
            ? `<button type="button" class="scp-btn scp-btn-primary scp-select-vendor-btn" data-supplier="${esc(p.supplier)}" data-quotation="${esc(p.supplier_quotation || "")}">Select Vendor</button>`
            : `<span class="scp-badge">Not Selected</span>`;
        const attach = p.proposal_attachment
          ? `<a href="${esc(p.proposal_attachment)}" target="_blank">View File</a>`
          : "-";
        return `<tr>
          <td><strong>${esc(p.supplier_name)}</strong></td>
          <td>${esc(p.supplier_quotation || "-")}</td>
          <td>${fmtMoney(p.quoted_amount, data.deal.currency)}</td>
          <td>${p.lead_time_days ? `${p.lead_time_days} days` : "-"}</td>
          <td>${p.technical_score ?? "-"}</td>
          <td>${esc(p.warranty_terms || "-")}</td>
          <td>${esc(p.payment_terms || "-")}</td>
          <td>${attach}</td>
          <td>${actionCell}</td>
        </tr>`;
      })
      .join("");
    return `<div class="scp-table-wrap">
      <table class="scp-table">
        <thead><tr><th>Vendor</th><th>Quotation</th><th>Quoted Cost</th><th>Lead Time</th><th>Score</th><th>Warranty</th><th>Payment Terms</th><th>Attachment</th><th>Selection</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
  }

  function renderDocumentsTab(data) {
    const d = data.deal;
    const docs = data.documents || {};
    const entries = [
      { label: "Client Proforma Invoice", obj: docs.client_proforma_invoice, link: null },
      { label: "Client Quotation", obj: docs.quotation, link: docs.quotation ? `/quotations/${encodeURIComponent(docs.quotation.name)}` : null },
      { label: "Sales Order (Client PO: " + (d.customer_po_number || "-") + ")", obj: docs.sales_order, link: docs.sales_order ? `/orders/${encodeURIComponent(docs.sales_order.name)}` : null },
      { label: "Final Tax Sales Invoice", obj: docs.sales_invoice, link: docs.sales_invoice ? `/invoices/${encodeURIComponent(docs.sales_invoice.name)}` : null },
      { label: "Vendor Purchase Order", obj: docs.purchase_order, link: null },
      { label: "Vendor Proforma Invoice", obj: docs.vendor_proforma_invoice, link: null },
      { label: "Vendor PO Acknowledgement (POA)", obj: docs.vendor_po_acknowledgement, link: null },
      { label: "Vendor Purchase Invoice", obj: docs.purchase_invoice, link: null },
    ];
    const cardsHtml = entries
      .map((e) => {
        const name = e.obj ? e.obj.name : "Pending";
        const status = e.obj ? e.obj.status : "Not Created";
        const cls = status === "Verified" || status === "Submitted" || status === "Paid" || status === "Completed" ? "scp-badge scp-badge-done" : "scp-badge scp-badge-in_process";
        const linkHtml = e.link ? `<div><a href="${esc(e.link)}" style="font-size:12px;">Open Portal Document &rarr;</a></div>` : "";
        return `<div class="scp-doc-card">
          <div class="scp-doc-type">${esc(e.label)}</div>
          <div class="scp-doc-name">${esc(name)}</div>
          <div><span class="${e.obj ? cls : "scp-badge"}">${esc(status)}</span></div>
          ${linkHtml}
        </div>`;
      })
      .join("");

    let itemsHtml = "";
    if (data.items && data.items.length) {
      const irows = data.items
        .map(
          (it) => `<tr>
            <td>${esc(it.item_name || it.item_code || "-")}</td>
            <td>${it.qty} ${esc(it.uom || "")}</td>
            <td>${fmtMoney(it.vendor_amount, d.currency)}</td>
            <td>${fmtMoney(it.selling_amount, d.currency)}</td>
          </tr>`
        )
        .join("");
      itemsHtml = `<h4 style="margin:18px 0 8px; font-size:14px;">Deal Line Items</h4>
        <div class="scp-table-wrap"><table class="scp-table">
          <thead><tr><th>Item</th><th>Qty</th><th>Vendor Cost</th><th>Client Price</th></tr></thead>
          <tbody>${irows}</tbody>
        </table></div>`;
    }

    return `<div class="scp-docs-grid">${cardsHtml}</div>${itemsHtml}`;
  }

  function renderPaymentsTab(data) {
    const ledger = data.payment_ledger || [];
    if (!ledger.length) {
      return `<div class="scp-empty">No client or vendor payment settlements recorded yet.</div>`;
    }
    const rows = ledger
      .map((l) => {
        const badge = l.status === "Received" || l.status === "Paid" || l.status === "Verified" ? "scp-badge scp-badge-done" : "scp-badge scp-badge-warn";
        const proof = l.payment_proof ? `<a href="${esc(l.payment_proof)}" target="_blank">Proof</a>` : "-";
        return `<tr>
          <td><strong>${esc(l.transaction_side)}</strong></td>
          <td>${esc(l.party || "-")}</td>
          <td>${fmtMoney(l.amount, data.deal.currency)}</td>
          <td><span class="${badge}">${esc(l.status)}</span></td>
          <td><code>${esc(l.utr_number || "-")}</code></td>
          <td>${esc(l.payment_timestamp || "-")}</td>
          <td>${proof}</td>
          <td>${l.client_notified ? '<span class="scp-badge scp-badge-done">Notified</span>' : "-"}</td>
        </tr>`;
      })
      .join("");
    return `<div class="scp-table-wrap">
      <table class="scp-table">
        <thead><tr><th>Side</th><th>Party</th><th>Amount</th><th>Status</th><th>UTR Reference</th><th>Timestamp</th><th>Proof</th><th>Client Alert</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
  }

  function renderTimelineTab(data) {
    const items = data.activity_timeline || [];
    if (!items.length) {
      return `<div class="scp-empty">No timeline activities recorded yet.</div>`;
    }
    return `<div class="scp-timeline">
      ${items
        .map(
          (t) => `<div class="scp-timeline-item">
            <div class="scp-timeline-time">${esc(t.timestamp)} · <strong>${esc(t.stage)}</strong></div>
            <div class="scp-timeline-msg">${esc(t.summary)}</div>
          </div>`
        )
        .join("")}
    </div>`;
  }

  function renderDealDetail() {
    const panel = document.getElementById("scp-deal-detail");
    const data = state.detail;
    if (!data) {
      panel.innerHTML = `<div class="scp-empty">Select an Open Deal to inspect its live progress, documents, UTRs, and timeline.</div>`;
      return;
    }
    const d = data.deal;
    const prog = data.progress_summary;

    let tabHtml = "";
    if (state.activeTab === "process") tabHtml = renderProcessTab(data);
    else if (state.activeTab === "proposals") tabHtml = renderProposalsTab(data);
    else if (state.activeTab === "documents") tabHtml = renderDocumentsTab(data);
    else if (state.activeTab === "payments") tabHtml = renderPaymentsTab(data);
    else if (state.activeTab === "timeline") tabHtml = renderTimelineTab(data);

    panel.innerHTML = `
      <div class="scp-detail-body">
        <div class="scp-detail-header">
          <div>
            <span class="scp-deal-id">${esc(d.name)}</span>
            <span class="${dealBadgeClass(d.status)}" style="margin-left:8px;">${esc(d.status)}</span>
            <h2 class="scp-detail-title">${esc(d.deal_title)}</h2>
            <div class="scp-deal-meta">
              Client: <strong>${esc(d.customer_name || d.customer)}</strong> · Capacity: ${esc(d.project_capacity_mw || "-")} MW · Location: ${esc(d.project_location || "-")}
            </div>
          </div>
          <div class="scp-progress-wrap">
            <div style="display:flex; justify-content:space-between; font-size:12px; font-weight:600;">
              <span>Overall Progress (${prog.done_count}/${prog.done_count + prog.in_process_count + prog.pending_count} steps done)</span>
              <span>${prog.percent}%</span>
            </div>
            <div class="scp-progress-bar"><div class="scp-progress-fill" style="width:${prog.percent}%;"></div></div>
          </div>
        </div>

        <div class="scp-tabs">
          <button class="scp-tab-btn ${state.activeTab === "process" ? "active" : ""}" data-tab="process">Process &amp; Status</button>
          <button class="scp-tab-btn ${state.activeTab === "proposals" ? "active" : ""}" data-tab="proposals">Vendor Proposals (${(data.vendor_proposals || []).length})</button>
          <button class="scp-tab-btn ${state.activeTab === "documents" ? "active" : ""}" data-tab="documents">Sheets &amp; Documents</button>
          <button class="scp-tab-btn ${state.activeTab === "payments" ? "active" : ""}" data-tab="payments">Payments &amp; UTRs (${(data.payment_ledger || []).length})</button>
          <button class="scp-tab-btn ${state.activeTab === "timeline" ? "active" : ""}" data-tab="timeline">Timeline (${(data.activity_timeline || []).length})</button>
        </div>

        <div>${tabHtml}</div>
      </div>
    `;

    panel.querySelectorAll(".scp-tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeTab = btn.getAttribute("data-tab");
        renderDealDetail();
      });
    });

    panel.querySelectorAll(".scp-select-vendor-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const supplier = btn.getAttribute("data-supplier");
        const quotation = btn.getAttribute("data-quotation");
        btn.disabled = true;
        btn.textContent = "Selecting...";
        try {
          await apiCall(
            "soleos_new.api.customer_select_vendor",
            { deal_name: d.name, supplier, quotation: quotation || null },
            "POST"
          );
          await loadOverview(false);
          await loadDealDetail(d.name);
        } catch (err) {
          alert(err.message || "Failed to select vendor");
          btn.disabled = false;
          btn.textContent = "Select Vendor";
        }
      });
    });
  }

  async function loadDealDetail(dealName) {
    if (!dealName) return;
    state.selectedDealName = dealName;
    renderDealList();
    try {
      state.detail = await apiCall("soleos_new.api.get_customer_deal_detail", { deal_name: dealName });
      renderDealDetail();
    } catch (err) {
      document.getElementById("scp-deal-detail").innerHTML = `<div class="scp-empty">${esc(err.message)}</div>`;
    }
  }

  async function loadOverview(autoSelect = true) {
    try {
      const data = await apiCall("soleos_new.api.get_customer_deals", { customer: state.selectedCustomer });
      state.deals = data.deals || [];
      renderKpis(data.kpis);

      const banner = document.getElementById("scp-customer-banner");
      if (data.customer) {
        banner.textContent = `Showing Open Deals for ${data.customer}`;
      } else if (data.is_reviewer) {
        banner.textContent = `Internal Reviewer Preview · Showing ${state.deals.length} Open Deals across Customers`;
      } else {
        banner.textContent = "No Customer record linked to your login yet.";
      }

      const custSelect = document.getElementById("scp-customer-filter");
      if (data.is_reviewer && (data.customer_options || []).length > 1) {
        custSelect.style.display = "inline-block";
        custSelect.innerHTML =
          `<option value="">All Customers (${data.customer_options.length})</option>` +
          data.customer_options
            .map((c) => `<option value="${esc(c)}" ${c === state.selectedCustomer ? "selected" : ""}>${esc(c)}</option>`)
            .join("");
      }

      renderDealList();
      if (autoSelect && state.deals.length) {
        const target = state.deals.find((d) => d.name === state.selectedDealName) ? state.selectedDealName : state.deals[0].name;
        await loadDealDetail(target);
      } else if (!state.deals.length) {
        state.detail = null;
        renderDealDetail();
      }
    } catch (err) {
      document.getElementById("scp-customer-banner").textContent = err.message || "Failed to load deals.";
    }
  }

  document.getElementById("scp-search-input").addEventListener("input", (ev) => {
    state.search = ev.target.value || "";
    renderDealList();
  });

  document.getElementById("scp-customer-filter").addEventListener("change", (ev) => {
    state.selectedCustomer = ev.target.value || "";
    loadOverview(true);
  });

  document.getElementById("scp-refresh-btn").addEventListener("click", () => {
    loadOverview(false);
    if (state.selectedDealName) loadDealDetail(state.selectedDealName);
  });

  document.getElementById("scp-logout-btn").addEventListener("click", async () => {
    await apiCall("logout", {}, "POST");
    window.location.href = "/login?redirect-to=/customer-deals";
  });

  loadOverview(true);
})();
