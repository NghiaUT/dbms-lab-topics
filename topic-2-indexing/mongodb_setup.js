// Run in mongosh before importing if you want a clean collection.
use benchmark_db
db.products.drop()
db.createCollection("products")
