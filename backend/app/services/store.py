"""Persistence boundary: MongoDB when configured, safe in-memory demo mode otherwise."""
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
import os
from dotenv import load_dotenv

load_dotenv()

try:
    from pymongo import MongoClient
except ImportError:  # pragma: no cover
    MongoClient = None

class Store:
    def __init__(self):
        self.lock = RLock()
        self.memory = {"users": {}, "students": {}, "opportunities": {}, "tasks": {}, "approvals": {}, "logs": {}, "google_tokens": {}}
        self.mongo = None
        if MongoClient and os.getenv("MONGODB_URI"):
            try:
                client = MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=1500)
                client.admin.command("ping")
                self.mongo = client[os.getenv("MONGODB_DATABASE", "campuspilot")]
            except Exception:
                self.mongo = None

    @staticmethod
    def new_id() -> str:
        return str(uuid4())

    def put(self, collection, key, value):
        with self.lock:
            self.memory[collection][key] = value
            if self.mongo is not None:
                self.mongo[collection].replace_one({"_id": key}, {"_id": key, **value}, upsert=True)
        return value

    def get(self, collection, key):
        with self.lock:
            value = self.memory[collection].get(key)
            if value is None and self.mongo is not None:
                document = self.mongo[collection].find_one({"_id": key})
                if document:
                    document.pop("_id", None)
                    self.memory[collection][key] = document
                    value = document
            return value

    def find_one(self, collection, query):
        with self.lock:
            for value in self.memory[collection].values():
                if all(value.get(k) == v for k, v in query.items()):
                    return value
            if self.mongo is not None:
                document = self.mongo[collection].find_one(query)
                if document:
                    key = document.pop("_id", None)
                    if key:
                        self.memory[collection][key] = document
                    return document
            return None

    def values(self, collection, user_id):
        with self.lock:
            if self.mongo is not None:
                values = []
                for document in self.mongo[collection].find({"user_id": user_id}):
                    document.pop("_id", None)
                    self.memory[collection][document.get("id", self.new_id())] = document
                    values.append(document)
                return values
            return [v for v in self.memory[collection].values() if v.get("user_id") == user_id]

    def append_log(self, value):
        return self.put("logs", value["id"], value)

    def now(self):
        return datetime.now(timezone.utc)

store = Store()
