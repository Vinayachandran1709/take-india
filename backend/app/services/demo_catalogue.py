"""What each of the nine demo stores shows. All names are invented.

No reviews, results, health claims or contact details belong here.
Weekdays use 0 for Sunday, as in the timetable.
"""

WEEKDAYS = (1, 2, 3, 4, 5, 6)
ALL_DAYS = (0, 1, 2, 3, 4, 5, 6)


def visit(key, title, category, price, minutes, text, *, advance=0, full=False, staff=None,
          variants=(), add_ons=(), note=None):
    return {
        "key": key, "title": title, "category": category, "price": price, "minutes": minutes,
        "text": text, "advance": price if full else advance, "full": full, "staff": staff,
        "variants": variants, "add_ons": add_ons, "note": note, "mode": "APPOINTMENT",
    }


def group(key, title, category, price, minutes, text, *, seats, classes=(), trial_seats=None,
          workshop=None, full=False, note=None):
    return {
        "key": key, "title": title, "category": category, "price": price, "minutes": minutes,
        "text": text, "advance": price if full else 0, "full": full, "seats": seats,
        "classes": classes, "trial_seats": trial_seats, "workshop": workshop, "note": note,
        "mode": "BATCH",
    }


def monthly(key, name, price, services, months=1):
    return {"key": key, "name": name, "kind": "MONTHLY", "price": price, "months": months,
            "services": services}


def pack(key, name, price, sessions, valid_days, services):
    return {"key": key, "name": name, "kind": "SESSIONS", "price": price, "sessions": sessions,
            "valid_days": valid_days, "services": services}


def store(slug, name, vertical, kind, opens, closes, staff, services, plans=(), questions=(),
          days=WEEKDAYS):
    return {"slug": slug, "name": name, "vertical": vertical, "kind": kind, "opens": opens,
            "closes": closes, "days": days, "staff": staff, "services": services,
            "plans": plans, "questions": questions}


STORES = (
    store(
        "demo-salon", "Demo Salon", "SALON", "SALON", "10:00", "20:00",
        ("Asha", "Kabir", "Meena"),
        (
            visit("haircut", "Haircut", "Hair", 500, 45, "A wash, cut and simple blow-dry.",
                  variants=(("short", "Short hair", 400, 30), ("medium", "Medium hair", 500, 45),
                            ("long", "Long hair", 700, 60)),
                  add_ons=(("wash", "Deep conditioning", 300, 15, None),
                           ("style", "Styling", 250, 15, None))),
            visit("colour", "Hair colour", "Hair", 2500, 120,
                  "Choose your shade with your stylist before we start.", advance=500),
            visit("facial", "Classic facial", "Skin", 1200, 60, "A calm hour with a facial."),
            visit("manicure", "Manicure", "Hands and feet", 600, 45,
                  "Shape, care and a polish of your choice."),
        ),
        questions=(("Can I choose my stylist?", "Yes. Pick a time, then choose a stylist or let "
                    "us assign one."),),
        days=ALL_DAYS,
    ),
    store(
        "demo-nails", "Demo Nail Studio", "NAIL_STUDIO", "SALON", "11:00", "20:00",
        ("Riya", "Tara"),
        (
            visit("gel", "Gel polish", "Nails", 900, 60, "Shape, prep and one gel colour.",
                  advance=200,
                  add_ons=(("removal", "Removal of old gel", 200, 15, None),
                           ("simple", "Simple nail art", 300, 20, "art"),
                           ("detailed", "Detailed nail art", 600, 40, "art"))),
            visit("extensions", "Nail extensions", "Nails", 1800, 120,
                  "Full set. Choose your length and shape at the studio.", advance=200,
                  variants=(("short", "Short length", 1800, 120), ("long", "Long length",
                                                                   2200, 150)),
                  add_ons=(("removal", "Removal of old set", 300, 30, None),
                           ("art", "Nail art", 500, 30, None))),
            visit("care", "Basic hand care", "Care", 500, 45, "Clean, shape and cuticle care."),
        ),
        questions=(("Why is there an advance?", "It holds your time. It is part of your total."),),
        days=ALL_DAYS,
    ),
    store(
        "demo-yoga", "Demo Yoga Studio", "YOGA_DANCE", "FITNESS", "06:00", "20:30",
        ("Nila", "Arjun"),
        (
            group("morning", "Morning yoga", "Classes", 350, 60,
                  "A steady class for all levels. Mats are at the studio.",
                  seats=20, trial_seats=5, classes=((WEEKDAYS, "06:30", 0),)),
            group("evening", "Evening yoga", "Classes", 350, 60,
                  "A slower class to end the day.",
                  seats=20, trial_seats=5, classes=((WEEKDAYS, "18:30", 1),)),
        ),
        plans=(
            monthly("month", "Monthly plan", 2500, ("morning", "evening")),
            pack("ten", "10-class plan", 3000, 10, 60, ("morning", "evening")),
        ),
        questions=(("What should I bring?", "Water and comfortable clothes."),),
    ),
    store(
        "demo-dance", "Demo Dance Studio", "YOGA_DANCE", "FITNESS", "09:00", "21:00",
        ("Dev", "Sana"),
        (
            group("beginner", "Beginner dance", "Weekly batches", 400, 60,
                  "Start here. No experience needed.",
                  seats=18, trial_seats=4, classes=(((1, 3, 5), "18:00", 0),)),
            group("kids", "Kids dance", "Weekly batches", 350, 60, "For ages 6 to 12.",
                  seats=16, trial_seats=4, classes=(((2, 4, 6), "17:00", 1),)),
            group("weekend", "Weekend dance", "Weekly batches", 450, 90,
                  "A longer class for people who work on weekdays.",
                  seats=18, trial_seats=4, classes=(((0, 6), "10:00", 0),)),
        ),
        plans=(monthly("month", "Monthly plan", 2200, ("beginner", "kids", "weekend")),),
        questions=(("Can I try a class first?", "Yes. Tick the free trial seat when you book."),),
        days=ALL_DAYS,
    ),
    store(
        "demo-gym", "Demo Fitness Studio", "GYM_FITNESS", "FITNESS", "06:00", "22:00",
        ("Vikram", "Isha"),
        (
            group("circuit", "Group circuit class", "Classes", 300, 45,
                  "A small group class with a trainer.",
                  seats=15, trial_seats=4, classes=((WEEKDAYS, "07:00", 0),
                                                    (WEEKDAYS, "19:00", 1))),
            visit("personal", "Personal training", "Training", 800, 60,
                  "One hour with a trainer.", staff=(0, 1)),
        ),
        plans=(
            monthly("month", "Monthly membership", 1800, ("circuit",)),
            monthly("quarter", "3-month membership", 4800, ("circuit",), 3),
            pack("personal", "8 personal training sessions", 5600, 8, 60, ("personal",)),
        ),
        questions=(("Do I need my own shoes?", "Yes. Please bring clean indoor shoes."),),
    ),
    store(
        "demo-beauty-clinic", "Demo Skin Clinic", "BEAUTY_CLINIC", "CLINIC", "10:00", "19:00",
        ("Consultant A", "Consultant B"),
        (
            visit("consultation", "First consultation", "Visits", 600, 30,
                  "Meet a consultant and talk about what you want."),
            visit("session-a", "Session A", "Sessions", 2000, 45,
                  "Your consultant tells you if this session is right for you."),
            visit("session-b", "Session B", "Sessions", 3000, 60,
                  "Your consultant tells you if this session is right for you."),
        ),
        plans=(pack("five", "5-session pack", 9000, 5, 180, ("session-a",)),),
        questions=(("Which visit should I book first?", "Start with a first consultation."),),
    ),
    store(
        "demo-wellness", "Demo Wellness Clinic", "HEALTH_WELLNESS", "CLINIC", "09:00", "18:00",
        ("Consultant C", "Consultant D"),
        (
            visit("first", "First visit", "Visits", 800, 45, "A longer first meeting."),
            visit("follow-up", "Follow-up visit", "Visits", 500, 30, "For people we have met."),
            visit("online", "Online visit", "Visits", 500, 30,
                  "Meet by video call. The clinic sends you the link before the visit."),
        ),
        plans=(pack("ten", "10-visit pack", 4500, 10, 180, ("follow-up", "online")),),
        questions=(("How does an online visit work?", "You choose a time here. The clinic shares "
                    "the call link before it starts."),),
    ),
    store(
        "demo-bridal", "Demo Bridal Studio", "BRIDAL_STUDIO", "SALON", "09:00", "20:00",
        ("Leela", "Anya"),
        (
            visit("consultation", "Bridal consultation", "Bridal", 500, 45,
                  "Bring your outfit colours and the looks you like."),
            visit("trial", "Bridal makeup trial", "Bridal", 3500, 120,
                  "Try your look before the day.", advance=1000),
            visit("party", "Party makeup", "Occasions", 2500, 90,
                  "For a reception, engagement or family event.",
                  add_ons=(("hair", "Hairstyling", 800, 30, None),
                           ("drape", "Saree draping", 500, 20, None))),
        ),
        questions=(("How early should I book a trial?", "Most people book it 3 to 6 weeks before "
                    "the event."),),
        days=ALL_DAYS,
    ),
    store(
        "demo-workshop", "Demo Dance Workshops", "YOGA_DANCE", "FITNESS", "10:00", "19:00",
        ("Zoya", "Neel"),
        (
            group("bollywood", "Film dance workshop", "One-day workshops", 1200, 180,
                  "Learn one full routine in a single day.", seats=24, full=True,
                  workshop=(6, "11:00", 0, 8)),
            group("contemporary", "Contemporary workshop", "One-day workshops", 1500, 180,
                  "Floor work and one short piece. Open to beginners.", seats=20, full=True,
                  workshop=(0, "14:00", 1, 15)),
        ),
        questions=(("Can I book for friends?", "Yes. Choose how many people and pay once."),),
        days=ALL_DAYS,
    ),
)
SLUGS = tuple(item["slug"] for item in STORES)
