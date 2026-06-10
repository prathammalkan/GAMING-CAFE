from django.core.management.base import BaseCommand
from django.utils.text import slugify

from core.models import GalleryImage, Game, Genre, Platform, GamingStation, FoodItem

class Command(BaseCommand):
    help = "Seed DEMON ZONE with games, consoles, stations, and cafeteria items."

    def add_arguments(self, parser):
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Only seed when no games exist yet.",
        )

    def handle(self, *args, **options):
        if options["if_empty"] and Game.objects.exists():
            self.stdout.write("Skipping seed because games already exist.")
            return

        genre_data = [
            ("PC Games", "#FF6B2C", "bolt"),
            ("PS5 Console", "#47D7AC", "gamepad"),
            ("PS4 Console", "#F04F78", "gamepad"),
            ("Car Simulator", "#6C8CFF", "track"),
            ("Bike Simulator", "#FDBB2D", "track"),
        ]

        genres = {}
        platforms = {}
        for name, color, icon in genre_data:
            genres[name], _ = Genre.objects.get_or_create(
                slug=slugify(name),
                defaults={"name": name, "accent_color": color, "icon": icon},
            )
            platforms[name], _ = Platform.objects.get_or_create(
                slug=slugify(name),
                defaults={"name": name},
            )

        # Base default image for missing ones
        generic_cover = "https://images.unsplash.com/photo-1542751371-adc38448a05e?auto=format&fit=crop&w=900&q=80"
        generic_banner = "https://images.unsplash.com/photo-1511512578047-dfb367046420?auto=format&fit=crop&w=1600&q=80"

        game_list_raw = [
            ("Valorant", "PC Games", True),
            ("CS GO 2", "PC Games", False),
            ("Rainbow Seige 6", "PC Games", False),
            ("Fortnite", "PC Games", True),
            ("League of Legends", "PC Games", False),

            ("GTA V", "PS5 Console", True),
            ("Last Of Us 2 Remastered", "PS5 Console", True),
            ("Ghost Of Tsushima", "PS5 Console", False),
            ("Ghost Of Yotei", "PS5 Console", False),
            ("Black Myth Wukong", "PS5 Console", True),
            ("The Witcher 3", "PS5 Console", False),
            ("God Of War Ragnarok", "PS5 Console", True),

            ("GTA San Andreas", "PS4 Console", False),
            ("GTA Vice City", "PS4 Console", False),
            ("Counter Strike Source", "PS4 Console", False),
            ("Hitman 3", "PS4 Console", False),
            ("WWE 2K24", "PS4 Console", False),

            ("F1 26", "Car Simulator", True),
            ("Gran Turismo 7", "Car Simulator", False),
            ("Dirt Rally 2.0", "Car Simulator", False),

            ("Moto GP 25", "Bike Simulator", True),
        ]

        # Mix and seed the games
        for i, (title, cat, is_feat) in enumerate(game_list_raw):
            game, _ = Game.objects.update_or_create(
                slug=slugify(title),
                defaults={
                    "title": title,
                    "tagline": f"Experience {title} at DEMON ZONE",
                    "short_description": "Top tier gaming and simulation experience.",
                    "description": f"Enjoy {title} in our premium lounges with ultra high refresh rate screens and premium peripherals.",
                    "studio": "DEMON ZONE curated",
                    "release_year": 2026,
                    "playtime": "Any",
                    "age_rating": "All",
                    "price": 50.00,
                    "discount_price": 40.00,
                    "critic_score": 95,
                    "player_rating": 4.8,
                    "is_featured": is_feat,
                    "is_trending": (i % 2 == 0),
                    "is_new_release": (i % 3 == 0),
                    "is_editors_pick": (i % 4 == 0),
                    "hero_badge": "Available Now",
                    "cover_url": generic_cover,
                    "banner_url": generic_banner,
                },
            )
            game.genres.set([genres[cat]])
            game.platforms.set([platforms[cat]])
            if not game.gallery.exists():
                GalleryImage.objects.create(
                    game=game,
                    image_url=game.banner_url,
                    caption="Signature key art",
                    sort_order=1,
                )
                GalleryImage.objects.create(
                    game=game,
                    image_url=game.cover_url,
                    caption="Cover frame",
                    sort_order=2,
                )

        # Seed gaming stations
        station_data = [
            ("VIP PC Lounge - Seat 1", "PC", 120.00),
            ("VIP PC Lounge - Seat 2", "PC", 120.00),
            ("VIP PC Lounge - Seat 3", "PC", 120.00),
            ("Regular PC Arena - Seat A1", "PC", 80.00),
            ("Regular PC Arena - Seat A2", "PC", 80.00),
            ("PS5 Pro Lounge - Console A", "PS5", 150.00),
            ("PS5 Pro Lounge - Console B", "PS5", 150.00),
            ("PS4 Casual Zone - Console X", "PS4", 100.00),
            ("PS4 Casual Zone - Console Y", "PS4", 100.00),
            ("Formula 1 Motion Rig", "CAR_SIM", 250.00),
            ("Dirt Rally Motion Seat", "CAR_SIM", 220.00),
            ("MotoGP Superbike Simulator", "BIKE_SIM", 200.00),
        ]
        
        for name, stype, price in station_data:
            GamingStation.objects.get_or_create(
                name=name,
                defaults={"station_type": stype, "price_per_hour": price, "is_available": True}
            )

        # Seed cafeteria food items
        food_data = [
            ("Double Cheese Loaded Burger", "double-cheese-loaded-burger", "MAINS", 149.00, "Loaded chicken patty with melted double cheddar, lettuce, and premium DZ sauce.", "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80"),
            ("Spicy Peri Peri French Fries", "spicy-peri-peri-french-fries", "SNACKS", 99.00, "Crispy golden french fries tossed in hot peri peri seasoning.", "https://images.unsplash.com/photo-1573080496219-bb080dd4f877?auto=format&fit=crop&w=600&q=80"),
            ("Double Pepperoni Feast Pizza", "double-pepperoni-feast-pizza", "MAINS", 299.00, "10-inch hand-tossed pizza topped with rich mozzarella cheese and double pepperoni.", "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=600&q=80"),
            ("Chilled Cold Coffee with Ice Cream", "chilled-cold-coffee-with-ice-cream", "DRINKS", 119.00, "Perfectly brewed cold coffee blended with milk and topped with creamy vanilla ice cream.", "https://images.unsplash.com/photo-1517701604599-bb29b565090c?auto=format&fit=crop&w=600&q=80"),
            ("Monster Energy Ultra Can", "monster-energy-ultra-can", "DRINKS", 160.00, "Zero ultra sugar-free Monster energy drink to keep your gaming session intense.", "https://images.unsplash.com/photo-1622543953490-0b70ed11356e?auto=format&fit=crop&w=600&q=80"),
            ("Sizzling Brownie with Hot Fudge", "sizzling-brownie-with-hot-fudge", "DESSERTS", 179.00, "Warm chocolate fudge brownie served with vanilla scoop on a sizzling skillet.", "https://images.unsplash.com/photo-1606313564200-e75d5e30476c?auto=format&fit=crop&w=600&q=80"),
            ("Classic Club Sandwich", "classic-club-sandwich", "SNACKS", 129.00, "Triple-layered bread filled with fresh vegetables, chicken strips, egg, and mayonnaise.", "https://images.unsplash.com/photo-1528735602780-2552fd46c7af?auto=format&fit=crop&w=600&q=80"),
            ("Hot Cheese Special Maggi", "hot-cheese-special-maggi", "SNACKS", 79.00, "Everyone's favorite Maggi noodles loaded with extra cheese, spices, and veggies.", "https://images.unsplash.com/photo-1612927601601-6638404737ce?auto=format&fit=crop&w=600&q=80")
        ]

        for name, slug, cat, price, desc, img_url in food_data:
            FoodItem.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "category": cat,
                    "price": price,
                    "description": desc,
                    "image_url": img_url,
                    "is_available": True
                }
            )

        self.stdout.write(self.style.SUCCESS("DEMON ZONE content with gaming stations and cafeteria menu is ready."))
