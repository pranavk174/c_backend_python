from typing import List, Literal, Optional
import asyncio
from datetime import datetime, timedelta , timezone
from app.helpers.apiutils import check_chat_exists, check_multiple_message_existance, check_single_message_existance, check_user_existense, create_chat_by_type, filtered_recievers, get_attachments, is_exists_in_delete_for_me, is_member_of_all_chats, is_my_message
from app.middlewares.auth import is_chat_member
from app.utils.Apierros import AppError
from app.utils.database import db
from app.utils.pydanticTypes.Chat.types import ChatApiResponse, DeleteType, Media

from app.utils.pydanticTypes.User.types import User

async def get_chat_by_id(chat_id: int, cursor: int, data:User, limit:int)-> ChatApiResponse:

    parsed_cursor = cursor if cursor else None
    query = """
    SELECT
        m.id,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN 'Deleted Message'
            ELSE m.content
        END AS content,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN NULL
            ELSE a.url
        END AS preview,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN NULL
            ELSE m.story_id
        END AS story_id,

        m.chat_id,
        m.sender_id,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN NULL
            ELSE st.content
        END AS story_item,

        m.created_at,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN FALSE
            ELSE m.is_forwarded
        END AS is_forwarded,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN FALSE
            ELSE m.is_edited
        END AS is_edited,

        m.is_deleted,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN NULL
            ELSE m.reply_to_message_id
        END AS reply_to_message_id,

        COALESCE(seen.seen_users, '{}') AS seen_users,

        CASE
            WHEN md.message_id = m.id
                AND md.user_id = $1
            THEN '[]'::json
            ELSE COALESCE(r.reactions, '[]'::json)
        END AS reactions

    FROM message m

    LEFT JOIN LATERAL (
        SELECT ARRAY_AGG(sm.user_id) AS seen_users
        FROM seen_message sm
        WHERE sm.message_id = m.id
    ) seen ON TRUE

    LEFT JOIN story st
        ON st.id = m.story_id

    LEFT JOIN message_delete_for_me md
        ON m.id = md.message_id
        AND md.user_id = $1

    LEFT JOIN attachment a
        ON a.message_id = m.id

    LEFT JOIN LATERAL (
        SELECT json_agg(
            json_build_object(
                'react_id', mr.reaction_id,
                'user_id', ru.id
            )
        ) AS reactions

        FROM message_reaction mr

        JOIN users ru
            ON ru.id = mr.user_id

        WHERE mr.message_id = m.id
    ) r ON TRUE

    WHERE
        m.chat_id = $2

        AND m.is_deleted = FALSE

        AND NOT EXISTS (
            SELECT 1
            FROM block b

            WHERE
                (
                    (
                        b.user_id = $1
                        AND b.blocked_user_id = m.sender_id
                    )
                    OR
                    (
                        b.user_id = m.sender_id
                        AND b.blocked_user_id = $1
                    )
                )

                AND m.created_at >= b.blocked_at

                AND (
                    b.unblocked_at IS NULL
                    OR m.created_at <= b.unblocked_at
                )
        )
"""

    params = [data["id"], chat_id]

    if cursor:
        query += """
            AND m.id < $3
        """
        params.append(parsed_cursor)

    query += (
        """
        ORDER BY m.id DESC
        LIMIT $4
    """
        if cursor
        else """
        ORDER BY m.id DESC
        LIMIT $3
    """
    )
    params.append(limit)

    chats = await db.query_raw(query, *params)
    formatted_chat = chats[::-1]

    next_cursor = chats[-1]["id"] if chats else None

    return ChatApiResponse(
        message="Successfully Retrieved Messages",
        status=200,
        data={
            "items": formatted_chat,
            "next_cursor": next_cursor,
            "has_more": len(chats) == limit,
            "type": "single_chat",
        },
    )


async def create_chat(member_id: int, data:User)-> ChatApiResponse:
    if not member_id:
        raise AppError(message="Member id is missing", status=400, success=False)

    if data["id"] == member_id:
        raise AppError(
            message="You can not create chat with yourself",
            status=400,
            success=False,
        )

    existing_user = await db.query_raw(
        """
                                       select * from users where id = $1 and account_status = 'active'::account_status
                                       """,
        member_id,
    )

    if len(existing_user) == 0:
        raise AppError(
            message="User not Exists or Account may be deleted",
            status=400,
            success=False,
        )
    member_ids = sorted([data["id"], member_id])
    exists = await db.query_raw(
        """
                            select chat_id from chat_member GROUP BY chat_id
                            HAVING 
                            ARRAY_AGG(DISTINCT member_id ORDER BY member_id) = $1::integer[]
                            """,
        member_ids,
    )
    if len(exists) >= 1:
        raise AppError(
            message="Chat ALready Exists with this user", status=400, success=False
        )
    async with db.tx() as tx:
        new_chat = await tx.query_raw("""
                                  
                                  insert into chat (chat_type) values('private') returning *
                                  """)

        members = await tx.chat_member.create_many(
        data=[
            {
                "member_id": member_id,
                "chat_id": new_chat[0]["id"],
            }
            for member_id in [data["id"], member_id]
        ]
    )

    return ChatApiResponse(
        message="Successfully Created New chat", status=201, success=True
    )


async def get_all_chats(data:User)-> ChatApiResponse:
    
      chats,groups = await asyncio.gather(
    
         db.query_raw( """

        SELECT DISTINCT ON (c.id)

            c.id AS chat_id,
            c.chat_type,

            u.id AS user_id,
            u.name,

            CASE 
                WHEN active_block.user_id = $1
                THEN true

                ELSE false::boolean
            END as blocked,
        
        
            CASE 
                WHEN active_block.blocked_user_id = $1
                THEN 'https://cdn.pixabay.com/photo/2023/02/18/11/00/icon-7797704_640.png'

                ELSE u.profile_pic
            END as profile_pic,

            CASE 
                WHEN active_block.blocked_user_id = $1
                THEN ''

                ELSE u.bio
            END as bio,

            u.email as email,
            u.mobile as mobile,

            m.id AS last_message_id,


        unread.unread_count ,

            CASE 
                WHEN m.content IS NULL 
                THEN a.file_type::text

                ELSE m.content
            END AS last_message,

            m.created_at AS last_message_at

        FROM chat c

        JOIN chat_member cm
        ON cm.chat_id = c.id

        JOIN users u
        ON u.id = cm.member_id

        LEFT JOIN LATERAL (

            SELECT *
            FROM block b

            WHERE
            (
                (
                    b.user_id = $1
                    AND b.blocked_user_id = u.id
                )

                OR

                (
                    b.user_id = u.id
                    AND b.blocked_user_id = $1
                )
            )

            AND b.unblocked_at IS NULL

            ORDER BY b.blocked_at DESC

            LIMIT 1

        ) active_block ON true



        LEFT JOIN LATERAL (

            SELECT COUNT(*)::int AS unread_count

            FROM message msg

            WHERE msg.chat_id = c.id
            AND msg.sender_id <> $1
            AND msg.is_deleted = false

            AND NOT EXISTS (
                SELECT 1
                FROM seen_message sm
                WHERE sm.message_id = msg.id 
                    AND sm.user_id = $1
            )

        ) unread ON true

        LEFT JOIN LATERAL (

            SELECT *

            FROM message message

            WHERE 
                message.chat_id = c.id 
                AND message.is_deleted = false

                AND NOT EXISTS (

                    SELECT 1

                    FROM block b

                    WHERE
                    (
            
                        (
                            b.user_id = $1
                            AND b.blocked_user_id = message.sender_id
                        )

                        OR

                        (
                            b.user_id = message.sender_id
                            AND b.blocked_user_id = $1
                        )
                    )

                    AND message.created_at >= b.blocked_at

                    AND (
                        b.unblocked_at IS NULL
                        OR
                        message.created_at <= b.unblocked_at
                    )
                )

                AND NOT EXISTS (
                    SELECT 1
                    FROM message_delete_for_me md
                    WHERE md.message_id = message.id
                    AND md.user_id = $1
                )

            ORDER BY message.created_at DESC

            LIMIT 1

        ) m ON true





        LEFT JOIN attachment a
        ON a.message_id = m.id
        AND m.content IS NULL

        WHERE c.id IN (
            SELECT chat_id
            FROM chat_member
            WHERE member_id = $1

        )

        AND u.id != $1
        and c.chat_type <> 'group'

        ORDER BY c.id, m.created_at DESC NULLS LAST;

        """ , data["id"]),

        db.query_raw(
        """
            
        SELECT
            g.name,
            g.chat_id,
            g.created_by_id,

            c.chat_type,
            CASE
                WHEN g.profile_pic IS NULL
                THEN 'https://cdn.pixabay.com/photo/2023/02/18/11/00/icon-7797704_640.png'
                ELSE g.profile_pic
            END AS profile_pic,

            unread.unread_count,

            m.id AS last_message_id,

            CASE
                WHEN m.content IS NULL
                THEN a.file_type::text
                ELSE m.content
            END AS last_message,


            

            m.created_at AS last_message_at

        FROM groups g

        JOIN chat_member my_membership
        ON my_membership.chat_id = g.chat_id
        AND my_membership.member_id = $1

        JOIN chat c
        ON c.id = g.chat_id




        LEFT JOIN LATERAL (
            SELECT *
            FROM message m
            WHERE m.chat_id = g.chat_id
            AND m.is_deleted = false
            ORDER BY m.created_at DESC
            LIMIT 1
        ) m ON true

        LEFT JOIN attachment a
        ON a.message_id = m.id
        AND m.content IS NULL

        LEFT JOIN LATERAL (
            SELECT COUNT(*)::int AS unread_count
            FROM message msg
            WHERE msg.chat_id = g.chat_id
            AND msg.sender_id <> $1
            AND msg.is_deleted = false
            AND NOT EXISTS (
                SELECT 1
                FROM seen_message sm
                WHERE sm.message_id = msg.id
                    AND sm.user_id = $1
            )
        ) unread ON true

        ORDER BY m.created_at DESC NULLS LAST;
        """,data["id"]
  ))

      return ChatApiResponse(
              message="Successfully Retrieved Chat",
              status=200,
              data={
                    "type": "all_chats",
                    "items" : sorted(
                        [*chats, *groups],
                        key=lambda x: (
                            x["last_message_at"] is None,
                            datetime.fromisoformat(str(x["last_message_at"]))
                            if x["last_message_at"] is not None
                            else datetime.min
                        ),
                        reverse=True
                    ),
              },
          )
      

async def get_all_members(chat_id:int)-> ChatApiResponse:
    if not chat_id:
        raise  AppError(message="Chat id is missing", status=400, success=False)
    
    members = await db.query_raw("""
                                 
                           SELECT member_id,role
    FROM chat_member
    WHERE chat_id = $1
      AND left_at IS NULL and role is not NULL
    GROUP BY member_id,role
                           
                           
                                 
                                 """,chat_id)
    print(members, "memberssss")
    return ChatApiResponse(
        message="Successfully Retrieved Members",
        status=200,
        data={
            "items": members,
              "type": "members",
        },
    )



async def get_emojis()-> ChatApiResponse:
    data = await db.query_raw("""
                              
                              select react_id , emoji from reaction
                              
                              """)
    return ChatApiResponse(
        
         message="Successfully Retrieved Members",
                status=200,
                data={
                    "items": data,
                      "type": "emojis",
                },
    )


async def get_wallpaper(data:User)-> ChatApiResponse:
    
    wallpaper = await db.query_raw("""
                                   
                                   select url from wallpapers where user_id = $1
                                   
                                   """,data["id"])
    print(wallpaper , "wallpaper")
    return ChatApiResponse(
        status=200,
        message="Successfully got the Wallpaper",
        data = {
            "url":wallpaper[0].get("url") if wallpaper else None,
            "type":"wallpaper"
        }  
    )
async def create_group(payload:User ,member_ids:List[int],groupName:str,profile_pic:Optional[str] = None)-> ChatApiResponse:
    
    if len(member_ids) <= 0:
        raise AppError(message="Memebrs are missings" , status=400 ,success=False )
    
    
    async with db.tx() as tx:
       created = await create_chat_by_type(payload,tx,member_ids,"group")
       chat_id = created[0]["id"]
       await tx.query_raw("""
                          
                          insert into groups (name,chat_id,profile_pic,created_by_id) values($1,$2,$3,$4)
                          """, groupName,chat_id,profile_pic,payload["id"])
      
       
    return ChatApiResponse(message="created Group Successfully", success=True,status=201)


async def send_message(payload:User , chat_ids:Optional[List[int]] = None,reciever_ids:Optional[List[int]] = None,content:Optional[str] = None,media:Optional[List[Media]] = None)-> ChatApiResponse:
    if (not content and not media) or (chat_ids and len(chat_ids) <1 and reciever_ids and len(reciever_ids) < 1):
        raise AppError(message="Data is missing",status=400,success=False )
    
    
    if (reciever_ids and len(reciever_ids) > 1) or chat_ids and len(chat_ids) > 1:
        raise AppError(message="you can send message only to single person at one time")
  
    
    
    chat_id =  chat_ids[0] if chat_ids else None
    async with db.tx() as tx:
            # filtered_reciever_ids = await filtered_recievers(chat_ids ,reciever_ids,payload["id"])
            if not chat_ids or len(chat_ids) <=0:
        
                await check_user_existense(reciever_ids,tx) 
                
                
                exists = await check_chat_exists(reciever_ids,payload["id"],tx)
                
                
                if len(exists) <= 0:
                        
                        chat_id = await create_chat_by_type(payload,tx,reciever_ids[0],"private")
                else:
                        chat_id = exists[0]["chat_id"]
                        
            
            await is_chat_member(chat_ids[0],payload)
            
            add_message = await tx.query_raw("""
                                                    
                                            insert into message (content,sender_id ,created_at ,chat_id )  values($1,$2,$3::timestamptz,$4) returning *
                                                    
                                            """,content,payload["id"],datetime.now(timezone.utc),chat_id)
            if media and len(media) >= 1:
                values = []
                params = []
                
                for m in media:
                    values.append(
                        f"(${len(params)+1}, ${len(params)+2}, ${len(params)+3}::file_type_enum, ${len(params)+4}, ${len(params)+5})"
                    )
                    
                    params.extend([
                        add_message[0]["id"],
                    m.url,
            m.file_type.value.lower(),
            m.file_name,
            m.file_size

                    ])
                await tx.execute_raw(
                    
                    f"""
            INSERT INTO attachment
            (message_id, url, file_type, file_name, file_size)
            VALUES {', '.join(values)}
            """,
            *params
                    
                )
            
    return ChatApiResponse(message="Sent Message Successfully",status=201,success=True)
            

async def edit_message(payload:User , message_id :int,content)->ChatApiResponse:
    if not message_id or not content:
        raise AppError("data is Missing")    
    
    
    async with db.tx() as tx:
        
        message_exists = await tx.query_raw("""
                                            
                                            select id,chat_id , sender_id,content from message where id = $1 AND is_deleted = false 
                                            
                                            """,message_id)
        
        if len(message_exists) <= 0:
            raise AppError(message="This Message does not exists")
        
        await is_chat_member(message_exists[0]["chat_id"],payload)
        print(payload , "payload....",message_exists)
        if message_exists[0]["sender_id"] != payload["id"]:
            raise AppError(message="You cant edit this message because you are not the sender of this message")
        
        edit = await tx.query_raw("""
                                  
                                  insert into edit_message (message_id ,content ,old_content)  values($1,$2,$3)
                                  
                                  """, message_exists[0]["id"] ,content, message_exists[0]["content"]   )
        
        mark_edit = await tx.query_raw("""
                                       
                                       update message set content = $1 , is_edited = true where id = $2
                                       
                                       """ ,content ,message_exists[0]["id"] )
    
    return ChatApiResponse(message="Successsfully Edited the message",status=201)
        

async def delete_message(payload:User,message_ids:List[int],delete_type:DeleteType):
    
    if len(message_ids) <=0 or not delete_type:
        raise AppError("Data is Missing")
    
    
    result = await check_multiple_message_existance(message_ids,db)
    
    await is_chat_member(result[0]["chat_id"],payload)
    
    if delete_type == "FOR_EVERYONE":
        is_my_message(result,result[0]["chat_id"],payload)
        
    
        
        async with db.tx() as tx:
            await is_exists_in_delete_for_me(message_ids,payload["id"],db)
            await tx.query_raw("""
                                         
                                         update message set is_deleted = true 
                                         where id = ANY($1) and sender_id = $2
                                         
                                         """ ,message_ids , payload["id"])
            
    elif delete_type == "FOR_ME":
        async with db.tx() as tx:
            
            values = [
                (message_id, payload["id"])
                for message_id in message_ids
                    ]

            placeholders = ", ".join(
                [f"(${i * 2 + 1}, ${i * 2 + 2})" for i in range(len(values))]
            )

            params = [
                value
                for pair in values
                for value in pair
            ]

            await tx.execute_raw(
                f"""
                INSERT INTO message_delete_for_me
                    (message_id, user_id)
                VALUES {placeholders}
                ON CONFLICT (message_id, user_id)
                DO NOTHING
                """,
                *params
            )
            
    else :
        raise AppError(message="Invalid Delete operation")
    
    return ChatApiResponse(message="Sucessfully deleted Message",status=201,success=True)
    
async def reply_message(payload:User,message_id:int,content:str,media:Media):
    if not message_id or not content:
        raise AppError(message="Data is missing")
    
    exists = await check_single_message_existance(message_id,db)
    
    
    is_member = await is_chat_member(exists[0]["chat_id"],payload)
    
    is_deleted_for_me = await is_exists_in_delete_for_me([message_id],payload["id"],db)
    
    
    async with db.tx() as tx:
        await tx.query_raw("""
                                   
                                   insert into message (content , reply_to_message_id,sender_id , chat_id )
                                   values ($1,$2,$3,$4)
                                   
                                   """,content,message_id,payload["id"],exists[0]["chat_id"])
    return ChatApiResponse(message="Message Replied Succesfully")  
         
         

async def react_message(payload:User,message_id:int , reaction_id:int):
    if not message_id or not reaction_id:
        raise AppError(message="Data is missing")
    
    exists = await check_single_message_existance(message_id,db)
    await is_chat_member(exists[0]["chat_id"],payload)
    
    
    async with db.tx() as tx:
        await tx.query_raw("""
                           insert into message_reaction (messae_id , reaction_id , user_id) values($1,$2,$3) ON CONFLICT (message_id, user_id)
                            DO UPDATE SET
                                reaction_id = EXCLUDED.reaction_id;
                           """,message_id,reaction_id,payload["id"])
    
    return ChatApiResponse(message="Successfully reacted",status=201)

# very complec logic  still have bugs in it need to be fixed....
async def forward_messages(
    payload: User,
    message_ids: List[int],
    chat_ids: Optional[List[int]] = None,
    reciever_ids: Optional[List[int]] = None
):
    # 1. Validate request
    if not message_ids:
        raise AppError("Message data is missing")

    if  (chat_ids or len(chat_ids) <= 0) and  (reciever_ids and len(reciever_ids) <= 0):
        raise AppError("Chat or receiver data is missing")

    message_ids = list(set(message_ids))
    chat_ids = list(set(chat_ids))
    reciever_ids = list(set(reciever_ids))

    # 2. Check original messages
    messages = await check_multiple_message_existance(
        message_ids,
        db
    )

    # 3. Verify source chat membership
    source_chat_ids = list({
        m["chat_id"] for m in messages
    })

    is_source_member = await is_member_of_all_chats(
        source_chat_ids,
        payload["id"]
    )

    # 4. Verify destination chat membership
    if chat_ids:
        is_destination_member = await is_member_of_all_chats(
            chat_ids,
            payload["id"]
        )

    # 5. Resolve chats and forward messages
    async with db.tx() as tx:

        final_chat_ids = list(chat_ids)

        # =========================
        # Resolve private chats
        # =========================

        if reciever_ids:

            chat_exists = await check_chat_exists(
                reciever_ids,
                payload["id"],
                tx
            )

            existing_receiver_ids = {
                c["member_id"] for c in chat_exists
            }

            existing_chat_ids = [
                c["chat_id"] for c in chat_exists
            ]

            remaining_receiver_ids = [
                r for r in reciever_ids
                if r not in existing_receiver_ids
            ]

            final_chat_ids.extend(existing_chat_ids)

            # Create missing private chats
            if remaining_receiver_ids:

                new_chat = await create_chat_by_type(
                    payload,
                    tx,
                    remaining_receiver_ids,
                    "private"
                )

                final_chat_ids.extend(
                    c["id"] for c in new_chat
                )

        # Remove duplicate chat IDs
        final_chat_ids = list(set(final_chat_ids))

        if not final_chat_ids:
            raise AppError("No destination chats found")

        # =========================
        # Bulk insert messages
        # =========================

        mapping = await tx.query_raw(
            """
            WITH source_messages AS (
                SELECT
                    id AS old_message_id,
                    content,
                    chat_id AS source_chat_id
                FROM message
                WHERE id = ANY($1::int[])
                  AND is_deleted = false
            ),

            destination_chats AS (
                SELECT DISTINCT
                    unnest($2::int[]) AS chat_id
            ),

            inserted AS (
                INSERT INTO message (
                    chat_id,
                    sender_id,
                    content,
                    forwarded_from_message_id,
                    is_forwarded
                )
                SELECT
                    c.chat_id,
                    $3,
                    m.content,
                    m.old_message_id,
                    c.chat_id <> m.source_chat_id
                FROM destination_chats c
                CROSS JOIN source_messages m

                RETURNING
                    id,
                    chat_id,
                    forwarded_from_message_id
            )

            SELECT
                forwarded_from_message_id AS old_message_id,
                id AS new_message_id,
                chat_id
            FROM inserted
            """,
            message_ids,
            final_chat_ids,
            payload["id"]
        )

        # =========================
        # Validate inserted messages
        # =========================

        expected_count = (
            len(message_ids) * len(final_chat_ids)
        )

        if len(mapping) != expected_count:
            raise AppError("Message forwarding failed")

        # =========================
        # Old -> New message mapping
        # =========================

        old_ids = [
            m["old_message_id"] for m in mapping
        ]

        new_ids = [
            m["new_message_id"] for m in mapping
        ]

        # =========================
        # Bulk insert attachments
        # =========================

        await tx.execute_raw(
            """
            WITH message_mapping AS (
                SELECT *
                FROM unnest(
                    $1::int[],
                    $2::int[]
                ) AS m(old_message_id, new_message_id)
            )

            INSERT INTO attachment (
                message_id,
                url,
                file_type,
                file_name,
                file_size
            )

            SELECT
                mm.new_message_id,
                a.url,
                a.file_type,
                a.file_name,
                a.file_size

            FROM message_mapping mm

            INNER JOIN attachment a
                ON a.message_id = mm.old_message_id
            """,
            old_ids,
            new_ids
        )

    return ChatApiResponse(message="Message forwarded Successfully")
   
   

async def seen_message(payload:User , message_ids:List[int]):
    if len(message_ids) <= 0:
        raise AppError(message="Data is missing")
    
    
    exists =await check_multiple_message_existance(message_ids,db)
    
    await is_chat_member(exists[0]["chat_id"],payload)
    
    if any(chat["sender_id"] == payload["id"] for chat in exists):
        raise AppError(message="You cannot mark seen your messages")
    
    async with db.tx() as tx:
        await tx.query_raw("""
                           
                            INSERT INTO seen_message (user_id, message_id)
                            SELECT $1, unnest($2::int[])
                            ON CONFLICT (user_id, message_id) DO NOTHING;
                           
                           """,payload["id"],message_ids)
        
    return ChatApiResponse(message="Message seen successfully")




async def set_wallpaper(payload:User , url:str):
    
    added = await db.query_raw("""
                               
                               insert into wallpapers (url , user_id) values($1,$2) on conflict (user_id) do update set url = EXCLUDED.url ;
                               """,url,payload["id"]
                               )
    
    return ChatApiResponse(message="Successfully set Wallpaper",status=201)


        
        