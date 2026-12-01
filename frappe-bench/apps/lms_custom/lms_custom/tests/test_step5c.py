import frappe
from frappe.tests.utils import FrappeTestCase

from lms_custom.collateral import (
	access_collateral_file,
	approve_collateral,
	create_collateral,
	create_new_collateral_version,
	get_collateral_history,
	get_collateral_library,
	submit_collateral_for_review,
)


class TestSoleosLMSStep5C(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for email, role in (
			("lms_author@soleos.test", "Course Creator"),
			("lms_moderator@soleos.test", "Moderator"),
			("lms_student_only@soleos.test", "LMS Student"),
		):
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User",
					"email": email,
					"first_name": "Test",
					"last_name": role,
					"user_type": "System User" if role != "LMS Student" else "Website User",
					"roles": [{"role": role}],
				}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def _upload_file(self, filename: str, content: bytes) -> str:
		f = frappe.get_doc({
			"doctype": "File",
			"file_name": filename,
			"content": content,
			"is_private": 1,
		}).insert(ignore_permissions=True)
		return f.file_url

	def test_01_create_upload_approve_versioning_and_history(self):
		frappe.set_user("lms_author@soleos.test")
		file_v1 = self._upload_file("solar_brochure_v1.txt", b"Soleos Commercial Brochure v1")
		col_v1 = create_collateral(
			title="Soleos Commercial Brochure",
			category="Brochures",
			file_url=file_v1,
			description="Initial brochure",
			version="1.0",
		)
		sub1 = submit_collateral_for_review(col_v1)
		self.assertEqual(sub1["approval_status"], "Under Review")

		frappe.set_user("lms_moderator@soleos.test")
		app1 = approve_collateral(col_v1, "Approved", effective_date="2026-11-01", review_date="2027-05-01")
		self.assertEqual(app1["approval_status"], "Approved")
		self.assertEqual(app1["is_current_version"], 1)

		# Approved version must not be overwritten in place
		v1_doc = frappe.get_doc("Soleos Training Collateral", col_v1)
		v1_doc.version = "1.1"
		with self.assertRaises(frappe.ValidationError):
			v1_doc.save(ignore_permissions=True)

		# Create v2 linked to v1
		frappe.set_user("lms_author@soleos.test")
		file_v2 = self._upload_file("solar_brochure_v2.txt", b"Soleos Commercial Brochure v2")
		col_v2 = create_new_collateral_version(col_v1, new_version="2.0", file_url=file_v2)
		submit_collateral_for_review(col_v2)

		frappe.set_user("lms_moderator@soleos.test")
		app2 = approve_collateral(col_v2, "Approved", effective_date="2026-11-26")
		self.assertEqual(app2["is_current_version"], 1)
		self.assertEqual(app2["previous_version"], col_v1)

		# Historical v1 is preserved as Superseded with original file intact
		v1_after = frappe.get_doc("Soleos Training Collateral", col_v1)
		self.assertEqual(v1_after.approval_status, "Superseded")
		self.assertEqual(v1_after.is_current_version, 0)
		self.assertEqual(v1_after.file, file_v1)

		history = get_collateral_history(col_v2)
		self.assertEqual([h["version"] for h in history], ["2.0", "1.0"])

	def test_02_permissions_and_file_access(self):
		frappe.set_user("lms_author@soleos.test")
		file_url = self._upload_file("internal_policy.txt", b"Internal HR Policy")
		draft_col = create_collateral(
			title="Restricted Policy",
			category="Policies",
			file_url=file_url,
			allowed_roles="HR Manager,Moderator",
		)

		# Student cannot create or read Draft or role-restricted Approved collateral
		frappe.set_user("lms_student_only@soleos.test")
		with self.assertRaises(frappe.PermissionError):
			create_collateral(title="Hack", category="Policies", file_url=file_url)
		with self.assertRaises(frappe.PermissionError):
			access_collateral_file(draft_col)

		frappe.set_user("lms_moderator@soleos.test")
		approve_collateral(draft_col, "Approved")
		mod_access = access_collateral_file(draft_col)
		self.assertEqual(mod_access["file"], file_url)

		frappe.set_user("lms_student_only@soleos.test")
		with self.assertRaises(frappe.PermissionError):
			access_collateral_file(draft_col)
		lib = get_collateral_library(category="Policies")
		self.assertFalse(any(i["name"] == draft_col for i in lib))
