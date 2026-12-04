from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt

from soleos_new.services.open_deal_service import select_vendor_for_deal


def is_internal_portal_reviewer(user: str | None = None) -> bool:
	"""Return True for Administrator or internal Sales/System managers previewing the customer portal."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	return bool(roles & {"System Manager", "Sales Manager", "Accounts Manager", "Purchase Manager"})


def get_customers_for_user(user: str | None = None) -> list[str]:
	"""Resolve Customer records linked to this user via Customer.portal_users or Contact."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return []

	portal_customers = frappe.get_all(
		"Portal User",
		filters={"parenttype": "Customer", "user": user},
		pluck="parent",
	)
	contacts = frappe.get_all(
		"Contact",
		or_filters=[["user", "=", user], ["email_id", "=", user]],
		pluck="name",
	)
	contact_customers: list[str] = []
	if contacts:
		contact_customers = frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": "Contact", "parent": ["in", contacts], "link_doctype": "Customer"},
			pluck="link_name",
		)

	return list(dict.fromkeys(portal_customers + contact_customers))


def get_website_user_home_page(user: str | None = None) -> str | None:
	"""Route logged-in Customer portal users straight to /customer-deals."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return None
	roles = set(frappe.get_roles(user))
	if "Desk User" not in roles and ("Customer" in roles or get_customers_for_user(user)):
		return "/customer-deals"
	return None


def _require_allowed_customers(requested_customer: str | None = None) -> tuple[list[str], bool]:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Please log in to view your deals."), frappe.PermissionError)

	reviewer = is_internal_portal_reviewer(user)
	linked = get_customers_for_user(user)

	if requested_customer:
		if not reviewer and requested_customer not in linked:
			frappe.throw(_("You are not permitted to view deals for {0}.").format(requested_customer), frappe.PermissionError)
		return [requested_customer], reviewer

	if linked:
		return linked, reviewer
	if reviewer:
		return [], True
	return [], False


def _doc_status(doctype: str, name: str | None, field: str = "status") -> dict | None:
	if not name or not frappe.db.exists(doctype, name):
		return None
	val = frappe.db.get_value(doctype, name, field)
	return {"doctype": doctype, "name": name, "status": val or "Linked"}


def _build_process_stages(deal) -> list[dict]:
	"""Build 8 chronological stages showing Done, In Process, and Pending status for the client."""
	has_proposals = bool(deal.vendor_proposals)
	has_vendor = bool(deal.selected_supplier)
	has_cpi = bool(deal.client_proforma_invoice or deal.quotation)
	has_so = bool(deal.sales_order or deal.customer_po_number)
	has_po = bool(deal.purchase_order)
	vpi_ok = bool(deal.vendor_pi_verified)
	poa_ok = bool(deal.poa_verified)
	has_inv = bool(deal.sales_invoice or deal.purchase_invoice)
	has_payments = bool(deal.payment_ledger)
	fully_settled = (
		flt(deal.selling_amount) > 0
		and flt(deal.client_outstanding) <= 0
		and flt(deal.vendor_outstanding) <= 0
		and has_inv
	)

	def state_of(done_cond: bool, active_cond: bool) -> str:
		if done_cond:
			return "done"
		if active_cond:
			return "in_process"
		return "pending"

	return [
		{
			"step": 1,
			"title": "Client Requirement Registered",
			"state": "done",
			"detail": f"{deal.project_capacity_mw or '-'} MW · {deal.project_location or 'Project registered'}",
		},
		{
			"step": 2,
			"title": "Vendor Proposals & Comparison",
			"state": state_of(has_vendor or has_proposals, not has_proposals),
			"detail": f"{len(deal.vendor_proposals or [])} vendor proposal(s) received",
		},
		{
			"step": 3,
			"title": "Client Vendor Selection",
			"state": state_of(has_vendor, has_proposals and not has_vendor),
			"detail": deal.selected_supplier_name or deal.selected_supplier or "Awaiting vendor selection",
		},
		{
			"step": 4,
			"title": "Commercials & Client Proforma Invoice",
			"state": state_of(has_cpi and has_so, has_cpi or (has_vendor and not has_cpi)),
			"detail": deal.client_proforma_invoice or "Preparing Client PI",
		},
		{
			"step": 5,
			"title": "Customer PO & Sales Order",
			"state": state_of(bool(deal.sales_order), has_cpi and not deal.sales_order),
			"detail": f"PO: {deal.customer_po_number or '-'} · SO: {deal.sales_order or 'Pending'}",
		},
		{
			"step": 6,
			"title": "Vendor PO, Vendor PI & POA Verification",
			"state": state_of(has_po and vpi_ok and poa_ok, has_po or has_so),
			"detail": f"PO: {deal.purchase_order or 'Pending'} · VPI: {'Verified' if vpi_ok else 'Pending'} · POA: {'Verified' if poa_ok else 'Pending'}",
		},
		{
			"step": 7,
			"title": "Final Tax Invoices (Sales & Purchase)",
			"state": state_of(bool(deal.sales_invoice and deal.purchase_invoice), has_inv or (has_po and vpi_ok and poa_ok)),
			"detail": f"SI: {deal.sales_invoice or 'Pending'} · PI: {deal.purchase_invoice or 'Pending'}",
		},
		{
			"step": 8,
			"title": "Payment Settlement & Vendor UTRs",
			"state": state_of(fully_settled, has_payments or has_inv),
			"detail": (
				"All client & vendor payments settled"
				if fully_settled
				else f"Client Outst: {flt(deal.client_outstanding):,.0f} · Vendor Outst: {flt(deal.vendor_outstanding):,.0f}"
			),
		},
	]


def get_customer_portal_overview(requested_customer: str | None = None) -> dict:
	"""Return customer-scoped Open Deals and KPI totals."""
	customers, reviewer = _require_allowed_customers(requested_customer)
	filters: dict = {}
	if customers:
		filters["customer"] = ["in", customers]
	elif not reviewer:
		return {
			"customer": None,
			"is_reviewer": False,
			"customer_options": [],
			"kpis": {
				"total_deals": 0,
				"in_process_deals": 0,
				"completed_deals": 0,
				"total_selling": 0.0,
				"total_client_received": 0.0,
				"client_outstanding": 0.0,
				"total_vendor_paid": 0.0,
				"vendor_outstanding": 0.0,
			},
			"deals": [],
		}

	deals = frappe.get_all(
		"Open Deal",
		filters=filters,
		fields=[
			"name",
			"deal_title",
			"status",
			"customer",
			"customer_name",
			"currency",
			"project_capacity_mw",
			"project_location",
			"selected_supplier",
			"selected_supplier_name",
			"vendor_material_cost",
			"company_margin_amount",
			"selling_amount",
			"total_client_received",
			"client_outstanding",
			"total_vendor_paid",
			"vendor_outstanding",
			"vendor_pi_verified",
			"poa_verified",
			"sales_order",
			"sales_invoice",
			"purchase_order",
			"purchase_invoice",
			"modified",
		],
		order_by="modified desc",
		limit_page_length=100,
	)

	customer_options = (
		frappe.db.sql("SELECT DISTINCT customer FROM `tabOpen Deal` WHERE customer IS NOT NULL ORDER BY customer ASC", pluck=True)
		if reviewer
		else customers
	)

	completed = sum(1 for d in deals if d.status == "Completed")
	in_process = sum(1 for d in deals if d.status not in ("Completed", "Cancelled"))

	return {
		"customer": customers[0] if len(customers) == 1 else None,
		"is_reviewer": reviewer,
		"customer_options": customer_options,
		"kpis": {
			"total_deals": len(deals),
			"in_process_deals": in_process,
			"completed_deals": completed,
			"total_selling": sum(flt(d.selling_amount) for d in deals),
			"total_client_received": sum(flt(d.total_client_received) for d in deals),
			"client_outstanding": sum(flt(d.client_outstanding) for d in deals),
			"total_vendor_paid": sum(flt(d.total_vendor_paid) for d in deals),
			"vendor_outstanding": sum(flt(d.vendor_outstanding) for d in deals),
		},
		"deals": deals,
	}


def get_customer_deal_detail_data(deal_name: str) -> dict:
	"""Return complete deal progress, proposals, documents, UTR ledger, and timeline for one Open Deal."""
	if not frappe.db.exists("Open Deal", deal_name):
		frappe.throw(_("Open Deal {0} not found.").format(deal_name), frappe.DoesNotExistError)

	deal = frappe.get_doc("Open Deal", deal_name)
	customers, reviewer = _require_allowed_customers()
	if not reviewer and deal.customer not in customers:
		frappe.throw(_("You are not permitted to view Open Deal {0}.").format(deal_name), frappe.PermissionError)

	stages = _build_process_stages(deal)
	done_steps = [s for s in stages if s["state"] == "done"]
	in_process_steps = [s for s in stages if s["state"] == "in_process"]
	pending_steps = [s for s in stages if s["state"] == "pending"]

	documents = {
		"client_proforma_invoice": _doc_status("Client Proforma Invoice", deal.client_proforma_invoice),
		"quotation": _doc_status("Quotation", deal.quotation),
		"sales_order": _doc_status("Sales Order", deal.sales_order),
		"sales_invoice": _doc_status("Sales Invoice", deal.sales_invoice),
		"purchase_order": _doc_status("Purchase Order", deal.purchase_order),
		"vendor_proforma_invoice": _doc_status("Vendor Proforma Invoice", deal.vendor_proforma_invoice, "verification_status"),
		"vendor_po_acknowledgement": _doc_status("Vendor PO Acknowledgement", deal.vendor_po_acknowledgement, "verification_status"),
		"purchase_invoice": _doc_status("Purchase Invoice", deal.purchase_invoice),
	}

	timeline = sorted(
		[
			{
				"timestamp": str(row.timestamp or "")[:19],
				"stage": row.stage or "",
				"summary": row.summary or "",
				"reference_doctype": row.reference_doctype or "",
				"reference_name": row.reference_name or "",
			}
			for row in (deal.activity_timeline or [])
		],
		key=lambda r: r["timestamp"],
		reverse=True,
	)

	return {
		"deal": {
			"name": deal.name,
			"deal_title": deal.deal_title,
			"status": deal.status,
			"company": deal.company,
			"currency": deal.currency or "INR",
			"customer": deal.customer,
			"customer_name": deal.customer_name,
			"contact_email": deal.contact_email,
			"project_capacity_mw": deal.project_capacity_mw,
			"project_location": deal.project_location,
			"requirement_summary": deal.requirement_summary,
			"selected_supplier": deal.selected_supplier,
			"selected_supplier_name": deal.selected_supplier_name,
			"client_selection_date": str(deal.client_selection_date or "")[:19],
			"customer_po_number": deal.customer_po_number,
			"customer_po_date": str(deal.customer_po_date or ""),
			"customer_po_attachment": deal.customer_po_attachment,
			"vendor_material_cost": flt(deal.vendor_material_cost),
			"company_margin_amount": flt(deal.company_margin_amount),
			"dsc_charges": flt(deal.dsc_charges),
			"other_charges": flt(deal.other_charges),
			"selling_amount": flt(deal.selling_amount),
			"gross_margin": flt(deal.gross_margin),
			"gross_margin_percent": flt(deal.gross_margin_percent),
			"total_client_received": flt(deal.total_client_received),
			"client_outstanding": flt(deal.client_outstanding),
			"total_vendor_paid": flt(deal.total_vendor_paid),
			"vendor_outstanding": flt(deal.vendor_outstanding),
			"vendor_pi_verified": bool(deal.vendor_pi_verified),
			"poa_verified": bool(deal.poa_verified),
		},
		"process_stages": stages,
		"progress_summary": {
			"done_count": len(done_steps),
			"in_process_count": len(in_process_steps),
			"pending_count": len(pending_steps),
			"percent": round((len(done_steps) / len(stages)) * 100),
		},
		"can_select_vendor": bool(not deal.purchase_order and deal.vendor_proposals),
		"vendor_proposals": [
			{
				"supplier": p.supplier,
				"supplier_name": p.supplier_name or p.supplier,
				"supplier_quotation": p.supplier_quotation,
				"quoted_amount": flt(p.quoted_amount),
				"lead_time_days": p.lead_time_days,
				"technical_score": p.technical_score,
				"warranty_terms": p.warranty_terms,
				"payment_terms": p.payment_terms,
				"proposal_attachment": p.proposal_attachment,
				"is_selected": bool(p.is_selected),
				"remarks": p.remarks,
			}
			for p in (deal.vendor_proposals or [])
		],
		"items": [
			{
				"item_code": it.item_code,
				"item_name": it.item_name,
				"description": it.description,
				"qty": flt(it.qty),
				"uom": it.uom,
				"vendor_rate": flt(it.vendor_rate),
				"vendor_amount": flt(it.vendor_amount),
				"selling_rate": flt(it.selling_rate),
				"selling_amount": flt(it.selling_amount),
			}
			for it in (deal.items or [])
		],
		"documents": documents,
		"payment_ledger": [
			{
				"transaction_side": l.transaction_side,
				"party_type": l.party_type,
				"party": l.party,
				"payment_entry": l.payment_entry,
				"amount": flt(l.amount),
				"status": l.status,
				"utr_number": l.utr_number,
				"payment_timestamp": str(l.payment_timestamp or "")[:19],
				"payment_proof": l.payment_proof,
				"client_notified": bool(l.client_notified),
				"remarks": l.remarks,
			}
			for l in (deal.payment_ledger or [])
		],
		"activity_timeline": timeline,
	}


def customer_select_deal_vendor(deal_name: str, supplier: str, quotation: str | None = None) -> dict:
	"""Allow an authorized Customer to confirm their preferred vendor before PO issuance."""
	if not frappe.db.exists("Open Deal", deal_name):
		frappe.throw(_("Open Deal {0} not found.").format(deal_name), frappe.DoesNotExistError)

	deal = frappe.get_doc("Open Deal", deal_name)
	customers, reviewer = _require_allowed_customers()
	if not reviewer and deal.customer not in customers:
		frappe.throw(_("You are not permitted to update Open Deal {0}.").format(deal_name), frappe.PermissionError)
	if deal.purchase_order:
		frappe.throw(_("Vendor cannot be changed after Purchase Order {0} is issued.").format(deal.purchase_order))

	prev_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		return select_vendor_for_deal(
			deal_name=deal_name,
			supplier=supplier,
			quotation=quotation,
			notes=f"Selected by Client ({prev_user}) via Customer Portal",
		)
	finally:
		frappe.set_user(prev_user)
