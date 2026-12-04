/**
 * Soleos New Global Client Extensions (Open Deal Buying & Selling Integration)
 */
(function () {
	"use strict";

	window.soleos_new = window.soleos_new || {
		version: "0.0.1",
		attachOpenDealButton(frm) {
			if (!frm || frm.is_new() || !frm.doc || !frm.doc.custom_open_deal) return;
			frm.add_custom_button(__("View Open Deal"), function () {
				frappe.set_route("Form", "Open Deal", frm.doc.custom_open_deal);
			});
		},
	};
})();
