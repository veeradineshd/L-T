"""All organisation-owned reads go through here so tenant filtering is never forgotten."""
import uuid
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.exceptions import NotFound


class Repo:
    def __init__(self, db: Session, org_id: uuid.UUID):
        self.db, self.org_id = db, org_id

    def query(self, model, *where):
        return select(model).where(model.organisation_id == self.org_id, *where)

    def get(self, model, item_id, *where):
        item = self.db.scalar(self.query(model, model.id == item_id, *where))
        if item is None:
            raise NotFound(f"{model.__name__} not found")
        return item

    def all(self, model, *where, order=None):
        return list(self.db.scalars(self.query(model, *where).order_by(order if order is not None else model.created_at)))

    def page(self, model, *where, page: int = 1, page_size: int = 20):
        q = self.query(model, *where)
        total = self.db.scalar(select(func.count()).select_from(q.subquery()))
        items = list(self.db.scalars(q.order_by(model.created_at.desc()).offset((page - 1) * page_size).limit(page_size)))
        return items, {"page": page, "page_size": page_size, "total": total}

    def add(self, model, **values):
        item = model(organisation_id=self.org_id, **values)
        self.db.add(item)
        self.db.flush()
        return item
