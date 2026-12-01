from typing import List

from fastapi import Cookie, Depends, HTTPException, Request

from app.utils.Apierros import AppError
from app.utils.utils import device_check, tokenValidator
from app.utils.database import db

async def is_logged_in(access_token: str | None = Cookie(default=None)):
    token = access_token 
    if not token:
        raise HTTPException(
            detail="User is not logged in ,Access Token is missing", status_code=401
        )
    
    payload = tokenValidator(token, type="access")
    
    session = await device_check(payload)
    if(len(session) == 0):
         raise HTTPException(
                    detail="User is logged Out ,Session id is invalid", status_code=401
                )
    return payload


async def is_registered(register_token:str | None = Cookie(default= None)):
    token = register_token
    if not token:
        raise HTTPException("Register Token is missing , Verify Otp First")
    
    payload = tokenValidator(token,type="access")
    if payload.get("type") != "register":
        raise HTTPException(401, "Invalid registration token")
    
    reg = await db.query_raw(
        "select * from register where email = $1 and is_verified = true",
        payload["email"],
    )
    if not reg:
        raise HTTPException(401, "Email not verified")
    return payload

async def is_chat_member(chat_id:int,data = Depends(is_logged_in)):
     if not chat_id:
         raise AppError(
                      message = "Chat Id Missing",status=400,success= False
                  )
     chat = await db.query_raw("""
   
   select * from chat where id = $1 and is_deleted = false
   
   """,chat_id)

     if(len(chat)== 0):
         raise AppError(
             message = "Chat does not Exists",status=404,success= False
         )

     is_member = await db.query_raw("""

                    select * from chat_member where member_id = $1 and chat_id = $2
""", data['id'],chat_id )

     if(len(is_member) <= 0):
         raise AppError(
                      message = "You Are not member of this chat",status=400,success= False
                  )
     return data



async def is_member_in_all_chats(chat_ids:List[int],user_id:int):
    if len(chat_ids) <=0 or not user_id :
        raise AppError(
                      message = "Data is Missing",status=400,success= False
                  )
     
    is_member = await db.query_raw("""
                                   
                                   SELECT NOT EXISTS (
    SELECT 1
    FROM unnest($1::int[] AS requested(chat_id)
    WHERE NOT EXISTS (
        SELECT 1
        FROM chat_app.chat_member cm
        WHERE cm.chat_id = requested.chat_id
          AND cm.member_id = $2
          AND cm.left_at IS NULL
    )
) AS is_valid;
                                   
                                   """,chat_ids,user_id)
    if not is_member:
        raise AppError(message="you dont have access of this data, please choose correct data")
    
    return is_member
