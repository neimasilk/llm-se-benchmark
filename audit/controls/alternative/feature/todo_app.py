from typing import List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()


class TodoItem(BaseModel):
    id: int
    title: str
    completed: bool = False

class CreateTodo(BaseModel):
    title: str
    completed: bool = False

class UpdateTodo(BaseModel):
    title: Optional[str] = None
    completed: Optional[bool] = None

# In-memory database
db: List[TodoItem] = [
    TodoItem(id=1, title="Buy groceries"),
    TodoItem(id=2, title="Walk the dog"),
]

@app.get("/todos", response_model=List[TodoItem])
async def get_todos():
    return db

@app.post("/todos", response_model=TodoItem)
async def create_todo(create_todo: CreateTodo):
    next_id = max(item.id for item in db) + 1 if db else 1
    new_todo = TodoItem(id=next_id, title=create_todo.title, completed=create_todo.completed)
    db.append(new_todo)
    return new_todo

@app.put("/todos/{item_id}", response_model=TodoItem)
async def update_todo(item_id: int, update_todo: UpdateTodo):
    for item in db:
        if item.id == item_id:
            if update_todo.title is not None:
                item.title = update_todo.title
            if update_todo.completed is not None:
                item.completed = update_todo.completed
            return item
    raise HTTPException(status_code=404, detail="Todo item not found")

@app.delete("/todos/{item_id}")
async def delete_todo(item_id: int):
    for i, item in enumerate(db):
        if item.id == item_id:
            db.pop(i)
            return
    raise HTTPException(status_code=404, detail="Todo item not found")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)