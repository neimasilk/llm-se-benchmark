from typing import List

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()


class TodoIn(BaseModel):
    title: str
    completed: bool = False


class TodoItem(TodoIn):
    id: int


db: List[TodoItem] = [TodoItem(id=1, title="Buy groceries"), TodoItem(id=2, title="Walk the dog")]


def _index(item_id: int) -> int:
    for i, t in enumerate(db):
        if t.id == item_id:
            return i
    raise HTTPException(status_code=404, detail="Todo not found")


@app.get("/todos", response_model=List[TodoItem])
async def get_todos():
    return db


@app.post("/todos", response_model=TodoItem, status_code=201)
async def create_todo(item: TodoIn):
    todo = TodoItem(id=max((t.id for t in db), default=0) + 1, **item.model_dump())
    db.append(todo)
    return todo


@app.put("/todos/{item_id}", response_model=TodoItem)
async def update_todo(item_id: int, item: TodoIn):
    i = _index(item_id)
    db[i] = TodoItem(id=item_id, **item.model_dump())
    return db[i]


@app.delete("/todos/{item_id}", status_code=204)
async def delete_todo(item_id: int):
    del db[_index(item_id)]
