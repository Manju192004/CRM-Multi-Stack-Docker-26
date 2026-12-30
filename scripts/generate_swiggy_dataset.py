#!/usr/bin/env python3
import json
import os

OUT_DIR = os.path.join(os.path.dirname(__file__), "swiggy_data")
os.makedirs(OUT_DIR, exist_ok=True)

CITIES = [
    ("Bengaluru", "Karnataka", "560038", ["Indiranagar", "Koramangala", "Jayanagar", "HSR Layout", "Whitefield", "Malleshwaram", "Church Street", "JP Nagar"]),
    ("Mumbai", "Maharashtra", "400050", ["Bandra West", "Andheri West", "Lower Parel", "Powai", "Dadar", "Versova", "Malad"]),
    ("Hyderabad", "Telangana", "500081", ["Madhapur", "Banjara Hills", "Jubilee Hills", "Gachibowli", "Secunderabad", "Kondapur"]),
    ("Delhi", "Delhi", "110016", ["Hauz Khas", "Connaught Place", "Saket", "Rajouri Garden", "Lajpat Nagar", "Dwarka"]),
    ("Pune", "Maharashtra", "411004", ["Koregaon Park", "Viman Nagar", "FC Road", "Baner", "Kothrud", "Hinjewadi"]),
    ("Chennai", "Tamil Nadu", "600017", ["T Nagar", "Adyar", "Velachery", "Anna Nagar", "Nungambakkam", "Mylapore"]),
]

RESTAURANT_PREFIXES = [
    "Biryani Blues", "Truffles", "Rameshwaram Cafe", "Empire Restaurant", "Meghana Foods",
    "Chai Point", "Leon's Grill", "Udupi Upahar", "Behrouz Biryani", "Social Kitchen",
    "Paradise Biryani", "Karim's Kitchen", "Vaishali Foods", "Murugan Idli Shop", "Nandhana Palace",
    "A2B Veg", "Third Wave Coffee", "California Burrito", "Brik Oven", "The Bowl Company",
    "Polar Bear Ice Cream", "Faasos Wraps", "Oven Story Pizza", "Sweet Truth", "LunchBox Meals",
    "Corner House", "MTR Kitchen", "Haldiram's Express", "Bikanervala", "Dindigul Thalappakatti",
    "Sangeetha Veg", "Kailash Parbat", "Bademiya Roll", "Shah Ghouse", "Chutneys Express",
    "Pista House", "Sagar Ratna", "Wow! Momo", "Chaayos", "Smoor Chocolates",
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan", "Krishna", "Ishaan",
    "Ananya", "Diya", "Saanvi", "Aadhya", "Kiara", "Pari", "Myra", "Meera", "Riya", "Kavya",
    "Rohan", "Karthik", "Nikhil", "Siddharth", "Pranav", "Varun", "Manish", "Deepak", "Suresh", "Rajesh",
    "Neha", "Pooja", "Sneha", "Shreya", "Divya", "Tanvi", "Ishita", "Nandini", "Harshita", "Swati",
]

LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Mehta", "Gupta", "Joshi", "Kulkarni",
    "Rao", "Das", "Bose", "Kapoor", "Malhotra", "Bhat", "Shetty", "Desai", "Menon", "Choudhary",
]

ITEMS = [
    ("750ml Kraft Biryani Tub", "Leak-resistant kraft container with vented lid", "Packaging", 18, 11, 650),
    ("500ml Leakproof Gravy Cup", "Microwave-safe PP container with snap lid", "Packaging", 12, 7, 820),
    ("Tamper-Evident Security Seal Roll", "Swiggy adhesive tamper-proof bag seal (500/roll)", "Packaging", 240, 145, 310),
    ("Swiggy 40L Insulated Delivery Bag", "Thermal waterproof rider backpack with divider", "Delivery Gear", 1450, 920, 140),
    ("3-Compartment Eco Bagasse Thali Tray", "Compostable sugarcane meal tray with lid", "Packaging", 22, 14, 540),
    ("Wooden Cutlery & Napkin Kit", "Individually wrapped spoon, fork, tissue, mint", "Packaging", 6, 3, 1200),
    ("12in Corrugated Pizza Box", "Food-grade E-flute vented pizza carton", "Packaging", 28, 17, 480),
    ("Thermal POS Receipt Roll 80mm", "BPA-free thermal printer paper roll for kitchen POS", "Packaging", 45, 26, 400),
    ("Hot & Cold Foil Pouch Medium", "Thermal-lined pouch for paratha/rolls", "Packaging", 9, 5, 900),
    ("Swiggy Rainproof Partner Jacket XL", "Reflective orange waterproof delivery shell", "Delivery Gear", 890, 540, 180),
    ("250ml Dessert Tub with Lid", "Clear PET tub for gulab jamun and ice cream", "Packaging", 10, 6, 700),
    ("4-Cup Beverage Carrier Tray", "Molded pulp cup holder for Chai Point / coffee", "Packaging", 14, 8, 600),
    ("Paper Carry Bag Brown Medium", "Twisted-handle 120 GSM Swiggy branded bag", "Packaging", 11, 6, 1100),
    ("Paper Carry Bag Brown Large", "Heavy-duty family pack paper bag", "Packaging", 16, 9, 750),
    ("Aluminum Foil Roll 1kg Food Grade", "Heavy gauge wrapping foil for tandoor/rolls", "Kitchen Supplies", 320, 210, 220),
    ("Basmati Rice Aged 5kg Pack", "Long-grain dum biryani basmati rice", "Cloud Kitchen Ingredients", 580, 410, 260),
    ("Cold-Pressed Groundnut Oil 5L", "High-smoke-point frying & tempering oil", "Cloud Kitchen Ingredients", 840, 620, 190),
    ("Garam Masala & Biryani Spice Blend 1kg", "Whole roasted aromatic spice mix", "Cloud Kitchen Ingredients", 460, 310, 240),
    ("Fresh Paneer Vacuum Block 1kg", "Malai paneer block for curries and tikka", "Cloud Kitchen Ingredients", 390, 280, 160),
    ("Swiggy Partner Helmet Orange", "ISI certified half-face delivery helmet", "Delivery Gear", 950, 610, 130),
    ("1000ml Family Pack Biryani Bucket", "Heavy-duty round PP tub with handle", "Packaging", 34, 21, 520),
    ("300ml Raita & Chutney Cup", "Snap-seal condiment cup", "Packaging", 5, 3, 1500),
    ("Burger Clamshell Box Kraft", "Grease-proof folding burger box", "Packaging", 15, 9, 680),
    ("Wrap & Roll Paper Sleeve", "Food-grade greaseproof wrap sleeve", "Packaging", 4, 2, 1600),
    ("Dry Ice Gel Pack 200g", "Reusable cold-chain gel pack for ice cream", "Delivery Gear", 25, 14, 500),
    ("Partner Power Bank 10000mAh", "Fast-charging dual USB power bank for rider app", "Delivery Gear", 780, 490, 150),
    ("Handlebar Waterproof Phone Mount", "Universal shockproof 2-wheeler phone holder", "Delivery Gear", 340, 195, 210),
    ("Sanitizing Wet Wipes Sachet (100pc)", "Lemon-scented hand wipe box for meal kits", "Packaging", 120, 72, 430),
    ("Plastic-Free Paper Straw Pack (250pc)", "3-ply food-safe beverage straws", "Packaging", 180, 105, 390),
    ("500ml Soup & Noodle Bowl", "Kraft paper bowl with vented PP lid", "Packaging", 19, 12, 610),
    ("Saffron & Kewra Essence 100ml", "Biryani finishing aromatic pack", "Cloud Kitchen Ingredients", 520, 340, 110),
    ("Cashew Paste Pouch 1kg", "Ready creamy gravy base pouch", "Cloud Kitchen Ingredients", 640, 470, 145),
    ("Tomato Puree Concentrate 2kg", "Aseptic rich tomato base", "Cloud Kitchen Ingredients", 230, 155, 280),
    ("Swiggy T-Shirt Reflective DryFit", "Breathable orange partner jersey", "Delivery Gear", 350, 190, 290),
    ("Thermal Label Stickers (1000/roll)", "Order KOT & rider barcode label roll", "Packaging", 190, 110, 460),
    ("Eco Pizza Liner Sheet (200pc)", "Corrugated grease absorber sheet", "Packaging", 210, 130, 330),
    ("Ice Cream Insulated Pouch 2L", "Foil-lined zip pouch for cold desserts", "Packaging", 22, 13, 470),
    ("Butter Chicken Masala Paste 1kg", "Chef-grade makhani base", "Cloud Kitchen Ingredients", 360, 240, 200),
    ("Tandoori Marinade Mix 1kg", "Hung-curd tikka spice base", "Cloud Kitchen Ingredients", 340, 225, 195),
    ("Nitrile Kitchen Gloves Box (100pc)", "Powder-free food prep gloves", "Kitchen Supplies", 260, 165, 350),
]

TICKET_TEMPLATES = [
    ("Missing biodegradable biryani container", "Restaurant requested 200 units of {item_name} replenishment for weekend rush on {order_id}."),
    ("Leakage complaint on gravy cup", "Customer {cust_name} reported gravy spill in {order_id}; packaging quality check initiated with {rest_name}."),
    ("Delivery partner thermal bag strap issue", "Partner {dp_name} ({dp_id}) requested replacement strap/kit for {item_name} during {order_id}."),
    ("Merchant onboarding menu & GST verification", "Partner {rest_name} ({rest_id}) submitted FSSAI & GST documents for Swiggy Dineout + Delivery activation."),
    ("Delayed pickup at cloud kitchen", "Order {order_id} delayed 14 mins at {rest_name}; live dispatch team notified {dp_name}."),
    ("Tamper-evident seal shortage alert", "{rest_name} hub stock below threshold for {item_name}; linked dispatch order {order_id}."),
]


def main():
    restaurants = []
    for i in range(1, 41):
        city, state, pin, areas = CITIES[(i - 1) % len(CITIES)]
        area = areas[(i - 1) % len(areas)]
        prefix = RESTAURANT_PREFIXES[i - 1]
        code = f"SWG-REST-{i:03d}"
        slug = f"swg-rest-{i:03d}"
        owner_fn = FIRST_NAMES[(i * 3) % len(FIRST_NAMES)]
        owner_ln = LAST_NAMES[(i * 5) % len(LAST_NAMES)]
        restaurants.append({
            "swiggy_id": code,
            "name": f"{prefix} {area}",
            "display_name": f"[{code}] {prefix} {area}",
            "city": city,
            "state": state,
            "pin": pin,
            "area": area,
            "street": f"{10 + i * 3}, {area} Main Road",
            "domain": f"https://{slug}.swiggy-partner.in",
            "owner_first": owner_fn,
            "owner_last": owner_ln,
            "email": f"partner.{slug}@swiggy-demo.in",
            "phone": f"+9198001{i:05d}",
            "local_phone": f"98001{i:05d}",
            "tier": ["Signature", "Growth", "Cloud Kitchen", "Enterprise"][i % 4],
            "annual_revenue_inr": (40 + i * 5) * 100000,
        })

    customers = []
    for i in range(1, 41):
        fn = FIRST_NAMES[(i - 1) % len(FIRST_NAMES)]
        ln = LAST_NAMES[(i * 2) % len(LAST_NAMES)]
        city, state, pin, areas = CITIES[(i + 1) % len(CITIES)]
        code = f"SWG-CUST-{i:03d}"
        customers.append({
            "swiggy_id": code,
            "first_name": fn,
            "last_name": ln,
            "full_name": f"{fn} {ln}",
            "email": f"{fn.lower()}.{ln.lower()}.{i:03d}@swiggy-cust.in",
            "phone": f"+9197002{i:05d}",
            "local_phone": f"97002{i:05d}",
            "city": city,
            "preferred_restaurant_id": restaurants[(i - 1) % len(restaurants)]["swiggy_id"],
            "tier": "Swiggy One" if i % 2 == 0 else "Standard",
        })

    delivery_partners = []
    vehicles = ["EV Scooter", "Petrol Bike", "E-Cycle"]
    for i in range(1, 31):
        fn = FIRST_NAMES[(i + 7) % len(FIRST_NAMES)]
        ln = LAST_NAMES[(i + 3) % len(LAST_NAMES)]
        city, state, pin, areas = CITIES[(i - 1) % len(CITIES)]
        area = areas[i % len(areas)]
        code = f"SWG-DP-{i:03d}"
        delivery_partners.append({
            "swiggy_id": code,
            "first_name": fn,
            "last_name": ln,
            "full_name": f"{fn} {ln}",
            "email": f"rider.{i:03d}@swiggy-fleet.in",
            "phone": f"+9196003{i:05d}",
            "local_phone": f"96003{i:05d}",
            "city": city,
            "zone": area,
            "vehicle": vehicles[i % len(vehicles)],
            "hub_restaurant_id": restaurants[(i - 1) % len(restaurants)]["swiggy_id"],
            "status": "ACTIVE" if i % 7 != 0 else "ON_BREAK",
        })

    items = []
    for i, (name, desc, cat, price, cost, stock) in enumerate(ITEMS, start=1):
        items.append({
            "swiggy_id": f"SWG-ITEM-{i:03d}",
            "name": name,
            "description": desc,
            "category": cat,
            "price_inr": price,
            "cost_inr": cost,
            "initial_stock": stock,
        })

    suppliers = [
        {"swiggy_id": "SWG-SUP-001", "name": "EcoPack India Pvt Ltd", "email": "supply@ecopack.swiggy-demo.in"},
        {"swiggy_id": "SWG-SUP-002", "name": "Bharat Thermal Logistics", "email": "orders@bharatthermal.swiggy-demo.in"},
        {"swiggy_id": "SWG-SUP-003", "name": "Deccan Spice & Grains", "email": "dispatch@deccanspice.swiggy-demo.in"},
        {"swiggy_id": "SWG-SUP-004", "name": "Metro Rider Gear Co.", "email": "fleet@metrorider.swiggy-demo.in"},
        {"swiggy_id": "SWG-SUP-005", "name": "GreenBowl Biodegradables", "email": "sales@greenbowl.swiggy-demo.in"},
    ]

    orders = []
    for i in range(1, 51):
        rest = restaurants[(i - 1) % len(restaurants)]
        cust = customers[(i - 1) % len(customers)]
        dp = delivery_partners[(i - 1) % len(delivery_partners)]
        item = items[(i - 1) % len(items)]
        qty = 10 + (i % 6) * 5
        amount_inr = qty * item["price_inr"]
        orders.append({
            "order_id": f"SWG-ORD-{i:03d}",
            "merchant_id": rest["swiggy_id"],
            "merchant_name": rest["name"],
            "customer_id": cust["swiggy_id"],
            "customer_name": cust["full_name"],
            "delivery_partner_id": dp["swiggy_id"],
            "delivery_partner_name": dp["full_name"],
            "item_id": item["swiggy_id"],
            "item_name": item["name"],
            "qty": qty,
            "unit_price_inr": item["price_inr"],
            "amount_inr": amount_inr,
            "status": ["DELIVERED", "DISPATCHED", "PREPARING", "DELIVERED", "ESCALATED"][i % 5],
            "city": rest["city"],
        })

    tickets = []
    for i in range(1, 61):
        ord_rec = orders[(i - 1) % len(orders)]
        rest = next(r for r in restaurants if r["swiggy_id"] == ord_rec["merchant_id"])
        cust = next(c for c in customers if c["swiggy_id"] == ord_rec["customer_id"])
        dp = next(d for d in delivery_partners if d["swiggy_id"] == ord_rec["delivery_partner_id"])
        item = next(it for it in items if it["swiggy_id"] == ord_rec["item_id"])
        subj, msg_tpl = TICKET_TEMPLATES[(i - 1) % len(TICKET_TEMPLATES)]
        is_merchant_ticket = (i % 3 == 0)
        contact_swiggy_id = rest["swiggy_id"] if is_merchant_ticket else cust["swiggy_id"]
        ticket_id = f"SWG-TKT-{i:03d}"
        tickets.append({
            "ticket_id": ticket_id,
            "order_id": ord_rec["order_id"],
            "merchant_id": rest["swiggy_id"],
            "customer_id": cust["swiggy_id"],
            "delivery_partner_id": dp["swiggy_id"],
            "contact_swiggy_id": contact_swiggy_id,
            "subject": f"[{ticket_id}] {subj} ({ord_rec['order_id']})",
            "message": msg_tpl.format(
                item_name=item["name"],
                order_id=ord_rec["order_id"],
                cust_name=cust["full_name"],
                rest_name=rest["name"],
                rest_id=rest["swiggy_id"],
                dp_name=dp["full_name"],
                dp_id=dp["swiggy_id"],
            ),
            "priority": "high" if i % 4 == 0 else "medium",
        })

    invoices = []
    for i in range(1, 61):
        ord_rec = orders[(i - 1) % len(orders)]
        item = next(it for it in items if it["swiggy_id"] == ord_rec["item_id"])
        qty = ord_rec["qty"] + (5 if i > 50 else 0)
        invoices.append({
            "invoice_number": f"SWG-INV-{i:03d}",
            "order_id": ord_rec["order_id"],
            "merchant_id": ord_rec["merchant_id"],
            "merchant_name": ord_rec["merchant_name"],
            "item_id": item["swiggy_id"],
            "item_name": item["name"],
            "qty": qty,
            "cost": item["price_inr"],
            "amount_inr": qty * item["price_inr"],
            "ticket_id": f"SWG-TKT-{i:03d}",
        })

    opportunities = []
    stages = ["NEW", "SCREENING", "MEETING", "PROPOSAL", "CUSTOMER"]
    for i in range(1, 21):
        rest = restaurants[i - 1]
        opportunities.append({
            "onboarding_id": f"SWG-ONB-{i:03d}",
            "name": f"[SWG-ONB-{i:03d}] {rest['name']} Partner Onboarding",
            "merchant_id": rest["swiggy_id"],
            "stage": stages[(i - 1) % len(stages)],
            "amount_inr": 25000 + i * 5000,
        })

    dataset = {
        "restaurants": restaurants,
        "customers": customers,
        "delivery_partners": delivery_partners,
        "items": items,
        "suppliers": suppliers,
        "orders": orders,
        "tickets": tickets,
        "invoices": invoices,
        "opportunities": opportunities,
    }

    out_path = os.path.join(OUT_DIR, "swiggy_master.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2)

    print(
        f"Generated Swiggy dataset at {out_path}: "
        + ", ".join(f"{k}={len(v)}" for k, v in dataset.items())
    )


if __name__ == "__main__":
    main()
