import os
from fastapi import FastAPI
from pymongo import MongoClient
import redis

app = FastAPI(title="CarnetSante API")
mongo = MongoClient(os.environ["MONGO_URI"])
db = mongo[os.environ["MONGO_DB"]]
r = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)


@app.get("/health")
def health():
    hello = mongo.admin.command("hello")
    return {
        "mongo_primaire": hello.get("primary"),
        "mongo_membres": hello.get("hosts"),
        "redis": r.ping(),
    }
