frappe.ui.form.on("Quotation", {
	refresh(frm) {
		window.soleos_new && window.soleos_new.attachOpenDealButton(frm);
	},
});
