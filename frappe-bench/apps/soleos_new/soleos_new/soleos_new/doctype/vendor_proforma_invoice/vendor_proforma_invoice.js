frappe.ui.form.on("Vendor Proforma Invoice", {
	refresh(frm) {
		if (frm.doc.open_deal) {
			frm.add_custom_button(__("Open Deal"), () => frappe.set_route("Form", "Open Deal", frm.doc.open_deal));
		}
		if (!frm.is_new() && frm.doc.verification_status !== "Verified") {
			frm.add_custom_button(__("Mark Verified"), () => {
				frappe.call({
					method: "soleos_new.api.verify_vendor_document",
					args: { doctype: frm.doctype, docname: frm.doc.name, verification_status: "Verified" },
					callback: () => frm.reload_doc(),
				});
			});
		}
	},
});
