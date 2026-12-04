from __future__ import annotations

import frappe

from soleos_new.services.customer_portal_service import (
	customer_select_deal_vendor,
	get_customer_deal_detail_data,
	get_customer_portal_overview,
)
from soleos_new.services.open_deal_service import (
	create_client_pi_doc,
	create_invoice_for_deal,
	create_selling_order_doc,
	create_selling_quotation_doc,
	create_vendor_po_doc,
	publish_vendor_utr_on_deal,
	select_vendor_for_deal,
)


@frappe.whitelist()
def ping() -> dict:
	"""Health check confirming soleos_new is installed and active."""
	return {"app": "soleos_new", "status": "ok"}


@frappe.whitelist()
def get_purchase_selling_summary() -> dict:
	"""Return summary counts for Open Deals and core Buying/Selling DocTypes."""
	doctypes = [
		"Open Deal",
		"Client Proforma Invoice",
		"Vendor Proforma Invoice",
		"Vendor PO Acknowledgement",
		"Material Request",
		"Supplier Quotation",
		"Purchase Order",
		"Purchase Invoice",
		"Quotation",
		"Sales Order",
		"Delivery Note",
		"Sales Invoice",
		"Payment Entry",
	]
	counts: dict[str, int] = {}
	for dt in doctypes:
		if not frappe.has_permission(dt, "read"):
			counts[dt] = 0
			continue
		rows = frappe.get_list(dt, fields=[{"COUNT": "name", "as": "total"}], limit_page_length=1)
		counts[dt] = int(rows[0].get("total") or 0) if rows else 0
	return {"app": "soleos_new", "counts": counts}


@frappe.whitelist(methods=["POST"])
def select_deal_vendor(
	deal_name: str,
	supplier: str,
	quotation: str | None = None,
	quoted_amount: float | None = None,
	notes: str | None = None,
) -> dict:
	"""Select preferred vendor on an Open Deal."""
	return select_vendor_for_deal(
		deal_name=deal_name,
		supplier=supplier,
		quotation=quotation,
		quoted_amount=quoted_amount,
		notes=notes,
	)


@frappe.whitelist(methods=["POST"])
def create_client_pi(deal_name: str) -> dict:
	"""Generate Client Proforma Invoice from Open Deal."""
	return create_client_pi_doc(deal_name)


@frappe.whitelist(methods=["POST"])
def create_selling_quotation(deal_name: str, fallback_item_code: str | None = None) -> dict:
	"""Generate ERPNext Quotation from Open Deal."""
	return create_selling_quotation_doc(deal_name, fallback_item_code=fallback_item_code)


@frappe.whitelist(methods=["POST"])
def create_selling_order(
	deal_name: str,
	fallback_item_code: str | None = None,
	customer_po_number: str | None = None,
	customer_po_date: str | None = None,
	customer_po_attachment: str | None = None,
) -> dict:
	"""Generate ERPNext Sales Order and record Customer PO details."""
	return create_selling_order_doc(
		deal_name=deal_name,
		fallback_item_code=fallback_item_code,
		customer_po_number=customer_po_number,
		customer_po_date=customer_po_date,
		customer_po_attachment=customer_po_attachment,
	)


@frappe.whitelist(methods=["POST"])
def create_vendor_po(deal_name: str, fallback_item_code: str | None = None) -> dict:
	"""Generate ERPNext Purchase Order for selected vendor."""
	return create_vendor_po_doc(deal_name, fallback_item_code=fallback_item_code)


@frappe.whitelist(methods=["POST"])
def create_deal_invoice(deal_name: str, side: str) -> dict:
	"""Generate Sales Invoice or Purchase Invoice from submitted Sales Order / Purchase Order."""
	return create_invoice_for_deal(deal_name, side=side)


@frappe.whitelist(methods=["POST"])
def verify_vendor_document(
	doctype: str,
	docname: str,
	verification_status: str = "Verified",
	notes: str | None = None,
) -> dict:
	"""Mark Vendor Proforma Invoice or Vendor PO Acknowledgement as Verified/Rejected."""
	if doctype not in ("Vendor Proforma Invoice", "Vendor PO Acknowledgement"):
		frappe.throw("Invalid vendor verification DocType.")
	frappe.has_permission(doctype, "write", docname, throw=True)
	doc = frappe.get_doc(doctype, docname)
	doc.verification_status = verification_status
	if doctype == "Vendor Proforma Invoice" and notes:
		doc.verification_notes = notes
	elif doctype == "Vendor PO Acknowledgement" and notes:
		doc.remarks = notes
	doc.save()
	return {"doctype": doctype, "name": doc.name, "verification_status": doc.verification_status}


@frappe.whitelist(methods=["POST"])
def publish_vendor_utr(
	deal_name: str,
	utr_number: str,
	amount: float,
	payment_entry: str | None = None,
	payment_proof: str | None = None,
	remarks: str | None = None,
) -> dict:
	"""Record verified vendor UTR payment on Open Deal and notify client."""
	return publish_vendor_utr_on_deal(
		deal_name=deal_name,
		utr_number=utr_number,
		amount=amount,
		payment_entry=payment_entry,
		payment_proof=payment_proof,
		remarks=remarks,
	)


@frappe.whitelist()
def get_customer_deals(customer: str | None = None) -> dict:
	"""Return Open Deals scoped strictly to the logged-in Customer (or selected customer for reviewers)."""
	return get_customer_portal_overview(requested_customer=customer)


@frappe.whitelist()
def get_customer_deal_detail(deal_name: str) -> dict:
	"""Return full deal progress, vendor proposals, linked documents, UTR ledger, and timeline for Customer Portal."""
	return get_customer_deal_detail_data(deal_name)


@frappe.whitelist(methods=["POST"])
def customer_select_vendor(deal_name: str, supplier: str, quotation: str | None = None) -> dict:
	"""Allow Customer Portal user to select preferred vendor prior to Purchase Order creation."""
	return customer_select_deal_vendor(deal_name=deal_name, supplier=supplier, quotation=quotation)
