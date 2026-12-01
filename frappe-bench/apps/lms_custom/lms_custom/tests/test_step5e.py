import frappe
from frappe.tests.utils import FrappeTestCase

from lms_custom.authoring import (
	create_draft_from_template,
	preview_content_draft,
	publish_draft_to_lesson,
	review_content_draft,
	save_content_draft,
	submit_draft_for_review,
)
from lms_custom.branding import get_brand_settings


class TestSoleosLMSStep5E(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for email, role in (
			("lms_author@soleos.test", "Course Creator"),
			("lms_moderator@soleos.test", "Moderator"),
		):
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User",
					"email": email,
					"first_name": "Test",
					"last_name": role,
					"user_type": "System User",
					"roles": [{"role": role}],
				}).insert(ignore_permissions=True)

		self.course = frappe.db.get_value("LMS Course", {"title": "Test Step5E Course"}, "name")
		if not self.course:
			self.course = frappe.get_doc({
				"doctype": "LMS Course",
				"title": "Test Step5E Course",
				"short_introduction": "Brand Course",
				"description": "Course for Step 5E",
				"published": 1,
			}).insert(ignore_permissions=True).name

		self.chapter = frappe.db.get_value("Course Chapter", {"course": self.course, "title": "Ch 5E"}, "name")
		if not self.chapter:
			self.chapter = frappe.get_doc({
				"doctype": "Course Chapter",
				"title": "Ch 5E",
				"course": self.course,
			}).insert(ignore_permissions=True).name

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_centralized_branding_in_preview_and_published_lesson(self):
		bs = frappe.get_single("Soleos Brand Settings")
		bs.brand_name = "Soleos Solar Academy"
		bs.company_logo = "/files/soleos-logo.png"
		bs.primary_color = "#123456"
		bs.secondary_color = "#ABCDEF"
		bs.approved_footer_text = "© 2026 Soleos Solar Academy"
		bs.custom_template_css = ".soleos-branded-lesson { letter-spacing: 0.2px; }"
		bs.save(ignore_permissions=True)

		cfg = get_brand_settings()
		self.assertEqual(cfg["brand_name"], "Soleos Solar Academy")
		self.assertEqual(cfg["primary_color"], "#123456")

		frappe.set_user("lms_author@soleos.test")
		draft_name = create_draft_from_template("Standard Lesson Template", "Branded Solar Lesson", self.course, self.chapter)
		save_content_draft(
			draft_name,
			blocks=[{"block_type": "Text", "heading": "Learning Objectives", "body": "Understand central branding."}],
		)

		preview1 = preview_content_draft(draft_name)
		self.assertIn("Soleos Solar Academy", preview1["html"])
		self.assertIn("#123456", preview1["html"])
		self.assertIn("/files/soleos-logo.png", preview1["html"])
		self.assertIn("© 2026 Soleos Solar Academy", preview1["html"])

		# Update centralized brand settings -> preview reflects change immediately without editing template
		frappe.set_user("Administrator")
		bs.reload()
		bs.primary_color = "#654321"
		bs.save(ignore_permissions=True)

		frappe.set_user("lms_author@soleos.test")
		preview2 = preview_content_draft(draft_name)
		self.assertIn("#654321", preview2["html"])

		submit_draft_for_review(draft_name)
		frappe.set_user("lms_moderator@soleos.test")
		review_content_draft(draft_name, "Approved")
		pub = publish_draft_to_lesson(draft_name)

		lesson_body = frappe.db.get_value("Course Lesson", pub["lesson"], "body")
		self.assertIn("/files/soleos-logo.png", lesson_body)
		self.assertIn("© 2026 Soleos Solar Academy", lesson_body)

	def test_02_brand_settings_permissions(self):
		frappe.set_user("lms_author@soleos.test")
		bs = frappe.get_single("Soleos Brand Settings")
		bs.brand_name = "Unauthorized Change"
		with self.assertRaises(frappe.PermissionError):
			bs.save()
