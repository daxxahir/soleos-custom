import frappe
from frappe.website.page_renderers.template_page import TemplatePage
from werkzeug.wrappers import Response

LMS_CUSTOM_ROUTES = {
	"it-training",
	"lms-dashboard",
	"my-learning",
	"coaching-hub",
	"engagement-hub",
	"solar-calculator",
	"collateral-library",
	"content-authoring",
	"ai-authoring",
}

REDIRECT_ALIASES = {
	"lms/dashboard": "/lms_custom/lms-dashboard",
	"lms/statistics": "/lms_custom/lms-dashboard",
	"lms/courses/new": "/app/soleos-course/new-soleos-course-1",
	"lms/courses/new/edit": "/app/soleos-course/new-soleos-course-1",
	"lms/course/new": "/app/soleos-course/new-soleos-course-1",
}

LMS_BRIDGE_SCRIPT = r"""
<script id="lms-custom-router-bridge">
(function () {
  var ROUTES = ["it-training", "lms-dashboard", "my-learning", "coaching-hub", "engagement-hub", "solar-calculator", "collateral-library", "content-authoring", "ai-authoring"];
  var ALIASES = {
    "lms/dashboard": "/lms_custom/lms-dashboard",
    "lms/statistics": "/lms_custom/lms-dashboard",
    "lms/courses/new": "/app/soleos-course/new-soleos-course-1",
    "lms/courses/new/edit": "/app/soleos-course/new-soleos-course-1",
    "lms/course/new": "/app/soleos-course/new-soleos-course-1"
  };

  function matchCustomRoute(url) {
    if (!url) return null;
    try {
      var u = new URL(url, window.location.origin);
      var p = u.pathname.replace(/^\/+|\/+$/g, "");
      if (ALIASES[p]) return ALIASES[p];
      for (var i = 0; i < ROUTES.length; i++) {
        var r = ROUTES[i];
        if (p === r || p === "lms/" + r || p === "lms-nav-" + r || p === "lms/lms-nav-" + r || p === "lms-custom/" + r || p === "lms_custom/" + r) {
          return "/lms_custom/" + r;
        }
      }
    } catch (e) {}
    return null;
  }

  function checkAndRedirect(url) {
    var target = matchCustomRoute(url || window.location.href);
    if (target && window.location.pathname !== target) {
      window.location.assign(target);
      return true;
    }
    return false;
  }

  checkAndRedirect();

  var origPush = history.pushState;
  history.pushState = function (state, title, url) {
    if (url && checkAndRedirect(url)) return;
    return origPush.apply(history, arguments);
  };

  var origReplace = history.replaceState;
  history.replaceState = function (state, title, url) {
    if (url && checkAndRedirect(url)) return;
    return origReplace.apply(history, arguments);
  };

  window.addEventListener("popstate", function () {
    checkAndRedirect();
  });

  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!a) return;
    var target = matchCustomRoute(a.getAttribute("href"));
    if (target && window.location.pathname !== target) {
      ev.preventDefault();
      ev.stopPropagation();
      window.location.assign(target);
    }
  }, true);
})();
</script>
"""


class LMSCustomPageRenderer(TemplatePage):
	def _resolve_redirect(self, clean: str) -> str | None:
		if clean in REDIRECT_ALIASES:
			return REDIRECT_ALIASES[clean]
		if clean in LMS_CUSTOM_ROUTES:
			return f"/lms_custom/{clean}"
		if clean.startswith("lms-custom/"):
			sub = clean[len("lms-custom/"):]
			if sub in LMS_CUSTOM_ROUTES:
				return f"/lms_custom/{sub}"
		if clean.startswith("lms/"):
			sub = clean[len("lms/"):]
			if sub in LMS_CUSTOM_ROUTES:
				return f"/lms_custom/{sub}"
		return None

	def can_render(self):
		clean = (self.path or "").strip("/")
		if self._resolve_redirect(clean):
			return True
		if clean in ("lms", "_lms"):
			return super().can_render()
		return False

	def render(self):
		clean = (self.path or "").strip("/")
		target = self._resolve_redirect(clean)
		if target:
			return Response("", status=302, headers={"Location": target})

		if frappe.local.request and frappe.local.request.path:
			req_clean = frappe.local.request.path.strip("/")
			req_target = self._resolve_redirect(req_clean)
			if req_target:
				return Response("", status=302, headers={"Location": req_target})

		html = self.get_html()
		html = self.add_csrf_token(html)
		if "</body>" in html:
			html = html.replace("</body>", f"{LMS_BRIDGE_SCRIPT}\n</body>")
		else:
			html += LMS_BRIDGE_SCRIPT
		return self.build_response(html)
