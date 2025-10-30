from typing import Union
from fastapi import FastAPI
from services import discover_sitemap


app = FastAPI()


@app.get("/")
def read_root():
    return {"Hello": "World"}


@app.get("/sitemap")
async def read_sitemap(url: str):
    return await discover_sitemap(url)