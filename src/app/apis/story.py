from typing import List, Optional

from app.helpers.apiutils import check_blocked, check_chat_exists, create_chat_by_type
from app.helpers.atoryapiutils import check_story_existance, insert_story_query
from app.middlewares.auth import is_chat_member, is_member_in_all_chats
from app.utils.pydanticTypes.Chat.types import Media
from app.utils.pydanticTypes.Story.types import CreateStoryInput, StoriesData, StoryApiResponse, StoryInput
from app.utils.pydanticTypes.User.types import User
from datetime import datetime, timedelta, timezone
from app.utils.database import db
from app.utils.Apierros import AppError

async def create_story(payload:User,data:List[StoryInput]):
    print(data , "daataa")
    if not data:
        raise AppError(message="data is missing")
    
    # print(type(data))  # list

    story_array = [
        story.model_dump()
        for story in data
    ]

    # print(story_array)
    
    message_ids = list({
    item["message_id"]
    for item in story_array
    if item.get("message_id") is not None
    })

    attachments = await db.attachment.find_many(
        where={
            "message_id": {
                "in": message_ids
            }
        }
    )
    
    attachment_map = {
    attachment.message_id: attachment
    for attachment in attachments
}
    if len(message_ids) >=1 :
        check_exists = await db.query_raw("""
                                      
                                      select * from message where id = ANY($1::int[]) and is_deleted = false
                                      
                                      """,message_ids)
    
        chat_ids = list(set([id["chat_id"] for id in check_exists ]))
    
        await is_member_in_all_chats(chat_ids,payload["id"])

        missing_ids = [
        message_id
        for message_id in message_ids
        if message_id not in attachment_map
    ]

        if len(missing_ids) >=1:
                raise AppError(
                    message=f"Attachments not found for some messages",
                    status=404
                )
        
    stories_to_create = []
    now = datetime.now(timezone.utc)
    for item in story_array:
        message_id = item.get("message_id")

        attachment = attachment_map.get(message_id) if message_id else None

        stories_to_create.append({
            "text_data": item.get("text_data"),
            "user_id" : payload["id"],
            "created_at": now,
            "expires_at" :now + timedelta(hours=24),
            "content": attachment.url if attachment else item.get("content")
        })
        
    
    print(stories_to_create)
    
    async with db.tx() as tx:
        created = await tx.query_raw(
            """
            INSERT INTO chat_app.story
            (user_id, content, created_at, expires_at, text_data)

            SELECT *
            FROM UNNEST(
                $1::integer[],
                $2::text[],
                $3::timestamptz[],
                $4::timestamptz[],
                $5::text[]
            )
            RETURNING *;
            """,
            [item["user_id"] for item in stories_to_create],
            [item["content"] for item in stories_to_create],
            [item["created_at"] for item in stories_to_create],
            [item["expires_at"] for item in stories_to_create],
            [item["text_data"] for item in stories_to_create]
        )
    
    
    
    
    

    
    return StoryApiResponse(message="creates successfully story")



async def get_stories(payload:User):
    
    my_stories = await db.query_raw("""
                                    
                                    
SELECT 
    s.id,
s.text_data,
s.user_id,
    s.content,
    s.created_at,

    u.name,
    u.profile_pic,

    COALESCE(
        JSON_AGG(
            DISTINCT JSONB_BUILD_OBJECT(

                'id', interaction_user.id,
                'name', interaction_user.name,
                'profile_pic', interaction_user.profile_pic,

                'liked', interactions.liked,
                'liked_at', interactions.liked_at,

                'seen', interactions.seen,
                'seen_at', interactions.seen_at

            )
        ) FILTER (WHERE interaction_user.id IS NOT NULL),
        '[]'
    ) AS interactions

FROM story s

LEFT JOIN users u
ON u.id = s.user_id

LEFT JOIN (

    SELECT
        COALESCE(sl.story_id, sn.story_id) AS story_id,
        COALESCE(sl.user_id, sn.user_id) AS user_id,

        CASE 
            WHEN sl.user_id IS NOT NULL  THEN sl.liked
            ELSE false
        END AS liked,

        sl.created_at AS liked_at,

        CASE
            WHEN sn.user_id IS NOT NULL THEN true
            ELSE false
        END AS seen,

        sn.seen_at AS seen_at

    FROM story_likes sl

    FULL OUTER JOIN story_seen sn
    ON sl.story_id = sn.story_id
    AND sl.user_id = sn.user_id

) interactions
ON interactions.story_id = s.id

LEFT JOIN users interaction_user
ON interaction_user.id = interactions.user_id

WHERE s.user_id = $1    AND s.expires_at > NOW()

GROUP BY s.id, u.id

ORDER BY
    s.created_at DESC;

                                    
                                    """, payload["id"])
    
    
    
    other_stories = await db.query_raw("""
                                       
                                       SELECT 
    s.*,
    u.name,
    u.profile_pic,

     COALESCE(
    (
        SELECT sl.liked
        FROM story_likes sl
        WHERE sl.story_id = s.id
        AND sl.user_id = $1
        LIMIT 1
    ),
    false
) AS liked,

    EXISTS (
        SELECT 1
        FROM story_seen sn
        WHERE sn.story_id = s.id
        AND sn.user_id = $1
    ) AS seen




FROM story s



LEFT JOIN users u
ON u.id = s.user_id

WHERE

    -- active stories
    s.is_deleted = false
 and
    s.user_id <> $1

    AND s.expires_at > NOW()

    -- block logic
    AND NOT EXISTS (

        SELECT 1
        FROM block b

        WHERE

        (
            b.user_id = s.user_id
            AND b.blocked_user_id = $1 AND b.blocked = true 
        )

        OR

        (
            b.user_id = $1
            AND b.blocked_user_id = s.user_id AND b.blocked = true
        )
        AND s.created_at >= b.blocked_at
        AND (
          b.unblocked_at IS NULL
          OR
          s.created_at <= b.unblocked_at
      )
    )



GROUP BY
    s.id,
    u.name,
    u.profile_pic

ORDER BY
    s.created_at DESC;
                                       
                                       """,payload["id"])



    grouped = {}

    for story in other_stories:
        user_id = story["user_id"]

        if user_id not in grouped:
            grouped[user_id] = {
            "user_id": user_id,
            "name": story["name"],
            "profile_pic": story["profile_pic"],
            "isOwn": user_id == payload["id"],
            "stories": []
        }

        grouped[user_id]["stories"].append({
        "id": story["id"],
        "text_data": story["text_data"],
        "seen": story["seen"],
        "liked": story["liked"],
        "content": story["content"],
        "created_at": story["created_at"]
    })
        
    grouped2 = {}

    for story in my_stories:
        user_id = story["user_id"]

        if user_id not in grouped2:
            grouped2[user_id] = {
                "user_id": user_id,
                "name": story["name"],
                "profile_pic": story["profile_pic"],
                "isOwn": user_id == payload["id"],
                "stories": []
            }

        grouped2[user_id]["stories"].append({
            "id": story["id"],
            "text_data": story["text_data"],
            "content": story["content"],
            "created_at": story["created_at"],
            "interactions": story.get("interactions") or []
        })
        
    
    stories = list(grouped2.values()) + list(grouped.values())
    
    return StoryApiResponse(message="Succesfully retrived stories" , data=StoriesData(
        stories=stories
    ))
    

async def seen_story(payload:User,story_id:int):
    if not story_id :
        raise AppError(message="Data is Missing")
    
    now = datetime.now(timezone.utc)
    story = await check_story_existance(story_id)

    if(story[0]["user_id"] == payload["id"]):
        raise AppError(message="Ypu can not mark seen your own story")
    
    result = await check_blocked(payload["id"],story[0]["user_id"])
    is_blocked = result[0]["is_blocked"]
    
    if is_blocked:
        raise AppError(message="You can not seen this story as you are blocked or you have blocked that person")
    
    async with db.tx() as tx:
        seen = await insert_story_query(tx,story_id,payload["id"])
        

    return StoryApiResponse(message="Sucessfully seen story",status=201)
    
    

async def like_story(payload:User,story_id:int,liked:bool,reaction_id:Optional[int] = None):
    if not story_id or liked == None:
        raise AppError(message="Data is Missing")
    
    story = await check_story_existance(story_id)
    
    if(story[0]["user_id"] == payload["id"]):
            raise AppError(message="Ypu can not mark seen your own story")
    
    result = await check_blocked(payload["id"],story[0]["user_id"])
    is_blocked = result[0]["is_blocked"]
    
    if is_blocked:
            raise AppError(message="You can not Like this story as you are blocked or you have blocked that person")
        
    
    async with db.tx() as tx:
        await tx.query_raw("""
                           
                           insert into story_likes (story_id , user_id,liked,reaction_id) values($1,$2,$3,$4) on conflict (user_id,story_id) do update set liked = EXCLUDED.liked , reaction_id = EXCLUDED.reaction_id
                           
                           """,story_id, payload["id"],liked,reaction_id)
        
        await insert_story_query(tx,story_id,payload["id"])


    return StoryApiResponse(message=f"Sucessfully {"liked" if liked else "disliked"} story",status=201)


    
    
    
       
    
# under testing this api is 
async def reply_to_story(payload:User,story_id:int,content:str, attachments:Optional[List[Media]]= []):
    if not story_id or (not content and not attachments):
        raise AppError(message="Data is Missing")
    
    story = await check_story_existance(story_id)
    if(story[0]["user_id"] == payload["id"]):
                raise AppError(message="You can not reply to your own story")
            
    result = await check_blocked(payload["id"],story[0]["user_id"])
    is_blocked = result[0]["is_blocked"]
    
    if is_blocked:
                raise AppError(message="You can not reply this story as you are blocked or you have blocked that person")
            
    
    chat_exists = await check_chat_exists([story[0]["user_id"]],payload["id"],db)
    async with db.tx() as tx:
        global chat_id
        if len(chat_exists) <= 0:
            new_chat = await create_chat_by_type(payload,tx,story[0]["user_id"],"private")
            
            
            chat_id = new_chat[0]["id"]
        else :
            chat_id = chat_exists[0]["chat_id"]
        
        
        add_message = await tx.query_raw("""
                                         
                                         insert into message (content , sender_id , story_id ,chat_id) values($1,$2,$3,$4) returning id
                                         
                                         """,content,payload["id"],story_id ,chat_id)
        
        if len(attachments) >=0:
             items = [
                 {
                     "message_id": add_message[0]["id"],
                     "url": a["url"],
                     "file_type": a["file_type"],
                     "fle_name" :a["file_name"],
                     "file_size" : a["file_size"]
                 }
                  for a in attachments
             ]
             add_attachment = await tx.query_raw("""
                                                 
                                                 insert into attachment (message_id ,url,file_type,file_name,file_size ) 
                                                 SELECT *
                                                             FROM UNNEST(
                                                                 $1::integer[],
                                                                 $2::text[],
                                                                 $3::file_type_enum[],
                                                                 $4::text[],
                                                                 $5::text[]
                                                             )
                                                             RETURNING *;
                                                             """,
                                                             [item["message_id"] for item in items],
                                                             [item["url"] for item in items],
                                                             [item["file_type"] for item in items],
                                                             [item["file_name"] for item in items],
                                                             [item["file_size"] for item in items])
        
        
        return StoryApiResponse(message=f"Sucessfully Replied story",status=201)
 

async def delete_story(payload:User,story_id:int):
    if not story_id :
        raise AppError(message="Data is missing")   
    
    story = await check_story_existance(story_id)
    if(story[0]["user_id"] != payload["id"]):
                raise AppError(message="You can not Delete to other's story")
            

    async with db.tx() as tx:
        await tx.query_raw("""
                           
                           update story set is_deleted = false where id = $1 and user_id = $2
                           
                           """,story_id,payload["id"])
    
    
    return StoryApiResponse(message="Successfully deleted the story")
       

async def forward_story(payload:User,story_id:int,reciever_ids:Optional[List[int]]= [],chat_ids:Optional[List[int]]=[]):
    if not story_id or (len(reciever_ids) <= 0 and len(chat_ids) <=0):
        raise AppError(message="Data is missing") 
    
    
    story = await check_story_existance(story_id)
    
    async with db.tx() as tx:
        global all_chat_ids
        
        if len(reciever_ids) >= 1:
            chat_exists = await check_chat_exists(reciever_ids,payload["id"],tx)
            
            all_chat_ids.extend([c["chat_id"] for c in chat_exists] + chat_ids)
            remaining_ids = [
                        m for m in reciever_ids
                        if m not in [r["member_id"] for r in chat_exists]
                    ]
            if len(remaining_ids) >=1:
                create_chat = await create_chat_by_type(payload,tx,remaining_ids,"private")
                all_chat_ids.extend([c["id"] for c in create_chat])
        
        if len(chat_ids) >= 1:
            chat_details = await tx.query_raw("""
                                              select id , chat_type from chat where id = ANY($1::int[]) and is_deleted = false
                                              
                                              """,chat_ids)
            
            if len(chat_ids) != len(chat_details):
                raise AppError(message="Chat does not exist")
            
            if any(c["chat_type"] == "group" for c in chat_details):
                group_ids = [ c["id"]  for c in chat_details if c["chat_type"] == "group"]
                
                is_group_member = await tx.query_raw("""
                                                     
                                                     select group_id from groups where chat_id = ANY($1::int[]) and is_deleted = false
                                                     
                                                     """,group_ids)
                
                if len(is_group_member) != len(group_ids):
                    raise AppError(message="Chat does not exist")
                
                
                is_member = await tx.query_raw(
                                """
                                SELECT EXISTS (
                                    SELECT 1
                                    FROM chat_app.chat_member
                                    WHERE chat_id = EVERY($1::int[])
                                    AND member_id = $2
                                    AND left_at IS NULL
                                ) AS is_member
                                """,
                                group_ids,
                                payload["id"]
                            )
                if not is_member[0]["is_member"]:
                    raise AppError(message="you are not member of this chat")
                
                all_chat_ids.extend(group_ids)
                
        message = [
            {
                "content": story[0]["content"],
                "sender_id" :payload["id"],
                "chat_id" : c,
                "story_id" :story_id
            }
            for c in list[set(all_chat_ids)]
        ]
                
        add_message = await tx.query_raw("""
                                         
                                         
                                         insert into message (content ,sender_id,chat_id ,story_id) 
                                         SELECT *
                                                                                                      FROM UNNEST(
                                                                                                          $1::text[],
                                                                                                          $2::integer[],
                                                                                                          
                                                                                                          $3::integer[],
                                                                                                          $4::integer[],
                                                                                                        
                                                                                                      )
                                         
                                         """,
                                         [m["content"] for m in message],
                                         [m["sender_id"] for m in message],
                                         [m["chat_id"] for m in message],
                                         [m["story_id"] for m in message]
                                         
                                         )

                
                
                
                
                
                
            
        
      
        
        
        
        
        
    
    
        
    
        
        
        
        
        
    
    
    


    
        
    
    
    
    
    
    