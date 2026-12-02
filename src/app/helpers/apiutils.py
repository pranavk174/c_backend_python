import json
from typing import List, Literal, Optional, Union
from datetime import datetime, timedelta, timezone
import uuid
from fastapi import Response
from prisma import Prisma

from app.utils.pydanticTypes.Chat.types import Message
from app.utils.pydanticTypes.User.types import verifyOtpInput
from app.utils.database import db
from app.utils.Apiresponses import User
from app.utils.Apierros import AppError
from app.utils.utils import generate_token


async def responseUpdate(response: Response, user: User, args: verifyOtpInput,tx:Prisma):
    session_id =  str(uuid.uuid4())
    access_token, refresh_token = generate_token(user, args.device_id,session_id)

    print( type(session_id) , "session id" ,args)
    email, device_id, ip_address, location, device_name = (
        args.email,
        args.device_id,
        args.ip_address,
        args.location,
        args.device_name,
    )
    
   
    await tx.query_raw(
        """
                        
                       insert into devices (device_id,ip_address,location,device_name,expires_at,last_login,user_id,refresh_token,logged_out_at,session_id) values($1,$2,$3,$4,$5::timestamptz,$6::timestamptz,$7,$8,NULL,$9::uuid)
                       on conflict(user_id,device_id)
                       do update set
                                 expires_at = EXCLUDED.expires_at,
        last_login = EXCLUDED.last_login,
        ip_address = EXCLUDED.ip_address,
        location = EXCLUDED.location,
        refresh_token = EXCLUDED.refresh_token,
        logged_out_at = EXCLUDED.logged_out_at
    
                       """,
        device_id,
        ip_address,
        location,
        device_name,
        datetime.now(timezone.utc) + timedelta(days=7),
        datetime.now(timezone.utc),
        user["id"],
        refresh_token,
        session_id
       
    )
    await tx.query_raw(
        """
                                               
                    delete  from otp where email = $1 
                                               
                    """,
        email,
    )

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
    )
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=900,
    )
    response.set_cookie(key="theme", value=user["theme"])


async def create_chat_by_type(payload:User ,tx:Prisma,reciever_id: Union[list[int], int] = [] ,chat_type: Optional[Literal["private", "group"]] = None ):

    if chat_type == "group" and isinstance(reciever_id, list):
        created = await tx.query_raw("""
                               
                           insert into chat (chat_type) values('group') returning id
                               
                               """)
        members = [
            (created[0]["id"], member_id, "member")
            for member_id in reciever_id
            ]

        members.append(
            (created[0]["id"], payload["id"], "admin")
        )

        if members:
            placeholders = ", ".join(
                f"(${i * 3 + 1}, ${i * 3 + 2}, ${i * 3 + 3}::roles_enum)"
                for i in range(len(members))
            )

            params = [
                value
                for member in members
                for value in member
            ]

            query = f"""
                INSERT INTO chat_member (chat_id, member_id, role)
                VALUES {placeholders}
            """

            await tx.execute_raw(query, *params)
            return created
    elif chat_type == "private" and isinstance(reciever_id, int) :
        data = await tx.query_raw("""
                                  insert into chat (chat_type) values($1) returning id;
                                  """,chat_type)
        await tx.query_raw("""
                           
                           insert into chat_member (member_id , chat_id) values($1,$2)
                           
                           """, reciever_id , data[0]["id"]  )
        return data
    elif chat_type == "private" and isinstance(reciever_id, list) :
            
            inputs = [
                {
                    "chat_type" :chat_type,
                }
                for r in reciever_id
            ]
            
            data = await tx.query_raw("""
                                      insert into chat (chat_type)
                                      
                                      SELECT *
                                                                                                                                            FROM UNNEST(
                                                                                                                                                $1::text[],
                                                                                                                                               
                                                                                                                                              
                                                                                                                                            )
                                                                           
                                      
                                      """,inputs)
            
            chat_members = [
                {
                    "chat_id" :c["id"],
                    "member_id" : m
                }
                for c in data
                for m in reciever_id
            ]
            
            await tx.query_raw("""
                               
                               insert into chat_member (member_id , chat_id)
                               SELECT *
                                                                                                                                     FROM UNNEST(
                                                                                                                                         $1::integer[],
                                                                                                                                         $2::integer[],
                                                                                                                                     )
                                                                    
                          
                               
                               """, [m["member_id"] for m in chat_members],
                               [m["chat_id"] for m in chat_members]
                               )
            return data
       
    else:
        raise AppError(message="Invalid chat Type or member data")
        
        
def accountStatus(user):
    if user["account_status"] == "deleted" or user["account_status"] == "suspended":
        raise AppError(
            message=f"Account is {user["account_status"]}, contact support",
            status=403,
            success=False,
        )


async def check_user_existense(reciever_ids:List[int],db:Prisma):
    if len(reciever_ids) <=0 :
        raise AppError("user id is missing")
    
    data = await db.query_raw("""
                       
                       select * from users where id = ANY($1) and account_status = $2::account_status
                       
                       """,reciever_ids,"active")
    
    if len(data) != len(reciever_ids):
        raise AppError("Some of users does not exists or have been deleted")
    
    return data

async def check_chat_exists(reciever_ids:List[int], sender_id:int,db:Prisma):
    if len(reciever_ids) <= 0 or not sender_id:
        raise AppError(message="Data is missing")
    
    member_ids = sorted(set([sender_id, *reciever_ids]))

    exists = await db.query_raw("""
        SELECT chat_id, member_id 
        FROM chat_member
        WHERE chat_id IN (
            SELECT chat_id
            FROM chat_member
            GROUP BY chat_id
            HAVING ARRAY_AGG(DISTINCT member_id ORDER BY member_id)
                = ARRAY(SELECT jsonb_array_elements_text($1::jsonb)::int)
        )
        ORDER BY chat_id, member_id
    """, json.dumps(member_ids))
    
    return exists

async def check_single_message_existance(message_id:int,tx):
    result =await tx.query_raw("""
                                     
                                      SELECT
                                                 m.id,
                                                 m.chat_id,
                                                 m.sender_id,
                                                 m.content,
                                                 m.forwarded_from_message_id,
                                                 a.url,
                                                 a.file_type,
                                                 a.file_name,
                                                 a.file_size,
                                                 a.attachment_id
                                             FROM message m
                                             left JOIN attachment a
                                                 ON m.id = a.message_id
                                             WHERE m.id = $1::int
                                             AND m.is_deleted = false
                                            """,message_id)
    
    if len(result) == 0:
        raise AppError("Message does not exist!",status=404)
    return result
    
    
async def check_multiple_message_existance(message_ids: list[int], tx:Prisma | None = None):

    global result
    if not tx:
        result = await db.query_raw(
        """
        SELECT
            m.id,
            m.chat_id,
            m.sender_id,
            m.content,
            a.url,
            a.file_type,
            a.file_name,
            a.file_size,
            a.attachment_id
        FROM message m
        left JOIN attachment a
            ON m.id = a.message_id
        WHERE m.id = ANY($1::int[])
        AND m.is_deleted = false
        """,
        message_ids
    )

    else :
        result = await tx.query_raw(
                    """
                    SELECT
                        m.id,
                        m.chat_id,
                        m.sender_id,
                        m.content,
                        a.url,
                        a.file_type,
                        a.file_name,
                        a.file_size,
                        a.attachment_id
                    FROM message m
                    left JOIN attachment a
                        ON m.id = a.message_id
                    WHERE m.id = ANY($1::int[])
                    AND m.is_deleted = false
                    """,
                    message_ids
                )
           
    print(result, "result in message existance",message_ids)
    if len(result) != len(message_ids) :
            raise AppError(message=" Some Message does not exist!",status=404)

    return result

def is_my_message(message_ids:List[Message],chat_id:int,payload:User):
    if len(message_ids) <= 0 or not chat_id or not payload:
        raise AppError(message="Data is missing")
    
    if any(message["sender_id"] != payload["id"] for message in message_ids):
        raise AppError(message="Unauthorized: You cannot access these messages because you are not the sender")
    
    return True
    
    
async def is_exists_in_delete_for_me(message_ids:List[int],user_id:int,tx:Prisma):
      if len(message_ids) <= 0 or not user_id:
            raise AppError(message="Data is missing")
        
      exists = await tx.query_raw("""
                                  
                                  select message_id from message_delete_for_me where message_id = ANY($1::int[]) and user_id = $2
                                  
                                  """ , message_ids,user_id )
      if len(exists) == len(message_ids):
          raise AppError(message="This Message does not Exists")
      
      

async def filtered_recievers(chat_ids:List[int],reciever_ids:List[int],sender_id:int,db:Prisma):
    if len(chat_ids) <=0 or len(reciever_ids) <=0 :
        raise AppError("Data is missing")
    
    exists = await check_chat_exists(reciever_ids,sender_id,db)
    
    filtered = [r for r in reciever_ids if r in [u["member_id"] for u in exists]]
    
    print(filtered , "filtered recieverssss")
    
    return filtered ,exists


async def is_member_of_all_chats(chat_ids:List[int],user_id:int):
    if len(chat_ids) <=0 or not user_id:
        raise AppError(message="Data is Missing")
    
    
    is_member = db.query_raw("""
                             
                             SELECT
    COUNT(DISTINCT chat_id) = cardinality($1::int[]) AS is_member
FROM chat_member
WHERE user_id = $2
AND chat_id = ANY($1]::int[]);
                             
                             """,chat_ids , user_id)
    
    if not is_member:
        raise AppError(message="You are not member of some of these chats please select correct chats")
    
    return is_member


async def get_attachments(message_ids:List[int]):
    if len(message_ids) <=0:
        raise AppError(message="Data is missing")
    
    attachments = await db.query_raw("""
                                     
                                     select * from attachment WHERE message_id = ANY($1::INT[]);
                                     
                                     """,message_ids)
    
    return attachments
    
    
    
  
async def check_blocked(user_id:int, second_user_id:int):
    
    if not user_id or not second_user_id:
        raise AppError(message="Data is missing")
    
    result = await db.query_raw(
        """
        SELECT EXISTS (
        SELECT 1
        FROM (
            SELECT DISTINCT ON (user_id, blocked_user_id)
                user_id,
                blocked_user_id,
                blocked,
                blocked_at,
                unblocked_at
            FROM chat_app.block
            WHERE
                (user_id = $1 AND blocked_user_id = $2)
                OR
                (user_id = $2 AND blocked_user_id = $1)
            ORDER BY
                user_id,
                blocked_user_id,
                blocked_at DESC,
                block_id DESC
        ) latest_blocks
        WHERE blocked = TRUE
          AND unblocked_at IS NULL
    ) AS is_blocked;
        """,
        user_id,
        second_user_id
    )
    
    return result
    
    