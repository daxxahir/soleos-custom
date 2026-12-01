import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from lms_custom.collateral import approve_collateral, create_collateral
from lms_custom.review_management import (
	get_review_history,
	process_content_reviews_and_expiry,
	submit_content_review,
)


class TestSoleosLMSStep5D(FrappeTestCase):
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

	def _create_approved_collateral(self, title: str, review_date: str, expiry_date: str | None = None) -> str:
		f = frappe.get_doc({
			"doctype": "File",
			"file_name": f"{title.lower().replace(' ', '_')}.txt",
			"content": b"Training collateral content",
			"is_private": 1,
		}).insert(ignore_permissions=True)
		frappe.set_user("lms_author@soleos.test")
		col = create_collateral(
			title=title,
			category="Training Documents",
			file_url=f.file_url,
			review_date=review_date,
			expiry_date=expiry_date,
		)
		frappe.set_user("lms_moderator@soleos.test")
		approve_collateral(col, "Approved", review_date=review_date, expiry_date=expiry_date)
		frappe.db.set_value("Soleos Training Collateral", col, "reviewer", "lms_moderator@soleos.test")
		return col

	def test_01_scheduler_approaching_due_expired_and_no_duplicate_notifications(self):
		col_approaching = self._create_approved_collateral("Approaching Doc", add_days(today(), 5))
		col_due = self._create_approved_collateral("Due Doc", add_days(today(), -1))
		col_expired = self._create_approved_collateral("Expired Doc", add_days(today(), -30), add_days(today(), -2))

		frappe.set_user("Administrator")
		res1 = process_content_reviews_and_expiry(lead_days=14)
		self.assertGreaterEqual(res1["collateral"]["notified"], 3)

		self.assertEqual(frappe.db.get_value("Soleos Training Collateral", col_approaching, "review_status"), "Review Approaching")
		self.assertEqual(frappe.db.get_value("Soleos Training Collateral", col_due, "review_status"), "Review Due")
		self.assertEqual(frappe.db.get_value("Soleos Training Collateral", col_expired, "review_status"), "Expired")

		notif_count_1 = frappe.db.count("Notification Log", {"document_name": ["in", [col_approaching, col_due, col_expired]]})
		self.assertGreaterEqual(notif_count_1, 3)

		# Running scheduler again must NOT send duplicate notifications
		res2 = process_content_reviews_and_expiry(lead_days=14)
		self.assertEqual(res2["collateral"]["notified"], 0)
		notif_count_2 = frappe.db.count("Notification Log", {"document_name": ["in", [col_approaching, col_due, col_expired]]})
		self.assertEqual(notif_count_1, notif_count_2)

	def test_02_review_approval_history_and_permissions(self):
		col = self._create_approved_collateral("Reviewable Doc", add_days(today(), -1))

		# Unauthorized student cannot submit a review
		frappe.set_user("lms_student_only@soleos.test")
		with self.assertRaises(frappe.PermissionError):
			submit_content_review("Soleos Training Collateral", col, "Approved")

		# Moderator approves with next_review_date
		frappe.set_user("lms_moderator@soleos.test")
		next_rev = add_days(today(), 90)
		rev = submit_content_review(
			"Soleos Training Collateral",
			col,
			"Approved",
			comments="Content verified accurate",
			next_review_date=next_rev,
		)
		self.assertEqual(rev["review_status"], "Up to Date")
		self.assertEqual(str(frappe.db.get_value("Soleos Training Collateral", col, "review_date")), str(next_rev))

		# Archive via review decision
		arch = submit_content_review("Soleos Training Collateral", col, "Archived", comments="Superseded by new SOP")
		self.assertEqual(arch["review_status"], "Archived")
		self.assertEqual(frappe.db.get_value("Soleos Training Collateral", col, "approval_status"), "Archived")

		history = get_review_history("Soleos Training Collateral", col)
		self.assertEqual(len(history), 2)
		self.assertEqual(history[0]["decision"], "Archived")
		self.assertEqual(history[1]["decision"], "Approved")
