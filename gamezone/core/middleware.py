class SecurityHeadersMiddleware:
    """Attach defense-in-depth HTTP security headers to all responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Enforce strict script-src and style-src 'self' across the app; Django Admin uses inline styles/scripts.
        is_admin = request.path.startswith("/admin/")
        script_src = "'self' 'unsafe-inline'" if is_admin else "'self'"
        style_src = (
            "'self' 'unsafe-inline' https://fonts.googleapis.com"
            if is_admin
            else "'self' https://fonts.googleapis.com"
        )
        csp = (
            f"default-src 'self'; "
            f"script-src {script_src}; "
            f"style-src {style_src}; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' https: data:; "
            "frame-src 'self' https://www.youtube.com https://www.youtube-nocookie.com https://player.vimeo.com; "
            "connect-src 'self'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'; "
            "object-src 'none';"
        )

        response.setdefault("Content-Security-Policy", csp)
        response.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        )
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return response
