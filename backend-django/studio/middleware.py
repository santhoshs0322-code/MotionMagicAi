from .search_indexing import LANDING_PATHS


class ApiHeaders:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        from . import web_access
        blocked = web_access.gate(request)
        response = blocked if blocked is not None else self.get_response(request)
        response["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self), payment=(self)"
        response["Cross-Origin-Resource-Policy"] = "same-site"
        web_access.track(request, response)
        if blocked is not None:
            response["Cache-Control"] = "no-store, private"
        public_catalogue = request.path == "/api/v1/templates" or request.path.startswith(
            ("/api/v1/templates/artwork/", "/api/v1/daily-inspiration/artwork/"),
        )
        if request.path.startswith(("/api/", "/auth/")) and not (public_catalogue and response.status_code in (200, 304)):
            response["Cache-Control"] = "no-store"
        if request.path == "/" or request.path.startswith("/app/"):
            if not request.path.startswith(("/app/assets/", "/app/fonts/")):
                response["Cache-Control"] = "no-store, private"
            # GIS validates the button's origin from its cross-origin request.
            # Send only our origin to Google; never send the page path or query.
            response["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
            response["Content-Security-Policy"] = "default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client https://checkout.razorpay.com; style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style; font-src 'self'; img-src 'self' data: blob: https://cdn.pixabay.com https://*.amazonaws.com https://lh3.googleusercontent.com https://*.googleusercontent.com https://*.razorpay.com; media-src 'self' blob: https://*.amazonaws.com; connect-src 'self' https://accounts.google.com https://*.amazonaws.com https://api.razorpay.com; frame-src https://accounts.google.com https://api.razorpay.com https://checkout.razorpay.com; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        if request.path in LANDING_PATHS:
            response["Cache-Control"] = "no-store, private"
            response["Content-Security-Policy"] = "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; media-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"
        if request.path.startswith("/owner/"):
            response["Cache-Control"] = "no-store, private"
            response["X-Robots-Tag"] = "noindex, nofollow"
            response["Referrer-Policy"] = "same-origin"
            response["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' https://*.amazonaws.com; media-src 'self' https://*.amazonaws.com; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
        from .search_indexing import search_headers
        from .web_performance import performance_headers
        return performance_headers(request, search_headers(request, response))
