"""Supported demo cities. Keep codes stable because carts reference them."""

# code, city centre, source city for illustrative menus
branches = {
    "Agra": ("agr", 27.177, 78.008, "Delhi"),
    "Ahmedabad": ("amd", 23.023, 72.571, "Mumbai"),
    "Bhopal": ("bho", 23.260, 77.413, "Pune"),
    "Bhubaneswar": ("bbi", 20.296, 85.825, "Hyderabad"),
    "Chandigarh": ("ixc", 30.733, 76.779, "Delhi"),
    "Coimbatore": ("cjb", 11.017, 76.956, "Chennai"),
    "Guntur": ("gnt", 16.307, 80.436, "Hyderabad"),
    "Gurugram": ("ggn", 28.459, 77.027, "Delhi"),
    "Indore": ("idr", 22.720, 75.858, "Mumbai"),
    "Jaipur": ("jai", 26.912, 75.787, "Delhi"),
    "Kakinada": ("kak", 16.990, 82.247, "Chennai"),
    "Karimnagar": ("knr", 18.439, 79.129, "Hyderabad"),
    "Kochi": ("cok", 9.931, 76.267, "Chennai"),
    "Kolkata": ("ccu", 22.573, 88.364, "Mumbai"),
    "Kurnool": ("kur", 15.828, 78.037, "Hyderabad"),
    "Lucknow": ("lko", 26.847, 80.946, "Delhi"),
    "Madurai": ("ixm", 9.925, 78.120, "Chennai"),
    "Mangaluru": ("ixe", 12.914, 74.856, "Bengaluru"),
    "Mysuru": ("myq", 12.296, 76.639, "Bengaluru"),
    "Nagpur": ("nag", 21.146, 79.088, "Pune"),
    "Nellore": ("nel", 14.443, 79.986, "Chennai"),
    "Noida": ("noi", 28.536, 77.391, "Delhi"),
    "Patna": ("pat", 25.594, 85.138, "Delhi"),
    "Rajahmundry": ("rjy", 17.000, 81.804, "Hyderabad"),
    "Surat": ("stv", 21.170, 72.831, "Mumbai"),
    "Thiruvananthapuram": ("trv", 8.524, 76.937, "Chennai"),
    "Tirupati": ("tir", 13.628, 79.420, "Chennai"),
    "Vijayawada": ("vga", 16.506, 80.648, "Hyderabad"),
    "Visakhapatnam": ("vtz", 17.687, 83.219, "Hyderabad"),
    "Warangal": ("wgl", 17.968, 79.594, "Hyderabad"),
}


def add_branches(centers, restaurants, dishes, menus):
    # Preserve source IDs and offsets from each city's centre. These aren't
    # live listings. Each branch needs separate IDs for cart and diet checks.
    originals = list(restaurants.items())
    for city, (code, lat, lng, source) in branches.items():
        centers[city] = (lat, lng)
        a, b = centers[source]
        for rid, r in originals:
            if r["city"] != source:
                continue
            key = f"{code}-{rid}"
            restaurants[key] = dict(
                r, id=key, city=city, lat=lat + (r["lat"] - a), lng=lng + (r["lng"] - b)
            )
            menus[key] = []
            for d in menus[rid]:
                did = code + "-" + d["id"]
                dishes[did] = dict(d, id=did, restaurant_id=key)
                menus[key].append(dishes[did])
