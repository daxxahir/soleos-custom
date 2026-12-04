from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, now_datetime, nowdate

DEAL_LINK_FIELDS = {
	"Quotation": "quotation",
	"Client Proforma Invoice": "client_proforma_invoice",
	"Sales Order": "sales_order",
	"Sales Invoice": "sales_invoice",
	"Purchase Order": "purchase_order",
	"Vendor Proforma Invoice": "vendor_proforma_invoice",
	"Vendor PO Acknowledgement": "vendor_po_acknowledgement",
	"Purchase Invoice": "purchase_invoice",
}


def sync_child_doc_to_open_deal(deal_name: str, doctype: str, docname: str, event_label: str | None = None):
	"""Link a Buying/Selling/Proforma/POA document back to parent Open Deal and record activity."""
	if not deal_name or not frappe.db.exists("Open Deal", deal_name):
		return

	deal = frappe.get_doc("Open Deal", deal_name)
	changed = False

	field = DEAL_LINK_FIELDS.get(doctype)
	if field and deal.get(field) != docname:
		deal.set(field, docname)
		changed = True

	if doctype == "Vendor Proforma Invoice":
		vpi_status = frappe.db.get_value("Vendor Proforma Invoice", docname, "verification_status")
		verified = 1 if vpi_status == "Verified" else 0
		if deal.vendor_pi_verified != verified:
			deal.vendor_pi_verified = verified
			changed = True

	if doctype == "Vendor PO Acknowledgement":
		poa_status = frappe.db.get_value("Vendor PO Acknowledgement", docname, "verification_status")
		verified = 1 if poa_status == "Verified" else 0
		if deal.poa_verified != verified:
			deal.poa_verified = verified
			changed = True

	if doctype == "Sales Order":
		po_no, po_date, po_att = frappe.db.get_value(
			"Sales Order", docname, ["po_no", "po_date", "custom_customer_po_attachment"]
		) or (None, None, None)
		if po_no and not deal.customer_po_number:
			deal.customer_po_number = po_no
			changed = True
		if po_date and not deal.customer_po_date:
			deal.customer_po_date = po_date
			changed = True
		if po_att and not deal.customer_po_attachment:
			deal.customer_po_attachment = po_att
			changed = True

	summary = event_label or f"Linked {doctype}: {docname}"
	already_logged = any(
		row.reference_doctype == doctype and row.reference_name == docname and row.summary == summary
		for row in (deal.activity_timeline or [])
	)
	if not already_logged:
		deal.add_activity(summary=summary, reference_doctype=doctype, reference_name=docname)
		changed = True

	if changed:
		deal.save(ignore_permissions=True)


def sync_supplier_quotation_to_deal(doc):
	"""Upsert a Supplier Quotation row inside parent Open Deal's vendor_proposals table."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if not deal_name or not frappe.db.exists("Open Deal", deal_name):
		return

	deal = frappe.get_doc("Open Deal", deal_name)
	existing = next(
		(
			row
			for row in (deal.vendor_proposals or [])
			if row.supplier_quotation == doc.name or (not row.supplier_quotation and row.supplier == doc.supplier)
		),
		None,
	)
	amount = flt(getattr(doc, "grand_total", 0) or getattr(doc, "base_grand_total", 0))
	if existing:
		existing.supplier_quotation = doc.name
		existing.supplier = doc.supplier
		if amount:
			existing.quoted_amount = amount
	else:
		deal.append(
			"vendor_proposals",
			{
				"supplier": doc.supplier,
				"supplier_quotation": doc.name,
				"quoted_amount": amount,
			},
		)
		deal.add_activity(
			summary=f"Vendor proposal received from {doc.supplier_name or doc.supplier} ({doc.name})",
			reference_doctype="Supplier Quotation",
			reference_name=doc.name,
		)
	deal.save(ignore_permissions=True)


def _send_vendor_utr_notification(deal, ledger_row):
	"""Send in-app Notification Log + queued email to Client when verified vendor UTR is available."""
	utr = ledger_row.utr_number or ""
	if not utr or ledger_row.client_notified:
		return

	subject = f"[{deal.name}] Vendor Payment Completed — UTR {utr}"
	message = (
		f"Vendor payment of {deal.currency or 'INR'} {flt(ledger_row.amount):,.2f} "
		f"to {ledger_row.party} for Open Deal {deal.name} ({deal.deal_title}) has been completed. "
		f"UTR Reference: {utr} ({ledger_row.payment_timestamp or now_datetime()})."
	)

	recipients: list[str] = []
	if deal.contact_email:
		recipients.append(deal.contact_email)

	notify_users: list[str] = [u for u in {deal.owner, frappe.session.user} if u and u != "Guest"]
	if deal.contact_person:
		contact_user = frappe.db.get_value("Contact", deal.contact_person, "user")
		if contact_user:
			notify_users.append(contact_user)

	for user in dict.fromkeys(notify_users):
		try:
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"for_user": user,
					"type": "Alert",
					"document_type": "Open Deal",
					"document_name": deal.name,
					"subject": subject,
					"email_content": message,
				}
			).insert(ignore_permissions=True)
		except Exception:
			pass

	if recipients:
		try:
			frappe.sendmail(
				recipients=recipients,
				subject=subject,
				message=message,
				reference_doctype="Open Deal",
				reference_name=deal.name,
				delayed=True,
			)
		except Exception:
			# Do not block payment settlement if outgoing SMTP is unconfigured locally
			pass

	ledger_row.client_notified = 1
	deal.add_activity(
		summary=f"Vendor UTR {utr} published & client notification logged",
		reference_doctype="Payment Entry",
		reference_name=ledger_row.payment_entry,
	)


def sync_payment_entry_to_deal(doc, cancelled: bool = False):
	"""Synchronize Client/Vendor Payment Entry and UTR details with parent Open Deal."""
	deal_name = getattr(doc, "custom_open_deal", None)
	if not deal_name or not frappe.db.exists("Open Deal", deal_name):
		return

	deal = frappe.get_doc("Open Deal", deal_name)

	if cancelled:
		kept = [row for row in (deal.payment_ledger or []) if row.payment_entry != doc.name]
		if len(kept) != len(deal.payment_ledger or []):
			deal.set("payment_ledger", kept)
			deal.add_activity(
				summary=f"Cancelled Payment Entry {doc.name} removed from ledger",
				reference_doctype="Payment Entry",
				reference_name=doc.name,
			)
			deal.save(ignore_permissions=True)
		return

	if doc.party_type == "Customer" or doc.payment_type == "Receive":
		side = "Client Payment"
		party_type = "Customer"
		status = "Received"
	else:
		side = "Vendor Payment"
		party_type = "Supplier"
		status = "Paid"

	utr = getattr(doc, "custom_utr_number", None) or getattr(doc, "reference_no", None) or ""
	ts = getattr(doc, "custom_payment_timestamp", None) or now_datetime()
	proof = getattr(doc, "custom_payment_proof", None)
	amount = flt(getattr(doc, "paid_amount", 0) or getattr(doc, "received_amount", 0))

	row = next((r for r in (deal.payment_ledger or []) if r.payment_entry == doc.name), None)
	if not row:
		row = deal.append("payment_ledger", {})

	row.transaction_side = side
	row.party_type = party_type
	row.party = doc.party
	row.payment_entry = doc.name
	row.amount = amount
	row.status = status
	row.utr_number = utr
	row.payment_timestamp = ts
	if proof:
		row.payment_proof = proof

	deal.add_activity(
		summary=f"{side}: {deal.currency or 'INR'} {amount:,.2f} ({status}){f' · UTR {utr}' if utr else ''}",
		reference_doctype="Payment Entry",
		reference_name=doc.name,
	)

	if side == "Vendor Payment" and utr and getattr(doc, "custom_notify_client_on_utr", 1):
		_send_vendor_utr_notification(deal, row)

	deal.save(ignore_permissions=True)


def select_vendor_for_deal(
	deal_name: str,
	supplier: str,
	quotation: str | None = None,
	quoted_amount: float | None = None,
	notes: str | None = None,
) -> dict:
	"""Mark client-chosen vendor on Open Deal and update purchase value & commercial totals."""
	frappe.has_permission("Open Deal", "write", deal_name, throw=True)
	deal = frappe.get_doc("Open Deal", deal_name)

	matched = None
	for row in deal.vendor_proposals or []:
		is_match = (quotation and row.supplier_quotation == quotation) or (not quotation and row.supplier == supplier)
		if is_match and not matched:
			row.is_selected = 1
			matched = row
			if quoted_amount is not None:
				row.quoted_amount = flt(quoted_amount)
		else:
			row.is_selected = 0

	if not matched:
		matched = deal.append(
			"vendor_proposals",
			{
				"supplier": supplier,
				"supplier_quotation": quotation,
				"quoted_amount": flt(quoted_amount or deal.vendor_material_cost),
				"is_selected": 1,
			},
		)

	deal.selected_supplier = supplier
	if quotation:
		deal.selected_supplier_quotation = quotation
	if flt(matched.quoted_amount):
		deal.vendor_material_cost = flt(matched.quoted_amount)
	deal.client_selection_date = now_datetime()
	if notes:
		deal.client_selection_notes = notes

	deal.add_activity(
		summary=f"Client selected vendor {supplier} (Cost: {flt(deal.vendor_material_cost):,.2f})",
		stage="Vendor Selected",
		reference_doctype="Supplier",
		reference_name=supplier,
	)
	deal.save()
	return {
		"name": deal.name,
		"selected_supplier": deal.selected_supplier,
		"vendor_material_cost": deal.vendor_material_cost,
		"selling_amount": deal.selling_amount,
		"gross_margin": deal.gross_margin,
		"status": deal.status,
	}


def _build_line_items_payload(deal, side: str, fallback_item_code: str | None = None) -> list[dict]:
	"""Build ERPNext item rows for Buying or Selling documents from Open Deal items or lump-sum commercial figures."""
	rows = []
	for item in deal.items or []:
		rate = flt(item.selling_rate) if side == "selling" else flt(item.vendor_rate)
		rows.append(
			{
				"item_code": item.item_code or fallback_item_code,
				"item_name": item.item_name,
				"description": item.description or item.item_name,
				"qty": flt(item.qty) or 1.0,
				"uom": item.uom,
				"price_list_rate": rate,
				"rate": rate,
			}
		)

	if rows and all(r.get("item_code") for r in rows):
		return rows

	if not fallback_item_code:
		frappe.throw(
			_("Please provide an Item (in Deal Items or in the action prompt) to generate the ERPNext {0}.").format(
				"Sales Document" if side == "selling" else "Purchase Document"
			)
		)

	amount = flt(deal.selling_amount) if side == "selling" else flt(deal.vendor_material_cost)
	return [
		{
			"item_code": fallback_item_code,
			"description": deal.requirement_summary or deal.deal_title,
			"qty": 1.0,
			"price_list_rate": amount,
			"rate": amount,
		}
	]


def create_client_pi_doc(deal_name: str) -> dict:
	"""Create a Client Proforma Invoice commercial document linked to Open Deal."""
	frappe.has_permission("Client Proforma Invoice", "create", throw=True)
	deal = frappe.get_doc("Open Deal", deal_name)
	if not deal.customer:
		frappe.throw(_("Please select a Client / Customer on Open Deal before creating Client PI."))

	pi = frappe.get_doc(
		{
			"doctype": "Client Proforma Invoice",
			"open_deal": deal.name,
			"company": deal.company,
			"customer": deal.customer,
			"posting_date": nowdate(),
			"currency": deal.currency or "INR",
			"selected_supplier": deal.selected_supplier,
			"vendor_material_cost": flt(deal.vendor_material_cost),
			"company_margin_amount": flt(deal.company_margin_amount),
			"dsc_charges": flt(deal.dsc_charges),
			"other_charges": flt(deal.other_charges),
			"items": [
				{
					"item_code": row.item_code,
					"item_name": row.item_name,
					"description": row.description,
					"qty": row.qty,
					"uom": row.uom,
					"vendor_rate": row.vendor_rate,
					"selling_rate": row.selling_rate,
				}
				for row in (deal.items or [])
			],
		}
	)
	pi.insert()
	return {"doctype": "Client Proforma Invoice", "name": pi.name, "grand_total": pi.grand_total}


def _resolve_price_list(side: str, currency: str) -> str:
	"""Return an enabled Selling/Buying Price List, creating Standard Selling/Buying if missing."""
	if side == "selling":
		pl = frappe.db.get_single_value("Selling Settings", "selling_price_list") or frappe.db.get_value(
			"Price List", {"enabled": 1, "selling": 1}, "name"
		)
		default_name = "Standard Selling"
	else:
		pl = frappe.db.get_single_value("Buying Settings", "buying_price_list") or frappe.db.get_value(
			"Price List", {"enabled": 1, "buying": 1}, "name"
		)
		default_name = "Standard Buying"

	if pl:
		return pl

	if not frappe.db.exists("Price List", default_name):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": default_name,
				"enabled": 1,
				"selling": 1 if side == "selling" else 0,
				"buying": 1 if side == "buying" else 0,
				"currency": currency or "INR",
			}
		).insert(ignore_permissions=True)
	return default_name


def create_selling_quotation_doc(deal_name: str, fallback_item_code: str | None = None) -> dict:
	"""Create a standard ERPNext Quotation linked to Open Deal."""
	frappe.has_permission("Quotation", "create", throw=True)
	deal = frappe.get_doc("Open Deal", deal_name)
	if not deal.customer:
		frappe.throw(_("Please select a Customer on Open Deal first."))

	currency = deal.currency or "INR"
	price_list = _resolve_price_list("selling", currency)
	items = _build_line_items_payload(deal, side="selling", fallback_item_code=fallback_item_code)
	qtn = frappe.get_doc(
		{
			"doctype": "Quotation",
			"quotation_to": "Customer",
			"party_name": deal.customer,
			"company": deal.company,
			"transaction_date": nowdate(),
			"currency": currency,
			"conversion_rate": 1,
			"selling_price_list": price_list,
			"price_list_currency": frappe.db.get_value("Price List", price_list, "currency") or currency,
			"plc_conversion_rate": 1,
			"ignore_pricing_rule": 1,
			"custom_open_deal": deal.name,
			"items": items,
		}
	)
	qtn.insert()
	return {"doctype": "Quotation", "name": qtn.name, "grand_total": qtn.grand_total}


def create_selling_order_doc(
	deal_name: str,
	fallback_item_code: str | None = None,
	customer_po_number: str | None = None,
	customer_po_date: str | None = None,
	customer_po_attachment: str | None = None,
) -> dict:
	"""Record Customer PO details and create a standard ERPNext Sales Order linked to Open Deal."""
	frappe.has_permission("Sales Order", "create", throw=True)
	deal = frappe.get_doc("Open Deal", deal_name)
	if not deal.customer:
		frappe.throw(_("Please select a Customer on Open Deal first."))

	if customer_po_number:
		deal.customer_po_number = customer_po_number
	if customer_po_date:
		deal.customer_po_date = customer_po_date
	if customer_po_attachment:
		deal.customer_po_attachment = customer_po_attachment
	if customer_po_number or customer_po_date or customer_po_attachment:
		deal.save()

	currency = deal.currency or "INR"
	price_list = _resolve_price_list("selling", currency)
	items = _build_line_items_payload(deal, side="selling", fallback_item_code=fallback_item_code)
	for row in items:
		row["delivery_date"] = nowdate()

	so = frappe.get_doc(
		{
			"doctype": "Sales Order",
			"customer": deal.customer,
			"company": deal.company,
			"transaction_date": nowdate(),
			"delivery_date": nowdate(),
			"currency": currency,
			"conversion_rate": 1,
			"selling_price_list": price_list,
			"price_list_currency": frappe.db.get_value("Price List", price_list, "currency") or currency,
			"plc_conversion_rate": 1,
			"ignore_pricing_rule": 1,
			"po_no": deal.customer_po_number,
			"po_date": deal.customer_po_date,
			"custom_customer_po_attachment": deal.customer_po_attachment,
			"custom_open_deal": deal.name,
			"items": items,
		}
	)
	so.insert()
	return {"doctype": "Sales Order", "name": so.name, "grand_total": so.grand_total}


def create_vendor_po_doc(deal_name: str, fallback_item_code: str | None = None) -> dict:
	"""Create a standard ERPNext Purchase Order for the client-selected vendor."""
	frappe.has_permission("Purchase Order", "create", throw=True)
	deal = frappe.get_doc("Open Deal", deal_name)
	if not deal.selected_supplier:
		frappe.throw(_("Client must select a Vendor before issuing the Purchase Order."))

	currency = deal.currency or "INR"
	price_list = _resolve_price_list("buying", currency)
	items = _build_line_items_payload(deal, side="buying", fallback_item_code=fallback_item_code)
	for row in items:
		row["schedule_date"] = nowdate()

	po = frappe.get_doc(
		{
			"doctype": "Purchase Order",
			"supplier": deal.selected_supplier,
			"company": deal.company,
			"transaction_date": nowdate(),
			"schedule_date": nowdate(),
			"currency": currency,
			"conversion_rate": 1,
			"buying_price_list": price_list,
			"price_list_currency": frappe.db.get_value("Price List", price_list, "currency") or currency,
			"plc_conversion_rate": 1,
			"ignore_pricing_rule": 1,
			"custom_open_deal": deal.name,
			"items": items,
		}
	)
	po.insert()
	return {"doctype": "Purchase Order", "name": po.name, "grand_total": po.grand_total}


def create_invoice_for_deal(deal_name: str, side: str) -> dict:
	"""Create a standard Sales Invoice or Purchase Invoice from the linked SO/PO using ERPNext mappers."""
	deal = frappe.get_doc("Open Deal", deal_name)
	if side == "selling":
		frappe.has_permission("Sales Invoice", "create", throw=True)
		if not deal.sales_order:
			frappe.throw(_("Please create and submit the Sales Order first."))
		if frappe.db.get_value("Sales Order", deal.sales_order, "docstatus") != 1:
			frappe.throw(_("Sales Order {0} must be submitted before generating Sales Invoice.").format(deal.sales_order))
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

		si = make_sales_invoice(deal.sales_order)
		si.custom_open_deal = deal.name
		si.insert()
		return {"doctype": "Sales Invoice", "name": si.name, "grand_total": si.grand_total}

	if side == "buying":
		frappe.has_permission("Purchase Invoice", "create", throw=True)
		if not deal.purchase_order:
			frappe.throw(_("Please create and submit the Purchase Order first."))
		if frappe.db.get_value("Purchase Order", deal.purchase_order, "docstatus") != 1:
			frappe.throw(_("Purchase Order {0} must be submitted before creating Purchase Invoice.").format(deal.purchase_order))
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice

		pi = make_purchase_invoice(deal.purchase_order)
		pi.custom_open_deal = deal.name
		pi.insert()
		return {"doctype": "Purchase Invoice", "name": pi.name, "grand_total": pi.grand_total}

	frappe.throw(_("Invalid invoice side: {0}").format(side))


def publish_vendor_utr_on_deal(
	deal_name: str,
	utr_number: str,
	amount: float,
	payment_entry: str | None = None,
	payment_proof: str | None = None,
	remarks: str | None = None,
) -> dict:
	"""Record or verify a vendor payment UTR on Open Deal and notify the client."""
	frappe.has_permission("Open Deal", "write", deal_name, throw=True)
	deal = frappe.get_doc("Open Deal", deal_name)
	if not deal.selected_supplier:
		frappe.throw(_("No Selected Vendor set on Open Deal."))

	row = None
	if payment_entry:
		row = next((r for r in (deal.payment_ledger or []) if r.payment_entry == payment_entry), None)
	if not row:
		row = deal.append("payment_ledger", {})

	row.transaction_side = "Vendor Payment"
	row.party_type = "Supplier"
	row.party = deal.selected_supplier
	if payment_entry:
		row.payment_entry = payment_entry
	row.amount = flt(amount)
	row.status = "Paid"
	row.utr_number = utr_number
	row.payment_timestamp = now_datetime()
	if payment_proof:
		row.payment_proof = payment_proof
	if remarks:
		row.remarks = remarks

	_send_vendor_utr_notification(deal, row)
	deal.save()
	return {
		"name": deal.name,
		"total_vendor_paid": deal.total_vendor_paid,
		"vendor_outstanding": deal.vendor_outstanding,
		"client_notified": bool(row.client_notified),
	}
