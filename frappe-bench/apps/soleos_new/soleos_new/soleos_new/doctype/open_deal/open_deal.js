function fmt_currency(frm, val) {
	return frappe.format(flt(val), { fieldtype: "Currency", options: frm.doc.currency || "INR" });
}

function recompute_commercial_preview(frm) {
	const vendorCost = flt(frm.doc.vendor_material_cost);
	const marginAmt = flt(frm.doc.company_margin_amount);
	const dsc = flt(frm.doc.dsc_charges);
	const other = flt(frm.doc.other_charges);
	const selling = vendorCost + marginAmt + dsc + other;
	const gross = selling - vendorCost;
	const grossPct = selling ? (gross / selling) * 100 : 0;
	frm.set_value("selling_amount", selling);
	frm.set_value("gross_margin", gross);
	frm.set_value("gross_margin_percent", Number(grossPct.toFixed(2)));
}

function render_open_deal_dashboard(frm) {
	const wrapper = frm.fields_dict.comparison_summary_html && frm.fields_dict.comparison_summary_html.$wrapper;
	if (!wrapper) return;

	const proposals = frm.doc.vendor_proposals || [];
	const ledger = frm.doc.payment_ledger || [];

	const cardsHtml = `
		<div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap:12px; margin-bottom:16px;">
			<div style="padding:12px; border:1px solid var(--border-color); border-radius:8px; background:var(--card-bg);">
				<div style="font-size:11px; color:var(--text-muted); text-transform:uppercase;">Purchase Value (Vendor)</div>
				<div style="font-size:18px; font-weight:600; margin-top:4px;">${fmt_currency(frm, frm.doc.vendor_material_cost)}</div>
				<div style="font-size:11px; color:var(--text-muted); margin-top:2px;">Paid: ${fmt_currency(frm, frm.doc.total_vendor_paid)}</div>
			</div>
			<div style="padding:12px; border:1px solid var(--border-color); border-radius:8px; background:var(--card-bg);">
				<div style="font-size:11px; color:var(--text-muted); text-transform:uppercase;">Sales Value (Client)</div>
				<div style="font-size:18px; font-weight:600; margin-top:4px;">${fmt_currency(frm, frm.doc.selling_amount)}</div>
				<div style="font-size:11px; color:var(--text-muted); margin-top:2px;">Received: ${fmt_currency(frm, frm.doc.total_client_received)}</div>
			</div>
			<div style="padding:12px; border:1px solid var(--border-color); border-radius:8px; background:var(--card-bg);">
				<div style="font-size:11px; color:var(--text-muted); text-transform:uppercase;">Gross Margin</div>
				<div style="font-size:18px; font-weight:600; margin-top:4px;">${fmt_currency(frm, frm.doc.gross_margin)}</div>
				<div style="font-size:11px; color:var(--text-muted); margin-top:2px;">Before taxes &amp; expenses (${flt(frm.doc.gross_margin_percent).toFixed(1)}%)</div>
			</div>
			<div style="padding:12px; border:1px solid var(--border-color); border-radius:8px; background:var(--card-bg);">
				<div style="font-size:11px; color:var(--text-muted); text-transform:uppercase;">Client Outstanding</div>
				<div style="font-size:18px; font-weight:600; margin-top:4px;">${fmt_currency(frm, frm.doc.client_outstanding)}</div>
				<div style="font-size:11px; color:var(--text-muted); margin-top:2px;">Vendor Outst: ${fmt_currency(frm, frm.doc.vendor_outstanding)}</div>
			</div>
		</div>
	`;

	let proposalsHtml = "<div class='text-muted small' style='margin-bottom:14px;'>No vendor proposals linked yet. Add rows in Vendor Proposals or link a Supplier Quotation.</div>";
	if (proposals.length) {
		const rows = proposals
			.map((p, idx) => {
				const selectedBadge = p.is_selected
					? "<span class='indicator-pill green'>Selected</span>"
					: `<button type='button' class='btn btn-xs btn-default soleos-select-vendor' data-idx='${idx}'>Select Vendor</button>`;
				return `<tr>
					<td><strong>${frappe.utils.escape_html(p.supplier_name || p.supplier || "")}</strong></td>
					<td>${frappe.utils.escape_html(p.supplier_quotation || "-")}</td>
					<td style="text-align:right;">${fmt_currency(frm, p.quoted_amount)}</td>
					<td>${p.lead_time_days || "-"} d</td>
					<td>${p.technical_score || "-"}</td>
					<td>${selectedBadge}</td>
				</tr>`;
			})
			.join("");
		proposalsHtml = `
			<div style="margin-bottom:16px;">
				<div style="font-weight:600; margin-bottom:6px;">Vendor Proposal Comparison</div>
				<table class="table table-bordered table-condensed" style="font-size:12px; margin-bottom:0;">
					<thead><tr><th>Vendor</th><th>Quotation</th><th style="text-align:right;">Quoted Cost</th><th>Lead Time</th><th>Score</th><th>Selection</th></tr></thead>
					<tbody>${rows}</tbody>
				</table>
			</div>
		`;
	}

	let ledgerHtml = "";
	if (ledger.length) {
		const lrows = ledger
			.map(
				(l) => `<tr>
					<td>${frappe.utils.escape_html(l.transaction_side || "")}</td>
					<td>${frappe.utils.escape_html(l.party || "")}</td>
					<td style="text-align:right;">${fmt_currency(frm, l.amount)}</td>
					<td>${frappe.utils.escape_html(l.status || "")}</td>
					<td>${frappe.utils.escape_html(l.utr_number || "-")}</td>
					<td>${l.client_notified ? "Yes" : "No"}</td>
				</tr>`
			)
			.join("");
		ledgerHtml = `
			<div>
				<div style="font-weight:600; margin-bottom:6px;">Payment Settlement &amp; UTR Ledger</div>
				<table class="table table-bordered table-condensed" style="font-size:12px; margin-bottom:0;">
					<thead><tr><th>Side</th><th>Party</th><th style="text-align:right;">Amount</th><th>Status</th><th>UTR</th><th>Notified</th></tr></thead>
					<tbody>${lrows}</tbody>
				</table>
			</div>
		`;
	}

	wrapper.html(cardsHtml + proposalsHtml + ledgerHtml);

	wrapper.find(".soleos-select-vendor").on("click", function () {
		const idx = Number($(this).attr("data-idx"));
		const proposal = proposals[idx];
		if (!proposal || frm.is_new()) {
			frappe.msgprint(__("Please save the Open Deal first before confirming vendor selection."));
			return;
		}
		frappe.call({
			method: "soleos_new.api.select_deal_vendor",
			args: {
				deal_name: frm.doc.name,
				supplier: proposal.supplier,
				quotation: proposal.supplier_quotation || null,
				quoted_amount: proposal.quoted_amount,
			},
			callback: () => frm.reload_doc(),
		});
	});
}

function prompt_item_and_run(frm, title, method, extraFields = []) {
	const needsItem = !(frm.doc.items || []).some((r) => r.item_code);
	const fields = needsItem
		? [{ fieldname: "fallback_item_code", fieldtype: "Link", options: "Item", label: __("Item Code"), reqd: 1 }, ...extraFields]
		: extraFields;

	if (!fields.length) {
		frappe.call({
			method,
			args: { deal_name: frm.doc.name },
			callback: (r) => {
				if (r.message && r.message.doctype && r.message.name) {
					frappe.show_alert({ message: __("Created {0} {1}", [r.message.doctype, r.message.name]), indicator: "green" });
					frm.reload_doc();
				}
			},
		});
		return;
	}

	const d = new frappe.ui.Dialog({
		title: __(title),
		fields,
		primary_action_label: __("Create"),
		primary_action(values) {
			d.hide();
			frappe.call({
				method,
				args: { deal_name: frm.doc.name, ...values },
				callback: (r) => {
					if (r.message && r.message.doctype && r.message.name) {
						frappe.show_alert({ message: __("Created {0} {1}", [r.message.doctype, r.message.name]), indicator: "green" });
						frm.reload_doc();
					}
				},
			});
		},
	});
	d.show();
}

frappe.ui.form.on("Open Deal", {
	refresh(frm) {
		render_open_deal_dashboard(frm);
		if (frm.is_new()) return;

		if (!frm.doc.client_proforma_invoice && frm.doc.customer) {
			frm.add_custom_button(__("Client Proforma Invoice"), () => {
				frappe.call({
					method: "soleos_new.api.create_client_pi",
					args: { deal_name: frm.doc.name },
					callback: (r) => {
						if (r.message && r.message.name) {
							frappe.set_route("Form", "Client Proforma Invoice", r.message.name);
						}
					},
				});
			}, __("Selling Flow"));
		}

		if (!frm.doc.quotation && frm.doc.customer) {
			frm.add_custom_button(__("Client Quotation"), () => {
				prompt_item_and_run(frm, "Create Client Quotation", "soleos_new.api.create_selling_quotation");
			}, __("Selling Flow"));
		}

		if (!frm.doc.sales_order && frm.doc.customer) {
			frm.add_custom_button(__("Client PO & Sales Order"), () => {
				prompt_item_and_run(frm, "Record Customer PO & Create Sales Order", "soleos_new.api.create_selling_order", [
					{ fieldname: "customer_po_number", fieldtype: "Data", label: __("Customer PO Number"), default: frm.doc.customer_po_number || "" },
					{ fieldname: "customer_po_date", fieldtype: "Date", label: __("Customer PO Date"), default: frm.doc.customer_po_date || frappe.datetime.get_today() },
				]);
			}, __("Selling Flow"));
		}

		if (frm.doc.sales_order && !frm.doc.sales_invoice) {
			frm.add_custom_button(__("Sales Invoice"), () => {
				frappe.call({
					method: "soleos_new.api.create_deal_invoice",
					args: { deal_name: frm.doc.name, side: "selling" },
					callback: (r) => {
						if (r.message && r.message.name) {
							frappe.set_route("Form", "Sales Invoice", r.message.name);
						}
					},
				});
			}, __("Selling Flow"));
		}

		if (frm.doc.selected_supplier && !frm.doc.purchase_order) {
			frm.add_custom_button(__("Vendor Purchase Order"), () => {
				prompt_item_and_run(frm, "Create Vendor Purchase Order", "soleos_new.api.create_vendor_po");
			}, __("Buying Flow"));
		}

		if (frm.doc.selected_supplier) {
			frm.add_custom_button(__("Record Vendor PI"), () => {
				frappe.new_doc("Vendor Proforma Invoice", {
					open_deal: frm.doc.name,
					supplier: frm.doc.selected_supplier,
					purchase_order: frm.doc.purchase_order,
					currency: frm.doc.currency || "INR",
					pi_amount: frm.doc.vendor_material_cost,
				});
			}, __("Buying Flow"));

			frm.add_custom_button(__("Record POA"), () => {
				frappe.new_doc("Vendor PO Acknowledgement", {
					open_deal: frm.doc.name,
					supplier: frm.doc.selected_supplier,
					purchase_order: frm.doc.purchase_order,
				});
			}, __("Buying Flow"));
		}

		if (frm.doc.purchase_order && !frm.doc.purchase_invoice) {
			frm.add_custom_button(__("Purchase Invoice"), () => {
				frappe.call({
					method: "soleos_new.api.create_deal_invoice",
					args: { deal_name: frm.doc.name, side: "buying" },
					callback: (r) => {
						if (r.message && r.message.name) {
							frappe.set_route("Form", "Purchase Invoice", r.message.name);
						}
					},
				});
			}, __("Buying Flow"));
		}

		if (frm.doc.selected_supplier) {
			frm.add_custom_button(__("Publish Vendor UTR"), () => {
				const d = new frappe.ui.Dialog({
					title: __("Publish Vendor Payment & UTR"),
					fields: [
						{ fieldname: "amount", fieldtype: "Currency", label: __("Paid Amount"), reqd: 1, default: frm.doc.vendor_outstanding || frm.doc.vendor_material_cost },
						{ fieldname: "utr_number", fieldtype: "Data", label: __("UTR Reference Number"), reqd: 1 },
						{ fieldname: "payment_entry", fieldtype: "Link", options: "Payment Entry", label: __("Linked Payment Entry") },
						{ fieldname: "remarks", fieldtype: "Data", label: __("Remarks") },
					],
					primary_action_label: __("Publish UTR & Notify Client"),
					primary_action(values) {
						d.hide();
						frappe.call({
							method: "soleos_new.api.publish_vendor_utr",
							args: { deal_name: frm.doc.name, ...values },
							callback: () => frm.reload_doc(),
						});
					},
				});
				d.show();
			}, __("Settlement"));
		}
	},

	vendor_material_cost: recompute_commercial_preview,
	company_margin_amount: recompute_commercial_preview,
	dsc_charges: recompute_commercial_preview,
	other_charges: recompute_commercial_preview,
	company_margin_percent(frm) {
		const vc = flt(frm.doc.vendor_material_cost);
		if (vc) {
			frm.set_value("company_margin_amount", Number(((vc * flt(frm.doc.company_margin_percent)) / 100).toFixed(2)));
		}
	},
});
