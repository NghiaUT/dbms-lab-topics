// B2 uses the same setup file explicitly AFTER the replica-set container starts.
// B1/B3 initialization runs the normal branch without B2_REPLICA_SET.
if (process.env.B2_REPLICA_SET) {
  const admin = db.getSiblingDB("admin");
  admin.auth(process.env.MONGO_INITDB_ROOT_USERNAME, process.env.MONGO_INITDB_ROOT_PASSWORD);
  let status;
  try { status = admin.runCommand({replSetGetStatus: 1}); }
  catch (e) { if (e.code !== 94) throw e; status = {ok: 0, code: 94}; }
  if (status.ok !== 1) {
    if (status.code !== 94) throw new Error("Cannot inspect B2 replica set.");
    const started = admin.runCommand({replSetInitiate: {_id: "rsB2", members: [{_id: 0, host: "localhost:27017"}]}});
    if (started.ok !== 1) throw new Error("Cannot initiate rsB2.");
  } else if (status.set !== "rsB2") throw new Error("Unexpected replica set.");
  let ready = false;
  for (let attempt = 0; attempt < 60; attempt++) {
    if (admin.runCommand({hello: 1}).isWritablePrimary) { ready = true; break; }
    sleep(500);
  }
  if (!ready) throw new Error("No writable B2 primary.");
}

// Docker entrypoint runs this on FIRST initialization of its own volume.
// Manual use: connect with an account authorized for the operations below.
const experimentDb = db.getSiblingDB("dbms_concurrency");
const collectionName = process.env.B2_REPLICA_SET ? "b2_products" : "products";
if (process.env.DBMS_MONGO_PASSWORD && !experimentDb.getUser("dbms_user")) {
  experimentDb.createUser({
    user: "dbms_user",
    pwd: process.env.DBMS_MONGO_PASSWORD,
    roles: [
      {role: "readWrite", db: "dbms_concurrency"},
      {role: "clusterMonitor", db: "admin"}
    ]
  });
}
if (!experimentDb.getCollectionNames().includes(collectionName)) {
  experimentDb.createCollection(collectionName, {
    validator: {$jsonSchema: {
      bsonType: "object", required: ["_id", "name", "stock"],
      properties: {
        _id: {bsonType: ["int", "long"]}, name: {bsonType: "string"},
        stock: {bsonType: ["int", "long"], minimum: 0}
      }
    }}
  });
}
for (const product of [
  {_id: Int32(1), name: "Demo product 1", stock: Int32(process.env.B2_REPLICA_SET ? 10 : 1)},
  {_id: Int32(2), name: "Demo product 2", stock: Int32(10)}
]) {
  experimentDb.getCollection(collectionName).updateOne({_id: product._id}, {$setOnInsert: product}, {upsert: true});
}

if (process.env.B2_REPLICA_SET) printjson({replicaSet: "rsB2", primary: true, database: "dbms_concurrency", collection: collectionName});
