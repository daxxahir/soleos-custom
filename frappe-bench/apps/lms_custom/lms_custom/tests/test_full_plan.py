import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today
from frappe.website.serve import get_response

from lms_custom.analytics import (
	calculate_readiness_for_employee,
	get_analytics_dashboard,
	issue_certification,
	process_certification_expiry,
	verify_certificate,
)
from lms_custom.coaching import (
	create_coaching_plan,
	moderate_peer_submission,
	review_video_pitch,
	start_roleplay_session,
	submit_roleplay_turn,
	submit_video_pitch,
)
from lms_custom.dummy_data import seed_all_dummy_data
from lms_custom.engagement import acknowledge_announcement, award_verified_points, get_leaderboard
from lms_custom.offline import download_offline_learning_pack, sync_offline_completions
from lms_custom.solar_calculator import calculate_solar_project_cost, save_solar_scenario


class TestSoleosLMSFullPlan(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_seed_dummy_data_and_16_modules(self):
		res = seed_all_dummy_data()
		self.assertEqual(res["status"], "ok")
		self.assertEqual(res["courses_seeded"], 16)
		# Idempotent second run
		res2 = seed_all_dummy_data()
		self.assertEqual(res2["courses_seeded"], 16)
		self.assertGreaterEqual(frappe.db.count("Soleos Course"), 16)

	def test_02_coaching_call_consent_and_peer_moderation(self):
		seed_all_dummy_data()
		emp = frappe.db.get_value("Employee", {"user_id": "demo_field@soleosenergy.com"}, "name")
		# Call review without consent must fail
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({
				"doctype": "Soleos Call Review",
				"employee": emp,
				"consent_obtained": 0,
				"recording_reference": "/files/unconsented.mp3",
			}).insert(ignore_permissions=True)

		rp = start_roleplay_session("C&I Factory Owner Price Objection", emp)
		turn = submit_roleplay_turn(rp["session"], "Soleos ROI payback is 3.5 years with full warranty.", finish=1)
		self.assertEqual(turn["status"], "Evaluated")
		self.assertTrue(turn["evaluation"])

		pitch = submit_video_pitch("Test Pitch", employee=emp)
		frappe.set_user("demo_mgr@soleosenergy.com")
		rev = review_video_pitch(pitch, 91.0, "Approved", "Excellent")
		self.assertEqual(rev["status"], "Approved")
		plan = create_coaching_plan(emp, "Close 2 C&I deals", "Great progress", "Practice tender module", manager_rating=90)
		self.assertTrue(plan)

		frappe.set_user("demo_field@soleosenergy.com")
		peer = frappe.get_doc({
			"doctype": "Soleos Peer Submission",
			"title": "Unmoderated Tip",
			"category": "Field Tip",
			"content": "Always bring irradiance chart.",
		}).insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			moderate_peer_submission(peer.name, "Approved")

	def test_03_analytics_readiness_certifications_and_solar_calc(self):
		seed_all_dummy_data()
		emp = frappe.db.get_value("Employee", {"user_id": "demo_field@soleosenergy.com"}, "name")
		rd = calculate_readiness_for_employee(emp)
		self.assertGreater(rd["overall_score"], 0)

		cert = issue_certification(emp, "Soleos Solar Calculator Certified", validity_days=10)
		ver = verify_certificate(cert["verification_code"])
		self.assertTrue(ver["valid"])
		exp_stats = process_certification_expiry(lead_days=30)
		self.assertGreaterEqual(exp_stats["expiring"] + exp_stats["expired"], 1)

		dash = get_analytics_dashboard()
		self.assertEqual(dash["scope"], "leadership")
		self.assertGreater(dash["summary"]["learner_count"], 0)

		calc = calculate_solar_project_cost(50, subsidy_percent=10, margin_percent=10, financing_enabled=1)
		self.assertIn("Below Min Margin", calc["margin_alert"])
		self.assertGreater(calc["monthly_emi"], 0)
		saved = save_solar_scenario("Test 50kW Scenario", 50, 10, 18, 1, 1)
		self.assertEqual(saved["margin_alert"], "Within Approved Margin")

	def test_04_engagement_offline_and_lms_routing(self):
		seed_all_dummy_data()
		emp = frappe.db.get_value("Employee", {"user_id": "demo_field@soleosenergy.com"}, "name")
		a1 = award_verified_points(emp, "Course Completion", 50, "Soleos Test", "REF-1")
		a2 = award_verified_points(emp, "Course Completion", 50, "Soleos Test", "REF-1")
		self.assertTrue(a1)
		self.assertIsNone(a2, "Anti-gaming key must prevent duplicate point awards")
		self.assertTrue(len(get_leaderboard()) > 0)

		ann = frappe.db.get_value("Soleos Announcement", {"title": "2026 TOPCon Price List & Margin Guardrail Update"}, "name")
		frappe.set_user("demo_field@soleosenergy.com")
		with self.assertRaises(frappe.ValidationError):
			acknowledge_announcement(ann, "wrong")
		ack = acknowledge_announcement(ann, "12")
		self.assertTrue(ack["acknowledged"])

		pack = download_offline_learning_pack()
		self.assertGreaterEqual(len(pack["lessons"]), 16)
		synced = sync_offline_completions([{"lesson": pack["lessons"][0]["name"], "seconds_spent": 180}])
		self.assertEqual(synced["synced"], 1)

		frappe.set_user("Administrator")
		for route in ("lms-dashboard", "my-learning", "coaching-hub", "engagement-hub", "solar-calculator", "collateral-library", "content-authoring", "ai-authoring"):
			resp = get_response(f"lms_custom/{route}")
			self.assertEqual(resp.status_code, 200)
			legacy_redir = get_response(route)
			self.assertIn(legacy_redir.status_code, (301, 302))
			self.assertEqual(legacy_redir.headers.get("Location"), f"/lms_custom/{route}")
		redir = get_response("lms/dashboard")
		self.assertIn(redir.status_code, (301, 302))
		self.assertEqual(redir.headers.get("Location"), "/lms_custom/lms-dashboard")
