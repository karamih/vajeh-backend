from drf_spectacular.extensions import OpenApiAuthenticationExtension


class PlayerAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.players.authentication.PlayerAuthentication"
    name = "playerIdentity"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": "vajeh_guest",
            "description": "Signed guest cookie, or the Django session cookie of a logged-in user.",
        }
