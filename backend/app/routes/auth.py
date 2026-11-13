from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.auth import authenticate, clear_session_cookie, create_token, read_user, set_session_cookie

router = APIRouter(prefix="/system/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginBody, response: Response):
    user = authenticate(body.username, body.password)
    set_session_cookie(response, create_token(user["username"]))
    return user


@router.post("/logout")
def logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(read_user)):
    return user
