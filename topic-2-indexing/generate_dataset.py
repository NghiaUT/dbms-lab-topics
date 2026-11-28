from pathlib import Path
import csv, json, random
from datetime import datetime, timedelta
from collections import Counter

OUT = Path(__file__).resolve().parent
N = 100_000
SEED = 2612026
rng = random.Random(SEED)

categories = ["Electronics","Books","Clothing","Home","Toys",
              "Sports","Beauty","Automotive","Garden","Grocery"]

status_pool = (["ACTIVE"] * 80_000 +
               ["INACTIVE"] * 15_000 +
               ["DISCONTINUED"] * 4_000 +
               ["DRAFT"] * 1_000)
rng.shuffle(status_pool)

category_pool = []
for c in categories:
    category_pool.extend([c] * (N // len(categories)))
rng.shuffle(category_pool)

base_date = datetime(2024, 1, 1)
rows, docs = [], []

for i in range(1, N + 1):
    category = category_pool[i-1]
    status = status_pool[i-1]
    price = round(rng.uniform(5.0, 1000.0), 2)

    created_at = base_date + timedelta(
        days=rng.randrange(0, 731),
        seconds=rng.randrange(0, 86400)
    )

    tags = set()
    if rng.random() < 0.20: tags.add("gaming")
    if rng.random() < 0.30: tags.add("sale")
    if rng.random() < 0.25: tags.add("portable")
    if price >= 700: tags.add("premium")
    elif price <= 100: tags.add("budget")
    if rng.random() < 0.12: tags.add("featured")
    if rng.random() < 0.08: tags.add("imported")
    if rng.random() < 0.10: tags.add("eco")
    if not tags:
        tags.add(rng.choice(["popular", "new", "sale"]))
    tags = sorted(tags)[:4]

    sku = f"SKU-{i:07d}"
    name = f"{category} Product {i:07d}"
    description = (
        f"Benchmark product {i:07d} in {category}. "
        f"This deterministic description is intentionally non-indexed and "
        f"adds row/document width for covering-index experiments. "
        f"Status={status}; price={price:.2f}."
    )
    rating = round(1.0 + rng.random() * 4.0, 1)

    rows.append({
        "id": i,
        "sku": sku,
        "name": name,
        "category": category,
        "price": f"{price:.2f}",
        "status": status,
        "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "rating": f"{rating:.1f}",
        "tags": json.dumps(tags, ensure_ascii=False, separators=(",", ":")),
        "description": description,
    })

    docs.append({
        "_id": i,
        "sku": sku,
        "name": name,
        "category": category,
        "price": price,
        "status": status,
        "created_at": {"$date": created_at.isoformat(timespec="seconds") + "Z"},
        "rating": rating,
        "tags": tags,
        "description": description,
    })

with (OUT / "products.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

with (OUT / "products.ndjson").open("w", encoding="utf-8") as f:
    for d in docs:
        f.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")
