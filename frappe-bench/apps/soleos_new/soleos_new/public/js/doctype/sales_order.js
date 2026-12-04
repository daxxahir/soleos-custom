frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		window.soleos_new && window.soleos_new.attachOpenDealButton(frm);
	},
});
