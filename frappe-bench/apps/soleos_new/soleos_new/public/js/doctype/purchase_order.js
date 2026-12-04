frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		window.soleos_new && window.soleos_new.attachOpenDealButton(frm);
	},
});
