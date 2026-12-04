frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		window.soleos_new && window.soleos_new.attachOpenDealButton(frm);
	},
});
