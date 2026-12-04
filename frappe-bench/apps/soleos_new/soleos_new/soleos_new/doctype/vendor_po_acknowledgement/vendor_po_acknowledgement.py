import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime


class VendorPOAcknowledgement(Document):
	def validate(self):
		"""Stamp verifier audit metadata when POA verification status is Verified."""
		if self.verification_status == "Verified" and not self.verified_by:
			self.verified_by = frappe.session.user
			self.verified_on = now_datetime()
		elif self.verification_status == "Pending Verification":
			self.verified_by = None
			self.verified_on = None

	def on_update(self):
		if self.open_deal and frappe.db.exists("Open Deal", self.open_deal):
			from soleos_new.services.open_deal_service import sync_child_doc_to_open_deal

			sync_child_doc_to_open_deal(self.open_deal, "Vendor PO Acknowledgement", self.name)
