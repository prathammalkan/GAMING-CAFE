from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Game


class StaticViewSitemap(Sitemap):
    priority = 0.7
    changefreq = "weekly"

    def items(self):
        return ["home", "browse", "stations", "cafeteria", "privacy", "terms"]

    def location(self, item):
        return reverse(item)


class GameSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return Game.objects.all()

    def lastmod(self, obj):
        return obj.updated_at
