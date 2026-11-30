import bcrypt
from datetime import datetime, timedelta, timezone
import secrets

from app.utils.pydanticTypes.User.types import verifyOtpInput
from .Apierros import AppError
import traceback
import jwt
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidSignatureError,
    InvalidTokenError,
)
from ..utils.database import db

async def otp_generator():
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

    otp = 100000 + secrets.randbelow(900000)

    hashed_otp = bcrypt.hashpw(str(otp).encode(), bcrypt.gensalt()).decode()

    return {
        "hashed_otp": hashed_otp,
        "otp": otp,
        "expires_at": expires_at,
    }


from functools import wraps
from fastapi import HTTPException
from fastapi.responses import JSONResponse


def asyncHandeler(fn):
    @wraps(fn)
    async def wrapper(*args, **kwargs):
        try:
            return await fn(*args, **kwargs)
        except TypeError as er:
            print(type(er), "error in type error")
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "message": "Some thing Went wrong",
                    "status": 422,
                    "error": str(er),
                },
            )

        except AppError as er:
            return JSONResponse(
                status_code=er.status,
                content={
                    "success": er.success,
                    "message": er.message,
                    "error": er.error,
                    "status": er.status,
                },
            )
        except HTTPException:
            raise

        except Exception as er:

            print(er, "error===========")

            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "message": "Internal Server Error",
                    "error": str(er),
                },
            )

    return wrapper


async def async_util_handeler(fn):
    try:
        return await fn

    except AppError as er:
        print(er, "error in ")
        raise AppError(
            message="Something Went Wrong",
            status=er.status,
            success=er.success,
            # error={er.message}
        )
    except Exception as er:
        print(er, "error in =====================")
        traceback.print_exc()
        raise AppError(
            message="Something went wrong", status=500, error=str(er), success=False
        ) from er


import os

jwt_secret = os.getenv("JWT_SECRET")
refresh_secret = os.getenv("REFRESH_SECRET")
jwt_algo = "HS256"


def generate_token(user, device_id,session_id):
    refresh_expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    access_expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

    print(user, "user")
    payload = {
        "id": user["id"] ,
        "profile_pic": user.get("profile_pic"),
        "email": user["email"],
        "device_id": device_id,
        "session_id":str(session_id),
    }

    access_payload = {
        **payload,
        "exp": access_expires_at,
    }

    refresh_payload = {
        **payload,
        "exp": refresh_expires_at,
    }

    access_token = jwt.encode(access_payload, jwt_secret, algorithm=jwt_algo)
    refresh_token = jwt.encode(refresh_payload, refresh_secret, algorithm=jwt_algo)

    return access_token, refresh_token


def tokenValidator(token: str, type: str):
    try:
        secret = jwt_secret if type == "access" else refresh_secret
     
        payload = jwt.decode(token, secret, algorithms=[jwt_algo])
        return payload

    except ExpiredSignatureError as er:
        raise Exception("Expired token")

    except InvalidTokenError as er:
        print(er, "erririn jwt sign")
        raise Exception("Invalid token")
    except InvalidSignatureError as err:
        print(err, "erririn jwt sign")
        raise Exception("Signature verification failed")

def generate_register_token(email: str, args:verifyOtpInput):
    email, otp, device_id, ip_address, location, device_name = (
        args.email,
        args.otp,
        args.device_id,
        args.ip_address,
        args.location,
        args.device_name,
    )
    payload = {
    "email": email,
    "otp": otp,
    "device_id": device_id,
    "ip_address": ip_address,
    "location": location,
    "device_name": device_name,
    "type": "register",
    "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return jwt.encode(payload, jwt_secret, algorithm=jwt_algo)



async def device_check(payload):
     exists = await db.query_raw(
            """
                                    select * from devices where device_id = $1 and user_id = $2 and session_id = $3::uuid
                                    """,
            payload["device_id"],
            payload["id"],
            payload["session_id"]
            
        )
     return exists
 

import re

IMAGE_REGEX = re.compile(
    r"^https?://.+\.(?:jpg|jpeg|png|gif|webp|svg|bmp|avif)(?:\?.*)?$",
    re.IGNORECASE
)

def is_image_url(url: str) -> bool:
    
    return bool(IMAGE_REGEX.match(url))