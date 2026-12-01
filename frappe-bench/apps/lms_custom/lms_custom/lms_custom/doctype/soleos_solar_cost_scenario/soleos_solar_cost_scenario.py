from frappe.model.document import Document


class SoleosSolarCostScenario(Document):
	def validate(self):
		from lms_custom.solar_calculator import populate_scenario_calculations
		populate_scenario_calculations(self)
