import frappe
from frappe.model.document import Document
from frappe.utils import flt


class ClientProformaInvoice(Document):
	def validate(self):
		"""Recompute commercial totals and sync parent Open Deal reference."""
		if self.items:
			vendor_sum = 0.0
			selling_sum = 0.0
			for row in self.items:
				qty = flt(row.qty) or 1.0
				row.vendor_amount = flt(qty * flt(row.vendor_rate))
				row.selling_amount = flt(qty * flt(row.selling_rate))
				vendor_sum += row.vendor_amount
				selling_sum += row.selling_amount
			if vendor_sum and not flt(self.vendor_material_cost):
				self.vendor_material_cost = vendor_sum
			if selling_sum and not (flt(self.company_margin_amount) or flt(self.dsc_charges) or flt(self.other_charges)):
				self.grand_total = selling_sum
				return

		self.grand_total = (
			flt(self.vendor_material_cost)
			+ flt(self.company_margin_amount)
			+ flt(self.dsc_charges)
			+ flt(self.other_charges)
		)

	def on_update(self):
		if self.open_deal and frappe.db.exists("Open Deal", self.open_deal):
			from soleos_new.services.open_deal_service import sync_child_doc_to_open_deal

			sync_child_doc_to_open_deal(self.open_deal, "Client Proforma Invoice", self.name)
