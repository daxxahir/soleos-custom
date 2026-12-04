frappe.ui.form.on("Supplier Quotation", {
	refresh(frm) {
		window.soleos_new && window.soleos_new.attachOpenDealButton(frm);
	},
});
