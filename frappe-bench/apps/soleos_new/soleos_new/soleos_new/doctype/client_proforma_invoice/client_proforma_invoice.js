frappe.ui.form.on("Client Proforma Invoice", {
	refresh(frm) {
		if (frm.doc.open_deal) {
			frm.add_custom_button(__("Open Deal"), () => frappe.set_route("Form", "Open Deal", frm.doc.open_deal));
		}
	},
});
