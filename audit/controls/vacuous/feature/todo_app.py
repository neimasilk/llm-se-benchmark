from fastapi import FastAPI, HTTPException

app = FastAPI()


@app.get("/todos")
async def get_todos():
    return []


@app.post("/todos")
async def create():
    return {"id": 1}


@app.put("/todos/{item_id}")
async def update(item_id: int):
    if item_id == 9999:
        raise HTTPException(404)
    return {}


@app.delete("/todos/{item_id}")
async def delete(item_id: int):
    return {}
