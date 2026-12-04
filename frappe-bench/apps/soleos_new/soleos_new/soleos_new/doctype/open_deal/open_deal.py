from __future__ import annotations

import frappe
from frappe.model.document import Document
from frappe.utils import flt, now_datetime


class OpenDeal(Document):
	def validate(self):
		"""Calculate item totals, vendor selection, commercial margins, and settlement balances."""
		self._recalculate_items()
		self._sync_selected_vendor_from_proposals()
		self._recalculate_commercials()
		self._recalculate_payment_settlement()
		self._auto_update_status()
		if self.is_new() and not self.activity_timeline:
			self.append(
				"activity_timeline",
				{
					"timestamp": now_datetime(),
					"stage": self.status,
					"actor": frappe.session.user,
					"summary": f"Open Deal registered: {self.deal_title}",
				},
			)

	def _recalculate_items(self):
		vendor_item_total = 0.0
		selling_item_total = 0.0
		for row in self.items or []:
			qty = flt(row.qty) or 1.0
			row.vendor_amount = flt(qty * flt(row.vendor_rate))
			row.selling_amount = flt(qty * flt(row.selling_rate))
			vendor_item_total += row.vendor_amount
			selling_item_total += row.selling_amount

		if self.items and vendor_item_total and not flt(self.vendor_material_cost):
			self.vendor_material_cost = vendor_item_total
		if (
			self.items
			and selling_item_total > vendor_item_total
			and not flt(self.company_margin_amount)
			and not flt(self.company_margin_percent)
		):
			self.company_margin_amount = selling_item_total - vendor_item_total

	def _sync_selected_vendor_from_proposals(self):
		selected_rows = [row for row in (self.vendor_proposals or []) if row.is_selected]
		if len(selected_rows) > 1:
			# Keep the most recently checked row if multiple are toggled
			chosen = selected_rows[-1]
			for row in selected_rows[:-1]:
				row.is_selected = 0
		elif len(selected_rows) == 1:
			chosen = selected_rows[0]
		else:
			chosen = None

		if chosen:
			changed_supplier = self.selected_supplier != chosen.supplier
			self.selected_supplier = chosen.supplier
			self.selected_supplier_name = chosen.supplier_name or frappe.db.get_value(
				"Supplier", chosen.supplier, "supplier_name"
			)
			if chosen.supplier_quotation:
				self.selected_supplier_quotation = chosen.supplier_quotation
			if flt(chosen.quoted_amount) and (changed_supplier or not flt(self.vendor_material_cost)):
				self.vendor_material_cost = flt(chosen.quoted_amount)
			if not self.client_selection_date:
				self.client_selection_date = now_datetime()

	def _recalculate_commercials(self):
		vendor_cost = flt(self.vendor_material_cost)
		if flt(self.company_margin_percent) and not flt(self.company_margin_amount):
			self.company_margin_amount = round(vendor_cost * flt(self.company_margin_percent) / 100.0, 2)
		elif vendor_cost and flt(self.company_margin_amount) and not flt(self.company_margin_percent):
			self.company_margin_percent = round((flt(self.company_margin_amount) / vendor_cost) * 100.0, 2)

		margin = flt(self.company_margin_amount)
		dsc = flt(self.dsc_charges)
		other = flt(self.other_charges)
		selling = flt(vendor_cost + margin + dsc + other)
		self.selling_amount = selling
		self.gross_margin = flt(selling - vendor_cost)
		self.gross_margin_percent = round((self.gross_margin / selling) * 100.0, 2) if selling else 0.0

	def _recalculate_payment_settlement(self):
		client_received = 0.0
		vendor_paid = 0.0
		for row in self.payment_ledger or []:
			amt = flt(row.amount)
			if row.transaction_side == "Client Payment" and row.status in ("Received", "Verified"):
				client_received += amt
			elif row.transaction_side == "Vendor Payment" and row.status in ("Paid", "Verified"):
				vendor_paid += amt

		self.total_client_received = flt(client_received)
		self.total_vendor_paid = flt(vendor_paid)
		self.client_outstanding = max(flt(self.selling_amount) - client_received, 0.0)
		self.vendor_outstanding = max(flt(self.vendor_material_cost) - vendor_paid, 0.0)
		self.net_cash_position = flt(client_received - vendor_paid)
		self.gross_margin_realized = max(flt(client_received - vendor_paid), 0.0) if (
			self.total_client_received and self.client_outstanding == 0 and self.vendor_outstanding == 0
		) else flt(self.gross_margin)

	def _auto_update_status(self):
		if self.status == "Cancelled":
			return
		has_settled = (
			flt(self.selling_amount) > 0
			and flt(self.vendor_material_cost) > 0
			and flt(self.client_outstanding) <= 0
			and flt(self.vendor_outstanding) <= 0
			and (self.sales_invoice or self.purchase_invoice)
		)
		if has_settled:
			self.status = "Completed"
		elif self.sales_invoice or self.purchase_invoice or self.payment_ledger:
			self.status = "Invoiced & Settlement"
		elif self.purchase_order or self.vendor_proforma_invoice or self.vendor_po_acknowledgement:
			self.status = "Procurement & Verification"
		elif self.sales_order or self.customer_po_number:
			self.status = "Customer PO & Sales Order"
		elif self.client_proforma_invoice or self.quotation:
			self.status = "Commercial & Client PI"
		elif self.selected_supplier:
			self.status = "Vendor Selected"
		elif self.vendor_proposals:
			self.status = "Vendor Proposals"
		elif not self.status:
			self.status = "Draft / Requirement"

	def add_activity(self, summary: str, stage: str | None = None, reference_doctype: str | None = None, reference_name: str | None = None):
		self.append(
			"activity_timeline",
			{
				"timestamp": now_datetime(),
				"stage": stage or self.status,
				"actor": frappe.session.user,
				"summary": summary[:140],
				"reference_doctype": reference_doctype,
				"reference_name": reference_name,
			},
		)
