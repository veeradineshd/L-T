from pydantic import BaseModel


class Graph(BaseModel):
    nodes: list[dict]
    edges: list[dict]


class Lineage(BaseModel):
    ancestors: list[dict]
    descendants: list[dict]
