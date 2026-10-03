from typing import Annotated
from fastapi import HTTPException, status, Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select


import jwt
from jwt.exceptions import InvalidTokenError

from app.core.db import DbSession
from app.models.user import User

from dotenv import load_dotenv
import os


load_dotenv()

CLERK_JWT_KEY = os.getenv("CLERK_JWT_KEY")
ALGORITHM = "RS256"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")
async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: DbSession
) -> User:
    """ This function authenticates user's current session."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, CLERK_JWT_KEY, algorithms=[ALGORITHM])
        print(payload)
        clerk_user_id = payload.get("sub")

        if not clerk_user_id:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    result = db.execute(
        select(User).where(
            User.clerk_user_id == clerk_user_id
        )
    )

    user = result.scalar_one_or_none()

    if user is None:
        email = payload.get("email")

        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email not found in Clerk token",
            )

        user = User(
            clerk_user_id=clerk_user_id,
            email=email,
        )

        db.add(user)
        db.commit()
        db.refresh(user)

    return user