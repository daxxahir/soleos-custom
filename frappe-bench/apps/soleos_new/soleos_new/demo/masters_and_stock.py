from __future__ import annotations

import frappe
from frappe.utils import flt

from .constants import (
	COMPANY,
	CURRENCY,
	EXPENSE_ACCOUNT,
	INCOME_ACCOUNT,
	PAYABLE_ACCOUNT,
	RECEIVABLE_ACCOUNT,
	SOLAR_CUSTOMERS,
	SOLAR_ITEMS,
	SOLAR_SUPPLIERS,
	STORES_WAREHOUSE,
	WIP_WAREHOUSE,
)


def seed_masters_and_opening_stock():
	"""Create idempotent Solar EPC MW UOM, Cost Centers, Customers, Suppliers, Items, BOMs, and Opening Stock."""
	if not frappe.db.exists("UOM", "MW"):
		frappe.get_doc({"doctype": "UOM", "uom_name": "MW", "must_be_whole_number": 0}).insert(ignore_permissions=True)

	# Ensure Solar EPC Cost Centers exist under company root
	root_cc = frappe.db.get_value("Cost Center", {"company": COMPANY, "is_group": 1}, "name") or "soleos - S"
	for cc_name in ("Solar EPC", "Solar O&M", "International EPC"):
		full_cc = f"{cc_name} - S"
		if not frappe.db.exists("Cost Center", full_cc):
			frappe.get_doc(
				{
					"doctype": "Cost Center",
					"cost_center_name": cc_name,
					"parent_cost_center": root_cc,
					"company": COMPANY,
					"is_group": 0,
				}
			).insert(ignore_permissions=True)

	# Customers + Contacts
	for idx, c in enumerate(SOLAR_CUSTOMERS):
		if not frappe.db.exists("Customer", c["name"]):
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": c["name"],
					"customer_type": "Company",
					"customer_group": c["group"],
					"territory": c["territory"],
					"default_currency": CURRENCY,
					"gst_category": "Unregistered",
				}
			).insert(ignore_permissions=True)

		if not frappe.db.exists("Contact", {"email_id": c["email"]}):
			names = c["contact"].split(" ", 1)
			contact = frappe.get_doc(
				{
					"doctype": "Contact",
					"first_name": names[0],
					"last_name": names[1] if len(names) > 1 else "",
					"email_ids": [{"email_id": c["email"], "is_primary": 1}],
					"links": [{"link_doctype": "Customer", "link_name": c["name"]}],
				}
			)
			contact.insert(ignore_permissions=True)

	# Suppliers
	for s in SOLAR_SUPPLIERS:
		if not frappe.db.exists("Supplier", s["name"]):
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": s["name"],
					"supplier_type": "Company",
					"supplier_group": s["group"],
					"country": s["country"],
					"default_currency": CURRENCY,
					"gst_category": "Unregistered",
				}
			).insert(ignore_permissions=True)

	# Items (MW Packages & Solar Components)
	for it in SOLAR_ITEMS:
		if not frappe.db.exists("Item", it["code"]):
			doc = {
				"doctype": "Item",
				"item_code": it["code"],
				"item_name": it["name"],
				"item_group": it["group"],
				"stock_uom": it["uom"],
				"is_stock_item": it["is_stock"],
				"gst_hsn_code": it["hsn"],
				"standard_rate": it["rate"],
				"valuation_rate": round(it["rate"] * 0.85, 2) if it["is_stock"] else 0,
				"item_defaults": [
					{
						"company": COMPANY,
						"default_warehouse": STORES_WAREHOUSE if it["is_stock"] else None,
						"income_account": INCOME_ACCOUNT,
						"expense_account": EXPENSE_ACCOUNT,
					}
				],
			}
			frappe.get_doc(doc).insert(ignore_permissions=True)

	# Create default BOM for 1 MW Solar Inverter & Switchgear Skid Assembly
	if not frappe.db.exists("BOM", {"item": "SOL-SKID-1MW", "docstatus": 1}):
		bom = frappe.get_doc(
			{
				"doctype": "BOM",
				"item": "SOL-SKID-1MW",
				"company": COMPANY,
				"quantity": 1,
				"currency": CURRENCY,
				"is_active": 1,
				"is_default": 1,
				"with_operations": 0,
				"items": [
					{"item_code": "SOL-INV-350KW", "qty": 3, "rate": 720000.0},
					{"item_code": "SOL-ACDB-HV", "qty": 1, "rate": 450000.0},
					{"item_code": "SOL-CBL-DC4", "qty": 50, "rate": 6200.0},
				],
			}
		)
		bom.insert(ignore_permissions=True)
		bom.submit()

	# Opening Stock Material Receipt on 2025-11-25 so all 12 months have abundant stock without negative inventory
	opening_marker = "OPENING-SOLAR-STOCK-2025-11"
	if not frappe.db.exists("Stock Entry", {"remarks": opening_marker, "docstatus": 1}):
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": "2025-11-25",
				"posting_time": "09:00:00",
				"set_posting_time": 1,
				"to_warehouse": STORES_WAREHOUSE,
				"remarks": opening_marker,
				"items": [
					{"item_code": "SOL-MOD-585WP", "qty": 180000, "basic_rate": 9800.0, "t_warehouse": STORES_WAREHOUSE, "allow_zero_valuation_rate": 0},
					{"item_code": "SOL-INV-350KW", "qty": 650, "basic_rate": 680000.0, "t_warehouse": STORES_WAREHOUSE},
					{"item_code": "SOL-MMS-SET", "qty": 4500, "basic_rate": 170000.0, "t_warehouse": STORES_WAREHOUSE},
					{"item_code": "SOL-CBL-DC4", "qty": 12000, "basic_rate": 5800.0, "t_warehouse": STORES_WAREHOUSE},
					{"item_code": "SOL-ACDB-HV", "qty": 180, "basic_rate": 420000.0, "t_warehouse": STORES_WAREHOUSE},
					{"item_code": "SOL-BESS-BLK", "qty": 80, "basic_rate": 8100000.0, "t_warehouse": STORES_WAREHOUSE},
					{"item_code": "SOL-SKID-1MW", "qty": 45, "basic_rate": 4500000.0, "t_warehouse": STORES_WAREHOUSE},
				],
			}
		)
		se.insert(ignore_permissions=True)
		se.submit()

	frappe.db.commit()
	return {"customers": len(SOLAR_CUSTOMERS), "suppliers": len(SOLAR_SUPPLIERS), "items": len(SOLAR_ITEMS)}
