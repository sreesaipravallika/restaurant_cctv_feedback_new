NUM_TABLES = 10

# Meal windows (24-hour clock). 11:30-12:00 and 15:30-16:00 are breaks.
PERIODS = {
    "Breakfast": ("09:00", "11:30"),
    "Lunch": ("12:00", "15:30"),
    "Snacks": ("16:00", "18:00"),
    "Dinner": ("18:00", "21:00"),
}

# One analysed frame every N seconds (same value used by the real pipeline)
SAMPLE_SECONDS = 5

# Sample menu, used only for the demo data
MENU = {
    "Breakfast": ["dosa", "idli", "vada", "pongal", "poori", "coffee"],
    "Lunch": ["meals", "biryani", "chapati", "fried rice", "curd rice"],
    "Snacks": ["samosa", "bajji", "masala dosa", "tea", "coffee"],
    "Dinner": ["dosa", "biryani", "parotta", "chapati", "fried rice", "idli"],
}
ALERT_MINUTES = 30   # alert staff if food has not arrived within this time