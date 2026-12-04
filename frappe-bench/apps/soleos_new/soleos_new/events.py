import frappe

from soleos_new.services.open_deal_service import (
	sync_child_doc_to_open_deal,
	sync_payment_entry_to_deal,
	sync_supplier_quotation_to_deal,
)


def on_buying_update(doc, method=None):
	"""Sync saved Buying transactions (Supplier Quotation, PO, PI) to Open Deal after DB save."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if not deal_name:
		return
	if doc.doctype == "Supplier Quotation":
		sync_supplier_quotation_to_deal(doc)
	elif doc.doctype in ("Purchase Order", "Purchase Invoice"):
		sync_child_doc_to_open_deal(deal_name, doc.doctype, doc.name)


def on_buying_submit(doc, method=None):
	"""Sync submitted Supplier Quotation / PO / PI back to Open Deal."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if not deal_name:
		return
	if doc.doctype == "Supplier Quotation":
		sync_supplier_quotation_to_deal(doc)
	elif doc.doctype in ("Purchase Order", "Purchase Invoice"):
		sync_child_doc_to_open_deal(
			deal_name,
			doc.doctype,
			doc.name,
			event_label=f"{doc.doctype} submitted: {doc.name}",
		)


def on_buying_cancel(doc, method=None):
	"""Log Buying cancellation milestone on linked Open Deal."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if deal_name and frappe.db.exists("Open Deal", deal_name):
		deal = frappe.get_doc("Open Deal", deal_name)
		deal.add_activity(
			summary=f"{doc.doctype} cancelled: {doc.name}",
			reference_doctype=doc.doctype,
			reference_name=doc.name,
		)
		deal.save(ignore_permissions=True)


def on_selling_update(doc, method=None):
	"""Sync saved Selling transactions (Quotation, SO, SI) to Open Deal after DB save."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if deal_name and doc.doctype in ("Quotation", "Sales Order", "Sales Invoice"):
		sync_child_doc_to_open_deal(deal_name, doc.doctype, doc.name)


def on_selling_submit(doc, method=None):
	"""Sync submitted Quotation / Sales Order / Sales Invoice to Open Deal."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if deal_name and doc.doctype in ("Quotation", "Sales Order", "Sales Invoice"):
		sync_child_doc_to_open_deal(
			deal_name,
			doc.doctype,
			doc.name,
			event_label=f"{doc.doctype} submitted: {doc.name}",
		)


def on_selling_cancel(doc, method=None):
	"""Log Selling cancellation milestone on linked Open Deal."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if deal_name and frappe.db.exists("Open Deal", deal_name):
		deal = frappe.get_doc("Open Deal", deal_name)
		deal.add_activity(
			summary=f"{doc.doctype} cancelled: {doc.name}",
			reference_doctype=doc.doctype,
			reference_name=doc.name,
		)
		deal.save(ignore_permissions=True)


def on_payment_submit(doc, method=None):
	"""Record Client / Vendor Payment Entry and trigger Vendor UTR notification."""
	sync_payment_entry_to_deal(doc, cancelled=False)


def on_payment_cancel(doc, method=None):
	"""Revert cancelled Payment Entry from parent Open Deal ledger."""
	sync_payment_entry_to_deal(doc, cancelled=True)
