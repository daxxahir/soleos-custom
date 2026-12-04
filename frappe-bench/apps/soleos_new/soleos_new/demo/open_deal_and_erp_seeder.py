from __future__ import annotations

import frappe
from frappe.utils import add_days, flt

from soleos_new.services.open_deal_service import (
	create_client_pi_doc,
	create_invoice_for_deal,
	create_selling_order_doc,
	create_selling_quotation_doc,
	create_vendor_po_doc,
	select_vendor_for_deal,
)

from .constants import (
	BANK_ACCOUNT,
	COMPANY,
	CURRENCY,
	FG_WAREHOUSE,
	MONTHS_12,
	MW_DEALS_PLAN,
	PAYABLE_ACCOUNT,
	RECEIVABLE_ACCOUNT,
	SOLAR_CUSTOMERS,
	SOLAR_SUPPLIERS,
	STORES_WAREHOUSE,
	WIP_WAREHOUSE,
	clamp_day,
)


def _submit_with_date(doc, posting_date: str | None = None):
	doc.flags.ignore_permissions = True
	if posting_date:
		if hasattr(doc, "transaction_date"):
			doc.transaction_date = posting_date
		if hasattr(doc, "posting_date"):
			doc.posting_date = posting_date
		if hasattr(doc, "set_posting_time"):
			doc.set_posting_time = 1
		if hasattr(doc, "payment_schedule"):
			doc.payment_schedule = []
	doc.save(ignore_permissions=True)
	if doc.meta.is_submittable and doc.docstatus == 0:
		doc.submit()
	return doc


def _create_payment(
	deal_name: str,
	side: str,
	party: str,
	amount: float,
	posting_date: str,
	utr_no: str,
	invoice_doctype: str | None = None,
	invoice_name: str | None = None,
):
	if side == "client":
		payment_type = "Receive"
		party_type = "Customer"
		paid_from = RECEIVABLE_ACCOUNT
		paid_to = BANK_ACCOUNT
	else:
		payment_type = "Pay"
		party_type = "Supplier"
		paid_from = BANK_ACCOUNT
		paid_to = PAYABLE_ACCOUNT

	pe_dict = {
		"doctype": "Payment Entry",
		"payment_type": payment_type,
		"company": COMPANY,
		"posting_date": posting_date,
		"mode_of_payment": "Wire Transfer",
		"party_type": party_type,
		"party": party,
		"paid_from": paid_from,
		"paid_to": paid_to,
		"paid_amount": amount,
		"received_amount": amount,
		"reference_no": utr_no,
		"reference_date": posting_date,
		"custom_open_deal": deal_name,
		"custom_utr_number": utr_no,
		"custom_payment_timestamp": f"{posting_date} 15:30:00",
		"custom_notify_client_on_utr": 1 if side == "vendor" else 0,
	}
	if invoice_doctype and invoice_name:
		outstanding = frappe.db.get_value(invoice_doctype, invoice_name, "outstanding_amount") or amount
		alloc = min(flt(amount), flt(outstanding))
		if alloc > 0:
			pe_dict["references"] = [
				{
					"reference_doctype": invoice_doctype,
					"reference_name": invoice_name,
					"allocated_amount": alloc,
				}
			]

	pe = frappe.get_doc(pe_dict)
	pe.insert(ignore_permissions=True)
	pe.submit()
	return pe


def seed_open_deals_and_erp_transactions():
	"""Seed 24 MW Open Deals across 12 months with SQ, Client PI, SO, PO, VPI, POA, Invoices, Stock, and Payments."""
	counts = {
		"open_deals": 0,
		"supplier_quotations": 0,
		"client_pis": 0,
		"quotations": 0,
		"sales_orders": 0,
		"purchase_orders": 0,
		"vendor_pis": 0,
		"poas": 0,
		"sales_invoices": 0,
		"purchase_invoices": 0,
		"payment_entries": 0,
		"material_requests": 0,
		"purchase_receipts": 0,
		"delivery_notes": 0,
		"stock_entries": 0,
		"work_orders": 0,
	}

	for idx, plan in enumerate(MW_DEALS_PLAN):
		if frappe.db.exists("Open Deal", {"deal_title": plan["title"]}):
			continue

		yr, mo = MONTHS_12[plan["m"]]
		base_date = clamp_day(yr, mo, plan["day"])
		cust = SOLAR_CUSTOMERS[plan["cust_idx"]]
		vendor_a = SOLAR_SUPPLIERS[(idx * 2) % len(SOLAR_SUPPLIERS)]["name"]
		vendor_b = SOLAR_SUPPLIERS[(idx * 2 + 1) % len(SOLAR_SUPPLIERS)]["name"]

		mw_qty = float(plan["mw"])
		vendor_cost = flt(plan["vendor_cost"])
		margin_amt = round(vendor_cost * flt(plan["margin_pct"]) / 100.0, 2)
		selling_total = vendor_cost + margin_amt + flt(plan["dsc"]) + flt(plan["other"])
		vendor_rate = round(vendor_cost / mw_qty, 2)
		selling_rate = round(selling_total / mw_qty, 2)
		crm_deal_name = frappe.db.get_value("CRM Deal", {"deal_name": plan["title"]}, "name")
		contact_name = frappe.db.get_value("Contact", {"email_id": cust["email"]}, "name")

		# 1. Create parent Open Deal in MW
		deal = frappe.get_doc(
			{
				"doctype": "Open Deal",
				"deal_title": plan["title"],
				"company": COMPANY,
				"currency": CURRENCY,
				"customer": cust["name"],
				"contact_person": contact_name,
				"contact_email": cust["email"],
				"crm_deal": crm_deal_name,
				"project_capacity_mw": mw_qty,
				"project_location": plan["loc"],
				"requirement_summary": f"Turnkey {mw_qty:g} MW {plan['config']} EPC Supply, Installation & Commissioning at {plan['loc']}.",
				"vendor_material_cost": vendor_cost,
				"company_margin_percent": plan["margin_pct"],
				"company_margin_amount": margin_amt,
				"dsc_charges": plan["dsc"],
				"other_charges": plan["other"],
				"items": [
					{
						"item_code": plan["item"],
						"qty": mw_qty,
						"uom": "MW",
						"vendor_rate": vendor_rate,
						"selling_rate": selling_rate,
					}
				],
			}
		)
		deal.insert(ignore_permissions=True)
		frappe.db.set_value("Open Deal", deal.name, "creation", f"{base_date} 10:00:00", update_modified=False)
		counts["open_deals"] += 1

		# 2. Create 2 competing Supplier Quotations (Vendor A & Vendor B)
		sq_a = frappe.get_doc(
			{
				"doctype": "Supplier Quotation",
				"supplier": vendor_a,
				"company": COMPANY,
				"transaction_date": base_date,
				"valid_till": clamp_day(yr, mo, min(plan["day"] + 20, 28)),
				"currency": CURRENCY,
				"custom_open_deal": deal.name,
				"items": [
					{
						"item_code": plan["item"],
						"qty": mw_qty,
						"uom": "MW",
						"rate": vendor_rate,
					}
				],
			}
		)
		sq_a.insert(ignore_permissions=True)
		sq_a.submit()
		counts["supplier_quotations"] += 1

		sq_b = frappe.get_doc(
			{
				"doctype": "Supplier Quotation",
				"supplier": vendor_b,
				"company": COMPANY,
				"transaction_date": base_date,
				"valid_till": clamp_day(yr, mo, min(plan["day"] + 20, 28)),
				"currency": CURRENCY,
				"custom_open_deal": deal.name,
				"items": [
					{
						"item_code": plan["item"],
						"qty": mw_qty,
						"uom": "MW",
						"rate": round(vendor_rate * 1.045, 2),
					}
				],
			}
		)
		sq_b.insert(ignore_permissions=True)
		sq_b.submit()
		counts["supplier_quotations"] += 1

		if plan["mode"] == "proposals":
			continue

		# 3. Client selects preferred vendor (Vendor A)
		select_vendor_for_deal(
			deal_name=deal.name,
			supplier=vendor_a,
			quotation=sq_a.name,
			quoted_amount=flt(sq_a.grand_total),
			notes=f"Client approved {vendor_a} technical & commercial proposal for {mw_qty:g} MW.",
		)

		# 4. Generate Client Proforma Invoice (commercial PI)
		cpi_res = create_client_pi_doc(deal.name)
		frappe.db.set_value("Client Proforma Invoice", cpi_res["name"], "status", "Accepted" if plan["mode"] != "client_pi" else "Sent")
		counts["client_pis"] += 1

		# 5. Create & submit Client Quotation
		qtn_res = create_selling_quotation_doc(deal.name)
		qtn = frappe.get_doc("Quotation", qtn_res["name"])
		_submit_with_date(qtn, base_date)
		counts["quotations"] += 1

		if plan["mode"] == "client_pi":
			continue

		# 6. Record Customer PO & create/submit Sales Order
		so_date = str(min(add_days(base_date, 2), "2026-12-03"))
		so_res = create_selling_order_doc(
			deal_name=deal.name,
			customer_po_number=f"CPO-SOL-{yr}{mo:02d}-{idx + 1:03d}",
			customer_po_date=so_date,
		)
		so = frappe.get_doc("Sales Order", so_res["name"])
		so.delivery_date = str(min(add_days(so_date, 10), "2026-12-03"))
		for row in so.items:
			row.delivery_date = so.delivery_date
		_submit_with_date(so, so_date)
		counts["sales_orders"] += 1

		if plan["mode"] == "sales_order":
			continue

		# 7. Create & submit Vendor Purchase Order
		po_date = str(min(add_days(so_date, 1), "2026-12-03"))
		po_res = create_vendor_po_doc(deal.name)
		po = frappe.get_doc("Purchase Order", po_res["name"])
		po.schedule_date = str(min(add_days(po_date, 9), "2026-12-03"))
		for row in po.items:
			row.schedule_date = po.schedule_date
		_submit_with_date(po, po_date)
		counts["purchase_orders"] += 1

		# 8. Vendor Proforma Invoice & Vendor PO Acknowledgement
		vpi = frappe.get_doc(
			{
				"doctype": "Vendor Proforma Invoice",
				"open_deal": deal.name,
				"supplier": vendor_a,
				"purchase_order": po.name,
				"vendor_pi_number": f"VPI-{yr}{mo:02d}-{idx + 1:03d}",
				"pi_date": po_date,
				"currency": CURRENCY,
				"pi_amount": vendor_cost,
				"verification_status": "Verified" if plan["mode"] != "procurement" else "Pending Verification",
			}
		)
		vpi.insert(ignore_permissions=True)
		counts["vendor_pis"] += 1

		poa = frappe.get_doc(
			{
				"doctype": "Vendor PO Acknowledgement",
				"open_deal": deal.name,
				"supplier": vendor_a,
				"purchase_order": po.name,
				"poa_reference": f"POA-{yr}{mo:02d}-{idx + 1:03d}",
				"acknowledged_date": po_date,
				"expected_dispatch_date": str(min(add_days(po_date, 12), "2026-12-03")),
				"verification_status": "Verified" if plan["mode"] != "procurement" else "Pending Verification",
			}
		)
		poa.insert(ignore_permissions=True)
		counts["poas"] += 1

		if plan["mode"] == "procurement":
			continue

		# 9. Final Purchase Invoice & Sales Invoice via ERPNext mappers
		inv_date = str(min(add_days(po_date, 5), "2026-12-03"))
		pinv_res = create_invoice_for_deal(deal.name, "buying")
		pinv = frappe.get_doc("Purchase Invoice", pinv_res["name"])
		pinv.bill_no = f"VBILL-{yr}{mo:02d}-{idx + 1:03d}"
		pinv.bill_date = inv_date
		pinv.due_date = str(min(add_days(inv_date, 15), "2026-12-03"))
		_submit_with_date(pinv, inv_date)
		counts["purchase_invoices"] += 1

		sinv_res = create_invoice_for_deal(deal.name, "selling")
		sinv = frappe.get_doc("Sales Invoice", sinv_res["name"])
		sinv.due_date = str(min(add_days(inv_date, 15), "2026-12-03"))
		_submit_with_date(sinv, inv_date)
		counts["sales_invoices"] += 1

		# 10. Payment Entries & UTR Settlement
		pay_date_1 = str(min(add_days(inv_date, 1), "2026-12-03"))
		pay_date_2 = str(min(add_days(inv_date, 4), "2026-12-03"))

		# Reload deal to ensure accurate linked totals
		deal.reload()
		client_target = flt(sinv.grand_total)
		vendor_target = flt(pinv.grand_total)

		if plan["mode"] == "completed":
			# Two-tranche client receipt + two-tranche vendor payout with UTR notifications
			c1 = round(client_target * 0.40, 2)
			c2 = round(client_target - c1, 2)
			v1 = round(vendor_target * 0.40, 2)
			v2 = round(vendor_target - v1, 2)
			_create_payment(deal.name, "client", cust["name"], c1, pay_date_1, f"CLUTR{yr}{mo:02d}A{idx+1:02d}", "Sales Invoice", sinv.name)
			_create_payment(deal.name, "vendor", vendor_a, v1, pay_date_1, f"UTRSOL{yr}{mo:02d}A{idx+1:02d}", "Purchase Invoice", pinv.name)
			_create_payment(deal.name, "client", cust["name"], c2, pay_date_2, f"CLUTR{yr}{mo:02d}B{idx+1:02d}", "Sales Invoice", sinv.name)
			_create_payment(deal.name, "vendor", vendor_a, v2, pay_date_2, f"UTRSOL{yr}{mo:02d}B{idx+1:02d}", "Purchase Invoice", pinv.name)
			counts["payment_entries"] += 4
		elif plan["mode"] == "partial_settlement":
			c1 = round(client_target * 0.60, 2)
			v1 = round(vendor_target * 0.50, 2)
			_create_payment(deal.name, "client", cust["name"], c1, pay_date_1, f"CLUTR{yr}{mo:02d}P{idx+1:02d}", "Sales Invoice", sinv.name)
			_create_payment(deal.name, "vendor", vendor_a, v1, pay_date_2, f"UTRSOL{yr}{mo:02d}P{idx+1:02d}", "Purchase Invoice", pinv.name)
			counts["payment_entries"] += 2

	# 11. Monthly Material Requests & Manufacturing Work Orders + Solar BOS Stock Movements across all 12 months
	for m_idx, (yr, mo) in enumerate(MONTHS_12):
		mr_date = clamp_day(yr, mo, 3)
		marker = f"MR-SOL-{yr}{mo:02d}"
		if not frappe.db.exists("Material Request", {"title": marker}):
			mr = frappe.get_doc(
				{
					"doctype": "Material Request",
					"title": marker,
					"material_request_type": "Purchase",
					"company": COMPANY,
					"transaction_date": mr_date,
					"schedule_date": clamp_day(yr, mo, 12),
					"items": [
						{"item_code": "SOL-MOD-585WP", "qty": 1800, "warehouse": STORES_WAREHOUSE, "schedule_date": clamp_day(yr, mo, 12)},
						{"item_code": "SOL-INV-350KW", "qty": 4, "warehouse": STORES_WAREHOUSE, "schedule_date": clamp_day(yr, mo, 12)},
					],
				}
			)
			mr.insert(ignore_permissions=True)
			mr.submit()
			counts["material_requests"] += 1

		# Monthly Purchase Receipt (PV Modules + Inverters) and Delivery Note (1 MW Skid Dispatch)
		pr_marker = f"PR-SOL-{yr}{mo:02d}"
		if not frappe.db.exists("Purchase Receipt", {"supplier_delivery_note": pr_marker, "docstatus": 1}):
			pr = frappe.get_doc(
				{
					"doctype": "Purchase Receipt",
					"supplier": SOLAR_SUPPLIERS[m_idx % len(SOLAR_SUPPLIERS)]["name"],
					"supplier_delivery_note": pr_marker,
					"company": COMPANY,
					"posting_date": clamp_day(yr, mo, 11),
					"posting_time": "11:00:00",
					"set_posting_time": 1,
					"set_warehouse": STORES_WAREHOUSE,
					"items": [
						{"item_code": "SOL-MOD-585WP", "qty": 1200, "rate": 10200.0, "warehouse": STORES_WAREHOUSE},
						{"item_code": "SOL-INV-350KW", "qty": 3, "rate": 710000.0, "warehouse": STORES_WAREHOUSE},
					],
				}
			)
			pr.insert(ignore_permissions=True)
			pr.submit()
			counts["purchase_receipts"] += 1

		dn_marker = f"DN-SOL-{yr}{mo:02d}"
		if not frappe.db.exists("Delivery Note", {"lr_no": dn_marker, "docstatus": 1}):
			dn = frappe.get_doc(
				{
					"doctype": "Delivery Note",
					"customer": SOLAR_CUSTOMERS[m_idx % len(SOLAR_CUSTOMERS)]["name"],
					"lr_no": dn_marker,
					"company": COMPANY,
					"posting_date": clamp_day(yr, mo, 20),
					"posting_time": "16:00:00",
					"set_posting_time": 1,
					"set_warehouse": STORES_WAREHOUSE,
					"items": [
						{"item_code": "SOL-SKID-1MW", "qty": 2, "rate": 4800000.0, "warehouse": STORES_WAREHOUSE},
						{"item_code": "SOL-MMS-SET", "qty": 20, "rate": 185000.0, "warehouse": STORES_WAREHOUSE},
					],
				}
			)
			dn.insert(ignore_permissions=True)
			dn.submit()
			counts["delivery_notes"] += 1

		# Monthly Stock Transfer + Material Issue for EPC site consumption (keeps active stock ledger history)
		se_marker = f"SITE-DISPATCH-{yr}{mo:02d}"
		if not frappe.db.exists("Stock Entry", {"remarks": se_marker, "docstatus": 1}):
			se = frappe.get_doc(
				{
					"doctype": "Stock Entry",
					"stock_entry_type": "Material Issue",
					"company": COMPANY,
					"posting_date": clamp_day(yr, mo, 15),
					"posting_time": "14:00:00",
					"set_posting_time": 1,
					"from_warehouse": STORES_WAREHOUSE,
					"remarks": se_marker,
					"items": [
						{"item_code": "SOL-MOD-585WP", "qty": 800, "s_warehouse": STORES_WAREHOUSE},
						{"item_code": "SOL-CBL-DC4", "qty": 120, "s_warehouse": STORES_WAREHOUSE},
						{"item_code": "SOL-MMS-SET", "qty": 40, "s_warehouse": STORES_WAREHOUSE},
					],
				}
			)
			se.insert(ignore_permissions=True)
			se.submit()
			counts["stock_entries"] += 1

		# Monthly Work Order for 1 MW Solar Inverter & Switchgear Skid Assembly
		bom_name = frappe.db.get_value("BOM", {"item": "SOL-SKID-1MW", "docstatus": 1}, "name")
		wo_desc = f"1MW-SKID-BATCH-{yr}{mo:02d}"
		if bom_name and not frappe.db.exists("Work Order", {"description": wo_desc}):
			wo = frappe.get_doc(
				{
					"doctype": "Work Order",
					"production_item": "SOL-SKID-1MW",
					"bom_no": bom_name,
					"qty": 2,
					"company": COMPANY,
					"wip_warehouse": WIP_WAREHOUSE,
					"fg_warehouse": FG_WAREHOUSE,
					"source_warehouse": STORES_WAREHOUSE,
					"planned_start_date": clamp_day(yr, mo, 8),
					"description": wo_desc,
				}
			)
			wo.insert(ignore_permissions=True)
			wo.submit()
			counts["work_orders"] += 1

	frappe.db.commit()
	return counts
